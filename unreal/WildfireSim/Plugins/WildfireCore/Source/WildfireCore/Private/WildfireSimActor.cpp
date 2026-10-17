#include "WildfireSimActor.h"

#include <deque>
#include <string>

#include "Components/DirectionalLightComponent.h"
#include "Components/SkyLightComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/SkyLight.h"
#include "EngineUtils.h"
#include "HAL/FileManager.h"
#include "Materials/Material.h"
#include "Math/RandomStream.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "ProceduralMeshComponent.h"
#include "View/WildfireCellObjects.h"
#include "View/WildfireFireVisual.h"
#include "View/WildfireShapeLibrary.h"
#include "View/WildfireTerrain.h"
#include "View/WildfireUnitVisual.h"
#include "View/WildfireVisualCatalog.h"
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
	FWildfireVisualCatalog Catalog;  // what every object looks like (Content/Visuals/objects.json)

	FWildfireTerrain Ground;  // the fine terrain surface (Private/View/WildfireTerrain)
};

namespace
{
constexpr double kCmPerM = 100.0;
constexpr int32 kN = wf::kMapCells;
constexpr int32 kMaxQueuedMinutes = 180;  // bridge mode: drop old minutes if Python runs far ahead of the view

// Views of the simulator's byte arrays (cell states, land cover) for the visual components.
TArrayView<const uint8> CellView(const std::vector<uint8_t>& V) { return MakeArrayView(V.data(), static_cast<int32>(V.size())); }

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
	// Vertex colours show land cover and fire; the engine's debug vertex-colour material (lit) displays them.
	TerrainMaterial = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/EngineDebugMaterials/VertexColorMaterial.VertexColorMaterial"));
	if (TerrainMaterial == nullptr)
	{
		UE_LOG(LogWildfire, Warning, TEXT("VertexColorMaterial not found; terrain uses the default material (no colours)"));
		TerrainMaterial = UMaterial::GetDefaultMaterial(MD_Surface);
	}
	// The sun and sky light come from the game mode; the day/night cycle moves and dims them.
	for (TActorIterator<ADirectionalLight> It(GetWorld()); It; ++It)
	{
		SunLight = Cast<UDirectionalLightComponent>(It->GetLightComponent());
		break;
	}
	for (TActorIterator<ASkyLight> It(GetWorld()); It; ++It)
	{
		SkyLight = It->GetLightComponent();
		break;
	}
	if (SunLight != nullptr)
	{
		SunDayIntensity = SunLight->Intensity;
	}
	if (SkyLight != nullptr)
	{
		SkyDayIntensity = SkyLight->Intensity;
	}

