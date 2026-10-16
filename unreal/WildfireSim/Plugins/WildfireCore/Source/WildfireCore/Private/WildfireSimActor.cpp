#include "WildfireSimActor.h"

#include <deque>
#include <string>

#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "HAL/FileManager.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "ProceduralMeshComponent.h"
#include "WfEnv.h"
#include "WfProtocol.h"
#include "WildfireBridgeServer.h"
#include "WildfireCoreModule.h"

// Everything that needs the simulation types lives here, so the public header stays free of them.
struct FWildfireRuntime
{
	wf::BridgeSession Session{"unreal-engine"};
	TUniquePtr<FWildfireBridgeServer> Server;
	std::deque<wf::MinuteFrame> Frames;  // minutes waiting to be shown; Frames[0] = on screen now
	bool bEpisodeLoaded = false;
	bool bDone = false;
	std::string ScenarioName;

	// Static mesh data (terrain) kept for colour updates.
	TArray<FVector> Vertices;
	TArray<FVector> Normals;
	TArray<FVector2D> UV0;
	TArray<FLinearColor> Colors;
	TArray<FProcMeshTangent> Tangents;
	TArray<float> Shade;  // hillshade per cell
	TArray<FLinearColor> BaseColor;  // land-cover colour per cell
	float MinElevation = 0.f;
};

namespace
{
constexpr double kCmPerM = 100.0;
constexpr int32 kN = wf::kMapCells;
constexpr int32 kMaxQueuedMinutes = 180;  // bridge mode: drop old minutes if Python runs far ahead of the view

FLinearColor LandCoverColor(int32 Code)
{
	switch (Code)
	{
	case 10: return FLinearColor(0.05f, 0.20f, 0.05f);  // tree
	case 20: return FLinearColor(0.20f, 0.26f, 0.08f);  // shrub / maquis
	case 30: return FLinearColor(0.45f, 0.42f, 0.16f);  // grass
	case 40: return FLinearColor(0.32f, 0.40f, 0.12f);  // crop
	case 50: return FLinearColor(0.42f, 0.36f, 0.33f);  // built-up (village)
	case 60: return FLinearColor(0.45f, 0.40f, 0.34f);  // bare
	case 70: return FLinearColor(0.90f, 0.90f, 0.95f);  // snow
	case 80: return FLinearColor(0.03f, 0.12f, 0.35f);  // water
	case 90:
	case 95: return FLinearColor(0.08f, 0.22f, 0.25f);  // wetland
	default: return FLinearColor(0.35f, 0.35f, 0.30f);
	}
}

FString ModeLabel(wf::UnitType Type, int32 ModeIdx) { return UTF8_TO_TCHAR(wf::ModeName(Type, ModeIdx)); }
}  // namespace

AWildfireSimActor::AWildfireSimActor()
{
	PrimaryActorTick.bCanEverTick = true;
	Terrain = CreateDefaultSubobject<UProceduralMeshComponent>(TEXT("Terrain"));
	SetRootComponent(Terrain);
	Terrain->bUseAsyncCooking = true;
	Terrain->SetCastShadow(true);
}

AWildfireSimActor::~AWildfireSimActor()
{
	delete Runtime;
	Runtime = nullptr;
}

void AWildfireSimActor::BeginPlay()
{
	Super::BeginPlay();
	Runtime = new FWildfireRuntime();
	// Vertex colours show land cover and fire; the engine's debug vertex-colour material displays them.
	TerrainMaterial = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/EngineDebugMaterials/VertexColorMaterial.VertexColorMaterial"));
	if (TerrainMaterial == nullptr)
	{
		UE_LOG(LogWildfire, Warning, TEXT("VertexColorMaterial not found; terrain uses the default material (no colours)"));
		TerrainMaterial = UMaterial::GetDefaultMaterial(MD_Surface);
	}
	ShapeMaterial = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));

	if (Mode == EWildfireRunMode::Bridge)
	{
		Runtime->Server = MakeUnique<FWildfireBridgeServer>(Runtime->Session);
		Runtime->Server->Start(BridgePort);
		return;
	}
	const FString Dir = FPaths::Combine(FPaths::ProjectContentDir(), ScenarioFolder);
	IFileManager::Get().FindFiles(ScenarioFiles, *FPaths::Combine(Dir, TEXT("*.json")), true, false);
	ScenarioFiles.Sort();
	for (FString& File : ScenarioFiles)
	{
		File = FPaths::Combine(Dir, File);
	}
	if (ScenarioFiles.Num() == 0)
	{
		UE_LOG(LogWildfire, Error, TEXT("Demo mode: no scenario files in %s (run scripts/export_ue_scenarios.py)"), *Dir);
		return;
	}
	LoadScenario(0);
}