	LoadVisuals();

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

void AWildfireSimActor::LoadVisuals()
{
	// The catalog says what every object looks like; the components below build and update them from it.
	const FString Path = FPaths::Combine(FPaths::ProjectContentDir(), VisualCatalogFile);
	if (!FWildfireVisualCatalog::LoadFromFile(Path, Runtime->Catalog, VisualError))
	{
		UE_LOG(LogWildfire, Error, TEXT("Visual catalog: %s - objects and units are not drawn"), *VisualError);
		return;
	}
	VisualError.Reset();
	const FWildfireVisualCatalog& Catalog = Runtime->Catalog;
	// Engine materials with a "Color" parameter: lit opaque (shapes), additive glow (flames), lit translucent (smoke).
	UMaterialInterface* ShapeMaterial = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	UMaterialInterface* GlowMaterial = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/EngineMaterials/EmissiveMeshMaterial.EmissiveMeshMaterial"));
	UMaterialInterface* SmokeMaterial = LoadObject<UMaterialInterface>(nullptr, TEXT("/Engine/EngineDebugMaterials/M_SimpleTranslucent.M_SimpleTranslucent"));
	Shapes = NewObject<UWildfireShapeLibrary>(this);
	Shapes->Init(ShapeMaterial);

	CellObjects = NewObject<UWildfireCellObjects>(this);
	CellObjects->SetupAttachment(Terrain);
	CellObjects->RegisterComponent();
	CellObjects->Init(Catalog, Shapes);

	Fire = NewObject<UWildfireFireVisual>(this);
	Fire->SetupAttachment(Terrain);
	Fire->RegisterComponent();
	FWildfirePartSpec Sphere;
	Sphere.Shape = TEXT("sphere");
	Fire->Init(Catalog.Fire, GlowMaterial, SmokeMaterial, Shapes->Mesh(Catalog, Sphere));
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
	// The drawn surface's own height, so objects sit exactly on it.
	return Runtime != nullptr ? Runtime->Ground.HeightCm(XMeters, YMeters) : 0.f;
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

	R.Ground.Build(Terrain, TerrainMaterial, MakeArrayView(Env.elevation.data(), static_cast<int32>(Env.elevation.size())), CellView(Env.landcover),
	               R.Catalog, VerticalExaggeration);
	const FWildfireVisualCatalog& Catalog = R.Catalog;
	if (CellObjects != nullptr)
	{
		CellObjects->Populate(*this, Catalog, CellView(Env.landcover), kN, wf::kCellSizeM);
	}
	if (Fire != nullptr)
	{
		Fire->Clear();
	}
	BuildUnits();
}

void AWildfireSimActor::BuildUnits()
{
	// One visual per simulated unit, in the env's unit order (the frames' unit snapshots use the same order).
	for (UWildfireUnitVisual* Visual : UnitVisuals)
	{
		if (Visual != nullptr)
		{
			Visual->DestroyVisual();
		}
	}
	UnitVisuals.Reset();
	if (Shapes == nullptr)
	{
		return;  // no catalog
	}
	for (const auto& Unit : Runtime->Session.Env().units)
	{
		UnitVisuals.Add(UWildfireUnitVisual::Create(this, Terrain, Unit->type, Runtime->Catalog, Shapes, bTrueSizeUnits));
	}
}

// ================================================================ per-frame view
void AWildfireSimActor::UpdateTerrainColors()
{
	// Only the terrain sections near cells that changed state are recoloured (see FWildfireTerrain).
	FWildfireRuntime& R = *Runtime;
	if (!R.Frames.empty())
	{
		R.Ground.UpdateColors(Terrain, CellView(R.Frames.front().state), R.Catalog);
	}
}

void AWildfireSimActor::UpdateFire()
{
	if (Fire == nullptr)
	{
		return;
	}
	const wf::MinuteFrame& Frame = Runtime->Frames.front();
	const FWildfireVisualCatalog& Catalog = Runtime->Catalog;
	Fire->Update(*this, CellView(Frame.state), CellView(Runtime->Session.Env().landcover), wf::BURNING, FWildfireWind::FromCompass(Frame.windFrom, Frame.windSpeed),
	             FPlatformTime::Seconds(), [&Catalog](int32 Code) { return Catalog.Cover(Code).FlameHeightM; });
}

void AWildfireSimActor::UpdateSun(float Hour)
{
	// Sun path from the simulated local hour: rises in the east, south at midday, sets in the west (view only;
	// the physics uses its own day/night rules in configs/). At night a dim bluish "moon" light replaces it.
	if (SunLight == nullptr)
	{
		return;
	}
	const float H = bDayNightCycle ? Hour : 15.f;
	const float P = (H - SunriseHour) / FMath::Max(1.f, SunsetHour - SunriseHour);  // 0 at sunrise, 1 at sunset
	const float Elevation = 62.f * FMath::Sin(PI * P);  // degrees; negative at night
	const float Azimuth = 90.f + 180.f * FMath::Clamp(P, 0.f, 1.f);  // compass degrees
	const float SinE = FMath::Sin(FMath::DegreesToRadians(FMath::Max(Elevation, 2.f)));
	// Day light (warm and weak near the horizon) blended into moonlight through twilight (−6° … +2°).
	const float Day = FMath::Clamp((Elevation + 6.f) / 8.f, 0.f, 1.f);
	const float SunI = SunDayIntensity * FMath::Clamp(SinE * 1.5f, 0.12f, 1.f);
	const float MoonI = SunDayIntensity * 0.04f;
	const FLinearColor SunC = FMath::Lerp(FLinearColor(1.f, 0.55f, 0.3f), FLinearColor(1.f, 0.97f, 0.92f), FMath::Clamp(SinE * 2.5f, 0.f, 1.f));
	const FLinearColor MoonC(0.55f, 0.65f, 1.f);
	const bool bSunUp = Day > 0.5f;
	const float E = FMath::DegreesToRadians(bSunUp ? FMath::Max(Elevation, 2.f) : 40.f);
	const float A = FMath::DegreesToRadians(bSunUp ? Azimuth : 200.f);
	const FVector ToSun(FMath::Sin(A) * FMath::Cos(E), -FMath::Cos(A) * FMath::Cos(E), FMath::Sin(E));  // x east, y south
	SunLight->SetWorldRotation((-ToSun).Rotation());
	SunLight->SetIntensity(FMath::Lerp(MoonI, SunI, Day));
	SunLight->SetLightColor(FMath::Lerp(MoonC, SunC, Day));
	if (SkyLight != nullptr)
	{
		SkyLight->SetIntensity(SkyDayIntensity * FMath::Lerp(0.08f, FMath::Clamp(SinE * 2.f, 0.25f, 1.f), Day));
	}
}

void AWildfireSimActor::UpdateUnits(float Alpha, float DeltaSeconds)
{
	// The sync step for units: hand each visual this minute's and the next minute's snapshot.
	FWildfireRuntime& R = *Runtime;
	if (R.Frames.empty())
	{
		return;
	}
	const wf::MinuteFrame& A = R.Frames[0];
	const wf::MinuteFrame& B = R.Frames.size() > 1 ? R.Frames[1] : R.Frames[0];
	const bool bDronesEnabled = R.Session.Env().cfg.drone.enabled;
	for (int32 I = 0; I < UnitVisuals.Num() && I < static_cast<int32>(A.units.size()); ++I)
	{
		if (UnitVisuals[I] == nullptr)
		{
			continue;
		}
		const wf::UnitSnapshot& UA = A.units[static_cast<size_t>(I)];
		const wf::UnitSnapshot& UB = I < static_cast<int32>(B.units.size()) ? B.units[static_cast<size_t>(I)] : UA;
		// Hidden: far outside the window (helibase, off-map station), caught crews, drones switched off (v1).
		const double X = FMath::Lerp(UA.x, UB.x, static_cast<double>(Alpha));
		const double Y = FMath::Lerp(UA.y, UB.y, static_cast<double>(Alpha));
		const double Margin = 1500.0;
		const bool bNear = X > -Margin && X < wf::kMapSizeM + Margin && Y > -Margin && Y < wf::kMapSizeM + Margin;
		const bool bCaught = UA.type == wf::UnitType::Crew && UA.status == wf::UnitStatus::Grounded;
		const bool bDisabledDrone = UA.type == wf::UnitType::Drone && !bDronesEnabled;
		UnitVisuals[I]->Apply(UA, UB, Alpha, DeltaSeconds, bNear && !bCaught && !bDisabledDrone, !bPaused);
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
	if (!VisualError.IsEmpty())
	{
		Hud.StatusText += TEXT("  |  visual catalog error, see log");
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
	for (int32 I = 0; I < UnitVisuals.Num() && I < static_cast<int32>(F.units.size()); ++I)
	{
		const wf::UnitSnapshot& U = F.units[static_cast<size_t>(I)];
		FWildfireHudUnit H;
		H.Id = UTF8_TO_TCHAR(U.uid.c_str());
		H.Status = UTF8_TO_TCHAR(wf::kUnitStatusNames[static_cast<size_t>(U.status)]);
		H.Order = FString::Printf(TEXT("sector %d %s"), U.sector, *ModeLabel(U.type, U.mode));
		H.World = UnitVisuals[I] != nullptr ? UnitVisuals[I]->GetComponentLocation() : SimToWorld(U.x, U.y, 0.0);
		H.bVisible = UnitVisuals[I] != nullptr && UnitVisuals[I]->IsVisible();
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
	// Cell colours, burned objects and the sun change once per simulated minute; flames flicker at ~12 Hz.
	const bool bNewMinute = R.Frames.front().t != ShownFrameT;
	if (bNewMinute)
	{
		ShownFrameT = R.Frames.front().t;
		UpdateTerrainColors();
		if (CellObjects != nullptr)
		{
			CellObjects->ApplyCellStates(CellView(R.Frames.front().state), wf::BURNED);
		}
		UpdateSun(static_cast<float>(R.Frames.front().hour));
	}
	if (bNewMinute || FlickerClock >= 0.08f)
	{
		FlickerClock = 0.f;
		UpdateFire();
	}
	UpdateUnits(Alpha, DeltaSeconds);
	RefreshHud(Alpha);
}