void AWildfireSimActor::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (Runtime != nullptr && Runtime->Server.IsValid())
	{
		Runtime->Server->Stop();
	}
	Super::EndPlay(EndPlayReason);
}

// ================================================================ scenarios (demo mode)
bool AWildfireSimActor::LoadScenario(int32 Index)
{
	if (ScenarioFiles.Num() == 0)
	{
		return false;
	}
	ScenarioIndex = (Index % ScenarioFiles.Num() + ScenarioFiles.Num()) % ScenarioFiles.Num();
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *ScenarioFiles[ScenarioIndex]))
	{
		UE_LOG(LogWildfire, Error, TEXT("Cannot read %s"), *ScenarioFiles[ScenarioIndex]);
		return false;
	}
	const FTCHARToUTF8 Utf8(*Text);
	const std::string JsonText(Utf8.Get(), Utf8.Length());
	wf::Json Setup;
	std::string Error;
	if (!wf::Json::Parse(JsonText, Setup, Error) || !Runtime->Session.Env().Reset(Setup, Error))
	{
		UE_LOG(LogWildfire, Error, TEXT("Scenario %s: %s"), *ScenarioFiles[ScenarioIndex], UTF8_TO_TCHAR(Error.c_str()));
		return false;
	}
	Runtime->ScenarioName = TCHAR_TO_UTF8(*FPaths::GetBaseFilename(ScenarioFiles[ScenarioIndex]));
	Runtime->bDone = false;
	EpisodeReturn = 0.f;
	DoneHoldSeconds = 0.f;
	BuildWorld();
	UE_LOG(LogWildfire, Log, TEXT("Demo: loaded %s"), *ScenarioFiles[ScenarioIndex]);
	return true;
}

void AWildfireSimActor::DemoAdvance()
{
	// Keep a few minutes queued ahead of the view; one decision = 5 physics minutes.
	wf::WildfireEnv& Env = Runtime->Session.Env();
	if (!Runtime->bEpisodeLoaded || Runtime->bDone || Runtime->Frames.size() > 3)
	{
		return;
	}
	std::vector<float> Grid, Vec;
	Env.Observation(Grid, Vec);
	const std::vector<int> Action = DemoPolicy == EWildfireDemoPolicy::NearestFlames ? wf::PolicyNearestFlames(Env, Grid, Vec)
	                                                                                  : wf::PolicyDoNothing(Env, Grid, Vec);
	const wf::StepOutput Out = Env.Step(Action);
	EpisodeReturn += static_cast<float>(Out.reward);
	Runtime->bDone = Out.terminated || Out.truncated;
	for (const wf::MinuteFrame& F : Env.lastFrames)
	{
		Runtime->Frames.push_back(F);
	}
}

void AWildfireSimActor::TogglePause() { bPaused = !bPaused; }

void AWildfireSimActor::ScaleSpeed(float Factor) { MinutesPerSecond = FMath::Clamp(MinutesPerSecond * Factor, 0.25f, 240.f); }

void AWildfireSimActor::NextScenario()
{
	if (Mode == EWildfireRunMode::Demo)
	{
		LoadScenario(ScenarioIndex + 1);
	}
}

void AWildfireSimActor::RestartScenario()
{
	if (Mode == EWildfireRunMode::Demo)
	{
		LoadScenario(ScenarioIndex);
	}
}

void AWildfireSimActor::TogglePolicy()
{
	DemoPolicy = DemoPolicy == EWildfireDemoPolicy::NearestFlames ? EWildfireDemoPolicy::DoNothing : EWildfireDemoPolicy::NearestFlames;
	RestartScenario();
}

// ================================================================ world building
FVector AWildfireSimActor::GetMapCenterWorld() const
{
	const double Half = wf::kMapSizeM * kCmPerM / 2.0;
	return GetActorLocation() + FVector(Half, Half, TerrainZ(wf::kMapSizeM / 2, wf::kMapSizeM / 2));
}

float AWildfireSimActor::GetMapSizeWorld() const { return static_cast<float>(wf::kMapSizeM * kCmPerM); }

float AWildfireSimActor::TerrainZ(double XMeters, double YMeters) const
{
	if (Runtime == nullptr || !Runtime->Session.Env().Ready())
	{
		return 0.f;
	}
	const wf::WildfireEnv& Env = Runtime->Session.Env();
	const int32 Col = FMath::Clamp(static_cast<int32>(FMath::FloorToDouble(XMeters / wf::kCellSizeM)), 0, kN - 1);
	const int32 Row = FMath::Clamp(static_cast<int32>(FMath::FloorToDouble(YMeters / wf::kCellSizeM)), 0, kN - 1);
	return (Env.elevation[static_cast<size_t>(Row) * kN + Col] - Runtime->MinElevation) * kCmPerM * VerticalExaggeration;
}

FVector AWildfireSimActor::SimToWorld(double XMeters, double YMeters, double HeightAboveGroundM) const
{
	// Simulator x = east, y = south. Unreal is left-handed with Z up: facing +X (east), +Y is to the right
	// (south) — so X = east, Y = south keeps the map un-mirrored.
	return GetActorLocation() + FVector(XMeters * kCmPerM, YMeters * kCmPerM, TerrainZ(XMeters, YMeters) + HeightAboveGroundM * kCmPerM);
}

void AWildfireSimActor::BuildWorld()
{
	const wf::WildfireEnv& Env = Runtime->Session.Env();
	FWildfireRuntime& R = *Runtime;
	R.Frames.clear();
	for (const wf::MinuteFrame& F : Env.lastFrames)
	{
		R.Frames.push_back(F);
	}
	R.bEpisodeLoaded = true;
	PlayClock = 0.f;
	ShownFrameT = -1;

	R.MinElevation = Env.elevation[0];
	for (float E : Env.elevation)
	{
		R.MinElevation = FMath::Min(R.MinElevation, E);
	}
	// Corner heights = mean of the (up to 4) cells touching the corner → a continuous surface.
	TArray<float> Corner;
	Corner.SetNumZeroed((kN + 1) * (kN + 1));
	for (int32 I = 0; I <= kN; ++I)
	{
		for (int32 J = 0; J <= kN; ++J)
		{
			float Sum = 0.f;
			int32 Count = 0;
			for (int32 DI = -1; DI <= 0; ++DI)
			{
				for (int32 DJ = -1; DJ <= 0; ++DJ)
				{
					const int32 Row = I + DI, Col = J + DJ;
					if (Row >= 0 && Row < kN && Col >= 0 && Col < kN)
					{
						Sum += Env.elevation[static_cast<size_t>(Row) * kN + Col];
						++Count;
					}
				}
			}
			Corner[I * (kN + 1) + J] = (Sum / Count - R.MinElevation) * kCmPerM * VerticalExaggeration;
		}
	}

	// One quad per cell (4 own vertices, so every cell has a flat colour).
	const double Cell = wf::kCellSizeM * kCmPerM;
	const FVector Sun = FVector(-1.0, -1.0, 1.5).GetSafeNormal();  // light from the north-west, above
	R.Vertices.Reset();
	R.Normals.Reset();
	R.UV0.Reset();
	R.Tangents.Reset();
	R.Shade.Reset();
	R.BaseColor.Reset();
	TArray<int32> Triangles;
	Triangles.Reserve(kN * kN * 12);
	for (int32 Row = 0; Row < kN; ++Row)
	{
		for (int32 Col = 0; Col < kN; ++Col)
		{
			const FVector P00(Col * Cell, Row * Cell, Corner[Row * (kN + 1) + Col]);
			const FVector P01((Col + 1) * Cell, Row * Cell, Corner[Row * (kN + 1) + Col + 1]);
			const FVector P11((Col + 1) * Cell, (Row + 1) * Cell, Corner[(Row + 1) * (kN + 1) + Col + 1]);
			const FVector P10(Col * Cell, (Row + 1) * Cell, Corner[(Row + 1) * (kN + 1) + Col]);
			FVector Normal = FVector::CrossProduct(P11 - P00, P01 - P10).GetSafeNormal();
			if (Normal.Z < 0)
			{
				Normal = -Normal;
			}
			const int32 Base = R.Vertices.Num();
			R.Vertices.Append({P00, P01, P11, P10});
			for (int32 K = 0; K < 4; ++K)
			{
				R.Normals.Add(Normal);
				R.Tangents.Add(FProcMeshTangent(1.f, 0.f, 0.f));
			}
			R.UV0.Append({FVector2D(0, 0), FVector2D(1, 0), FVector2D(1, 1), FVector2D(0, 1)});
			// Both windings, so the surface shows from any side whatever the material's culling.
			Triangles.Append({Base, Base + 1, Base + 2, Base, Base + 2, Base + 3});
			Triangles.Append({Base, Base + 2, Base + 1, Base, Base + 3, Base + 2});
			R.Shade.Add(0.45f + 0.55f * FMath::Max(0.f, static_cast<float>(FVector::DotProduct(Normal, Sun))));
			R.BaseColor.Add(LandCoverColor(Env.landcover[static_cast<size_t>(Row) * kN + Col]));
		}
	}
	R.Colors.Init(FLinearColor::Black, R.Vertices.Num());
	Terrain->ClearAllMeshSections();
	Terrain->CreateMeshSection_LinearColor(0, R.Vertices, Triangles, R.Normals, R.UV0, R.Colors, R.Tangents, false, true);
	Terrain->SetMaterial(0, TerrainMaterial);
	UpdateTerrainColors(true);
	BuildUnits();
}

void AWildfireSimActor::BuildUnits()
{
	for (UStaticMeshComponent* Mesh : UnitMeshes)
	{
		if (Mesh != nullptr)
		{
			Mesh->DestroyComponent();
		}
	}
	UnitMeshes.Reset();
	UStaticMesh* Cone = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cone.Cone"));
	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	UStaticMesh* Sphere = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	const wf::WildfireEnv& Env = Runtime->Session.Env();
	for (const auto& Unit : Env.units)
	{
		UStaticMeshComponent* Mesh = NewObject<UStaticMeshComponent>(this);
		FLinearColor Color;
		if (Unit->type == wf::UnitType::Heli)
		{
			Mesh->SetStaticMesh(Cone);
			Color = FLinearColor(0.9f, 0.1f, 0.1f);  // red helicopters
		}
		else if (Unit->type == wf::UnitType::Crew)
		{
			Mesh->SetStaticMesh(Cube);
			Color = FLinearColor(1.0f, 0.85f, 0.0f);  // yellow engines
		}
		else
		{
			Mesh->SetStaticMesh(Sphere);
			Color = FLinearColor(0.1f, 0.6f, 1.0f);  // blue drones
		}
		Mesh->SetupAttachment(Terrain);
		Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Mesh->SetWorldScale3D(FVector(UnitSizeM / 1.0));  // engine basic shapes are 1 m across
		Mesh->RegisterComponent();
		if (ShapeMaterial != nullptr)
		{
			UMaterialInstanceDynamic* Mid = UMaterialInstanceDynamic::Create(ShapeMaterial, this);
			Mid->SetVectorParameterValue(TEXT("Color"), Color);
			Mesh->SetMaterial(0, Mid);
		}
		UnitMeshes.Add(Mesh);
	}
}

// ================================================================ per-frame view
void AWildfireSimActor::UpdateTerrainColors(bool bForce)
{
	FWildfireRuntime& R = *Runtime;
	if (R.Frames.empty() || R.Vertices.Num() == 0)
	{
		return;
	}
	const wf::MinuteFrame& Frame = R.Frames.front();
	if (!bForce && Frame.t == ShownFrameT && FlickerClock < 0.1f)
	{
		return;  // fire flicker refreshes at ~10 Hz; otherwise only when the minute changes
	}
	FlickerClock = 0.f;
	ShownFrameT = Frame.t;
	const double Now = FPlatformTime::Seconds();
	for (int32 I = 0; I < kN * kN; ++I)
	{
		const uint8 State = Frame.state[static_cast<size_t>(I)];
		FLinearColor C = R.BaseColor[I] * R.Shade[I];
		switch (State)
		{
		case wf::BURNING:
		{
			const float Flicker = 0.5f + 0.5f * FMath::Sin(static_cast<float>(Now * 9.0 + I * 1.7));
			C = FMath::Lerp(FLinearColor(1.0f, 0.18f, 0.0f), FLinearColor(1.0f, 0.75f, 0.05f), Flicker);
			break;
		}
		case wf::BURNED: C = FLinearColor(0.035f, 0.03f, 0.03f) * (0.6f + 0.4f * R.Shade[I]); break;
		case wf::WET: C = FMath::Lerp(C, FLinearColor(0.1f, 0.35f, 1.0f), 0.6f); break;
		case wf::FIREBREAK: C = FLinearColor(0.40f, 0.24f, 0.10f) * R.Shade[I]; break;
		default: break;
		}
		for (int32 K = 0; K < 4; ++K)
		{
			R.Colors[I * 4 + K] = C;
		}
	}
	Terrain->UpdateMeshSection_LinearColor(0, R.Vertices, R.Normals, R.UV0, R.Colors, R.Tangents, true);
}

void AWildfireSimActor::UpdateUnits(float Alpha)
{
	FWildfireRuntime& R = *Runtime;
	if (R.Frames.empty())
	{
		return;
	}
	const wf::MinuteFrame& A = R.Frames[0];
	const wf::MinuteFrame& B = R.Frames.size() > 1 ? R.Frames[1] : R.Frames[0];
	for (int32 I = 0; I < UnitMeshes.Num() && I < static_cast<int32>(A.units.size()); ++I)
	{
		const wf::UnitSnapshot& UA = A.units[static_cast<size_t>(I)];
		const wf::UnitSnapshot& UB = I < static_cast<int32>(B.units.size()) ? B.units[static_cast<size_t>(I)] : UA;
		const double X = FMath::Lerp(UA.x, UB.x, static_cast<double>(Alpha));
		const double Y = FMath::Lerp(UA.y, UB.y, static_cast<double>(Alpha));
		// Hide units far outside the window (helibase, off-map station) and caught crews.
		const double Margin = 1500.0;
		const bool bNear = X > -Margin && X < wf::kMapSizeM + Margin && Y > -Margin && Y < wf::kMapSizeM + Margin;
		const bool bCaught = UA.type == wf::UnitType::Crew && UA.status == wf::UnitStatus::Grounded;
		const bool bDisabledDrone = UA.type == wf::UnitType::Drone && !Runtime->Session.Env().cfg.drone.enabled;
		const double Height = UA.type == wf::UnitType::Heli ? 120.0 : (UA.type == wf::UnitType::Drone ? 80.0 : UnitSizeM / 2);
		UnitMeshes[I]->SetVisibility(bNear && !bCaught && !bDisabledDrone);
		UnitMeshes[I]->SetWorldLocation(SimToWorld(X, Y, Height));
	}
}

void AWildfireSimActor::RefreshHud(float Alpha)
{
	FWildfireRuntime& R = *Runtime;
	const wf::WildfireEnv& Env = R.Session.Env();
	Hud.bReady = !R.Frames.empty();
	Hud.ModeText = Mode == EWildfireRunMode::Bridge ? TEXT("Bridge (Python drives)") : TEXT("Demo");
	if (Mode == EWildfireRunMode::Bridge)
	{
		const bool bClient = R.Server.IsValid() && R.Server->HasClient();
		Hud.StatusText = FString::Printf(TEXT("127.0.0.1:%d - %s"), BridgePort, bClient ? TEXT("Python connected") : TEXT("waiting for Python"));
		Hud.ScenarioText = Env.Ready() ? UTF8_TO_TCHAR(Env.mapId.c_str()) : TEXT("-");
	}
	else
	{
		Hud.StatusText = FString::Printf(TEXT("policy: %s"), DemoPolicy == EWildfireDemoPolicy::NearestFlames ? TEXT("nearest flames") : TEXT("do nothing"));
		Hud.ScenarioText = FString::Printf(TEXT("%s (%d/%d)"), UTF8_TO_TCHAR(R.ScenarioName.c_str()), ScenarioIndex + 1, ScenarioFiles.Num());
	}
	Hud.bPaused = bPaused;
	Hud.MinutesPerSecond = MinutesPerSecond;
	Hud.EpisodeReturn = Mode == EWildfireRunMode::Bridge ? static_cast<float>(R.Session.LastReward()) : EpisodeReturn;
	Hud.bDone = Mode == EWildfireRunMode::Bridge ? R.Session.Done() : R.bDone;
	Hud.Units.Reset();
	Hud.Events.Reset();
	if (!Hud.bReady)
	{
		return;
	}
	const wf::MinuteFrame& F = R.Frames.front();
	Hud.TMin = F.t;
	Hud.Hour = static_cast<float>(F.hour);
	Hud.WindSpeed = static_cast<float>(F.windSpeed);
	Hud.WindFromDeg = static_cast<float>(F.windFrom);
	Hud.BurnedHa = static_cast<float>(F.burnedHa);
	Hud.ValueLost = static_cast<float>(F.valueLost);
	for (int32 I = 0; I < UnitMeshes.Num() && I < static_cast<int32>(F.units.size()); ++I)
	{
		const wf::UnitSnapshot& U = F.units[static_cast<size_t>(I)];
		FWildfireHudUnit H;
		H.Id = UTF8_TO_TCHAR(U.uid.c_str());
		H.Status = UTF8_TO_TCHAR(wf::kUnitStatusNames[static_cast<size_t>(U.status)]);
		H.Order = FString::Printf(TEXT("sector %d %s"), U.sector, *ModeLabel(U.type, U.mode));
		H.World = UnitMeshes[I]->GetComponentLocation();
		H.bVisible = UnitMeshes[I]->IsVisible();
		const double Capacity = U.type == wf::UnitType::Heli ? Env.cfg.heli.bucketL : (U.type == wf::UnitType::Crew ? Env.cfg.crew.tankL : 0.0);
		H.WaterFraction = Capacity > 0 ? static_cast<float>(U.water / Capacity) : 0.f;
		Hud.Units.Add(H);
	}
	// Recent events (drops, sprays, spot fires, firebreaks, caught crews) from the last few minutes on screen.
	const int32 Lookahead = FMath::Min<int32>(static_cast<int32>(R.Frames.size()), 2);
	for (int32 K = 0; K < Lookahead; ++K)
	{
		for (const wf::Event& E : R.Frames[static_cast<size_t>(K)].events)
		{
			FWildfireHudEvent H;
			H.Type = UTF8_TO_TCHAR(E.type.c_str());
			H.World = SimToWorld(E.x, E.y, 10.0);
			H.AgeMinutes = static_cast<float>(K) - Alpha;
			Hud.Events.Add(H);
		}
	}
}

void AWildfireSimActor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (Runtime == nullptr)
	{
		return;
	}
	FWildfireRuntime& R = *Runtime;
	FlickerClock += DeltaSeconds;

	if (Mode == EWildfireRunMode::Bridge && R.Server.IsValid())
	{
		for (const FString& Cmd : R.Server->Poll(MaxBridgeRequestsPerFrame))
		{
			if (Cmd == TEXT("reset"))
			{
				BuildWorld();
			}
			else if (Cmd == TEXT("step"))
			{
				for (const wf::MinuteFrame& F : R.Session.Env().lastFrames)
				{
					R.Frames.push_back(F);
				}
				while (R.Frames.size() > static_cast<size_t>(kMaxQueuedMinutes))
				{
					R.Frames.pop_front();  // training runs faster than real time: show the latest minutes
				}
			}
		}
	}
	else if (Mode == EWildfireRunMode::Demo)
	{
		DemoAdvance();
		if (R.bDone && R.Frames.size() <= 1)
		{
			DoneHoldSeconds += DeltaSeconds;
			if (DoneHoldSeconds > 6.f)
			{
				NextScenario();  // show the result for a few seconds, then the next scenario
			}
		}
	}

	if (!R.bEpisodeLoaded || R.Frames.empty())
	{
		RefreshHud(0.f);
		return;
	}
	if (!bPaused)
	{
		PlayClock += DeltaSeconds * MinutesPerSecond;
	}
	while (PlayClock >= 1.f && R.Frames.size() > 1)
	{
		R.Frames.pop_front();
		PlayClock -= 1.f;
	}
	if (R.Frames.size() <= 1)
	{
		PlayClock = FMath::Min(PlayClock, 1.f);
	}
	const float Alpha = R.Frames.size() > 1 ? FMath::Clamp(PlayClock, 0.f, 1.f) : 0.f;
	UpdateTerrainColors(false);
	UpdateUnits(Alpha);
	RefreshHud(Alpha);
}
