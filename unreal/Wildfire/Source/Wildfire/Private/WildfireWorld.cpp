#include "WildfireWorld.h"

#include "Components/StaticMeshComponent.h"
#include "Components/TextRenderComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "GeoReferencingSystem.h"
#include "GeographicCoordinates.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Wildfire.h"
#include "WildfireFireComponent.h"
#include "WildfireMeshKit.h"
#include "WildfireSimSubsystem.h"
#include "WildfireSkyComponent.h"
#include "WildfireTerrainComponent.h"
#include "WildfireVisualSettings.h"

namespace
{
	UMaterialInterface* LoadOrDefault(const TSoftObjectPtr<UMaterialInterface>& Soft, const TCHAR* What)
	{
		if (UMaterialInterface* M = Soft.LoadSynchronous())
		{
			return M;
		}
		UE_LOG(LogWildfire, Warning, TEXT("%s material %s not found: run Tools/build_assets.py (using the default material)"), What, *Soft.ToString());
		return UMaterial::GetDefaultMaterial(MD_Surface);
	}

	template <typename FMake>
	UStaticMesh* MeshOr(const TSoftObjectPtr<UStaticMesh>& Override, FMake Make)
	{
		if (!Override.IsNull())
		{
			if (UStaticMesh* M = Override.LoadSynchronous())
			{
				return M;
			}
		}
		return Make();
	}

	const TCHAR* CategoryName(EFuelCategory C)
	{
		switch (C)
		{
		case EFuelCategory::Grass: return TEXT("grass");
		case EFuelCategory::Shrub: return TEXT("shrub");
		case EFuelCategory::Forest: return TEXT("forest");
		case EFuelCategory::Village: return TEXT("village");
		default: return TEXT("non-fuel");
		}
	}
}

AWildfireWorld::AWildfireWorld()
{
	PrimaryActorTick.bCanEverTick = true;
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);
	Terrain = CreateDefaultSubobject<UWildfireTerrainComponent>(TEXT("Terrain"));
	Terrain->SetupAttachment(Root);
	Vegetation = CreateDefaultSubobject<UWildfireVegetationComponent>(TEXT("Vegetation"));
	Vegetation->SetupAttachment(Root);
	Fire = CreateDefaultSubobject<UWildfireFireComponent>(TEXT("Fire"));
	Fire->SetupAttachment(Root);
	Sky = CreateDefaultSubobject<UWildfireSkyComponent>(TEXT("Sky"));
}

void AWildfireWorld::LoadAssets()
{
	const UWildfireVisualSettings* V = UWildfireVisualSettings::Get();
	TerrainMaterial = LoadOrDefault(V->TerrainMaterial, TEXT("Terrain"));
	UMaterialInterface* Foliage = LoadOrDefault(V->FoliageMaterial, TEXT("Foliage"));
	UMaterialInterface* Flame = LoadOrDefault(V->FlameMaterial, TEXT("Flame"));
	UMaterialInterface* Smoke = LoadOrDefault(V->SmokeMaterial, TEXT("Smoke"));
	UMaterialInterface* Unit = LoadOrDefault(V->UnitMaterial, TEXT("Unit"));
	UMaterialInterface* Water = LoadOrDefault(V->WaterDropMaterial, TEXT("Water drop"));
	MarkerMaterial = LoadOrDefault(V->MarkerMaterial, TEXT("Marker"));

	using namespace WildfireMeshKit;
	VegetationMeshes.Pine = MeshOr(V->PineMesh, [&] { return AleppoPine(this, Foliage); });
	VegetationMeshes.Cedar = MeshOr(V->CedarMesh, [&] { return LebanonCedar(this, Foliage); });
	VegetationMeshes.Oak = MeshOr(V->OakMesh, [&] { return Oak(this, Foliage); });
	VegetationMeshes.Shrub = MeshOr(V->ShrubMesh, [&] { return MaquisShrub(this, Foliage); });
	VegetationMeshes.House = MeshOr(V->HouseMesh, [&] { return VillageHouse(this, Foliage); });

	UnitMeshes.Helicopter = MeshOr(V->HelicopterMesh, [&] { return HelicopterBody(this, Unit); });
	UnitMeshes.MainRotor = RotorDisc(this, Unit, 735.f, 2);
	UnitMeshes.Bucket = BambiBucket(this, Unit);
	UnitMeshes.Cable = Cable(this, Unit);
	UnitMeshes.Truck = MeshOr(V->EngineTruckMesh, [&] { return EngineTruck(this, Unit); });
	UnitMeshes.Drone = MeshOr(V->DroneMesh, [&] { return Quadcopter(this, Unit); });
	UnitMeshes.Curtain = WaterCurtain(this, Water);
	UnitMeshes.WaterMaterial = Water;
	BeaconMesh = Beacon(this, MarkerMaterial);

	Fire->Setup(FlameCards(this, Flame), SmokePuff(this, Smoke));
}

void AWildfireWorld::BeginPlay()
{
	Super::BeginPlay();
	LoadAssets();
	UWildfireSimSubsystem* Sub = GetWorld()->GetSubsystem<UWildfireSimSubsystem>();
	SimSubsystem = Sub;
	if (!Sub)
	{
		UE_LOG(LogWildfire, Error, TEXT("No UWildfireSimSubsystem in this world"));
		return;
	}
	StartedHandle = Sub->OnEpisodeStarted.AddUObject(this, &AWildfireWorld::OnEpisodeStarted);
	MinuteHandle = Sub->OnMinute.AddUObject(this, &AWildfireWorld::OnMinute);
	DecisionHandle = Sub->OnDecision.AddUObject(this, &AWildfireWorld::OnDecision);
	if (Sub->HasEpisode())
	{
		OnEpisodeStarted();
	}
}

void AWildfireWorld::EndPlay(const EEndPlayReason::Type Reason)
{
	if (UWildfireSimSubsystem* Sub = SimSubsystem.Get())
	{
		Sub->OnEpisodeStarted.Remove(StartedHandle);
		Sub->OnMinute.Remove(MinuteHandle);
		Sub->OnDecision.Remove(DecisionHandle);
	}
	Super::EndPlay(Reason);
}

void AWildfireWorld::OnEpisodeStarted()
{
	const UWildfireSimSubsystem* Sub = SimSubsystem.Get();
	if (!Sub || !Sub->HasEpisode())
	{
		return;
	}
	const double T0 = FPlatformTime::Seconds();
	const FWildfireSimulation& Sim = *Sub->GetSimulation();
	ViewFrame.Setup(Sim.GetTile(), Sim.GetScenario().WindowOrigin, UWildfireVisualSettings::Get()->VerticalExaggeration);
	Terrain->BuildTerrain(ViewFrame, Sim, TerrainMaterial);
	Vegetation->BuildVegetation(ViewFrame, Sim, VegetationMeshes);
	Fire->ResetFire(ViewFrame);
	Fire->UpdateFire(Sim);
	RebuildMarkers();
	RebuildUnits();
	SetupGeoReferencing();
	UE_LOG(LogWildfire, Log, TEXT("View built for %s in %.2f s: %d plants and houses, %d terrain sections, terrain bounds %s, material %s"),
		*Sim.GetScenario().TileId, FPlatformTime::Seconds() - T0, Vegetation->NumInstances(), Terrain->GetNumSections(),
		*Terrain->Bounds.GetBox().ToString(), *GetNameSafe(Terrain->GetMaterial(0)));
	OnViewRebuilt.Broadcast();
}

void AWildfireWorld::OnMinute(const TArray<int32>& Changed)
{
	const UWildfireSimSubsystem* Sub = SimSubsystem.Get();
	if (!Sub || !Sub->HasEpisode() || !ViewFrame.IsValid())
	{
		return;
	}
	const FWildfireSimulation& Sim = *Sub->GetSimulation();
	Terrain->UpdateStates(Sim);
	Vegetation->UpdateCells(Sim, Changed);
	Fire->UpdateFire(Sim);

	for (const FSimEvent& E : Sim.LastEvents())
	{
		if (E.UnitId.IsEmpty())
		{
			continue;
		}
		for (AWildfireUnitActor* A : UnitActors)
		{
			if (A && Sim.GetUnits().IsValidIndex(A->GetSlot()) && Sim.GetUnits()[A->GetSlot()]->Id == E.UnitId)
			{
				if (E.Type == TEXT("drop"))
				{
					A->PlayDrop(ViewFrame.ToWorld(E.PosM));
				}
				else if (E.Type == TEXT("spray"))
				{
					A->PlaySpray(ViewFrame.ToWorld(E.PosM));
				}
			}
		}
	}
}

void AWildfireWorld::OnDecision(const FWildfireStepResult& Result)
{
	if (const UWildfireSimSubsystem* Sub = SimSubsystem.Get(); Sub && Sub->HasEpisode())
	{
		Terrain->UpdateOverlay(*Sub->GetSimulation());
	}
}

void AWildfireWorld::AddMarker(const FVector2D& PosM, const FString& Text, const FLinearColor& Color)
{
	UStaticMeshComponent* Pole = NewObject<UStaticMeshComponent>(this);
	Pole->SetupAttachment(Root);
	Pole->SetStaticMesh(BeaconMesh);
	Pole->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Pole->SetCastShadow(false);
	Pole->RegisterComponent();
	Pole->SetWorldLocation(ViewFrame.ToWorld(PosM));
	UMaterialInstanceDynamic* Mid = UMaterialInstanceDynamic::Create(MarkerMaterial, this);
	Mid->SetVectorParameterValue(TEXT("Color"), Color);
	Pole->SetMaterial(0, Mid);
	Markers.Add(Pole);

	UTextRenderComponent* Label = NewObject<UTextRenderComponent>(this);
	Label->SetupAttachment(Root);
	Label->SetText(FText::FromString(Text));
	Label->SetHorizontalAlignment(EHTA_Center);
	Label->SetTextRenderColor(Color.ToFColor(true));
	Label->SetCastShadow(false);
	Label->RegisterComponent();
	Label->SetWorldLocation(ViewFrame.ToWorld(PosM, 40.f));
	MarkerLabels.Add(Label);
}

void AWildfireWorld::RebuildMarkers()
{
	for (UStaticMeshComponent* M : Markers)
	{
		M->DestroyComponent();
	}
	for (UTextRenderComponent* L : MarkerLabels)
	{
		L->DestroyComponent();
	}
	Markers.Reset();
	MarkerLabels.Reset();
	const FWildfireScenario& S = SimSubsystem->GetSimulation()->GetScenario();
	AddMarker(S.HeliBase, TEXT("Helibase"), FLinearColor(0.2f, 0.5f, 1.f));
	AddMarker(S.CrewStation, TEXT("Civil Defense station"), FLinearColor(1.f, 0.15f, 0.1f));
	AddMarker(S.Staging, TEXT("Staging / ICP"), FLinearColor(1.f, 0.85f, 0.1f));
	for (int32 D = 0; D < FMath::Min(2, S.DipSites.Num()); ++D)
	{
		AddMarker(S.DipSites[D], S.bDipSiteAssumed ? TEXT("Dip site (assumed)") : TEXT("Dip site"), FLinearColor(0.1f, 0.9f, 1.f));
	}
	for (int32 W = 0; W < FMath::Min(3, S.WaterPoints.Num()); ++W)
	{
		AddMarker(S.WaterPoints[W], TEXT("Water point"), FLinearColor(0.5f, 0.8f, 1.f));
	}
}

void AWildfireWorld::RebuildUnits()
{
	for (AWildfireUnitActor* A : UnitActors)
	{
		if (A)
		{
			A->Destroy();
		}
	}
	UnitActors.Reset();
	const auto& Units = SimSubsystem->GetSimulation()->GetUnits();
	for (int32 Slot = 0; Slot < Units.Num(); ++Slot)
	{
		FActorSpawnParameters Params;
		Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		AWildfireUnitActor* A = GetWorld()->SpawnActor<AWildfireUnitActor>(ViewFrame.ToWorld(Units[Slot]->Pos), FRotator::ZeroRotator, Params);
		A->Init(Slot, Units[Slot]->Type, Units[Slot]->Id, UnitMeshes, &ViewFrame);
		UnitActors.Add(A);
	}
}

void AWildfireWorld::SetupGeoReferencing()
{
	bGeoValid = false;
	const FWildfireSimulation& Sim = *SimSubsystem->GetSimulation();
	const FWildfireTerrain& Tile = Sim.GetTile();
	if (Tile.Crs.IsEmpty())
	{
		return; // synthetic map, or rotated/mirrored by map variation
	}
	Geo = AGeoReferencingSystem::GetGeoReferencingSystem(this);
	if (!Geo)
	{
		Geo = GetWorld()->SpawnActor<AGeoReferencingSystem>();
	}
	const FIntPoint Origin = Sim.GetScenario().WindowOrigin;
	Geo->PlanetShape = EPlanetShape::FlatPlanet;
	Geo->ProjectedCRS = Tile.Crs;
	Geo->GeographicCRS = TEXT("EPSG:4326");
	Geo->bOriginLocationInProjectedCRS = true;
	Geo->OriginProjectedCoordinatesEasting = Tile.OriginEasting + Origin.Y * Tile.CellM;
	Geo->OriginProjectedCoordinatesNorthing = Tile.OriginNorthing - Origin.X * Tile.CellM;
	Geo->OriginProjectedCoordinatesUp = ViewFrame.BaseElevationM;
	Geo->ApplySettings();

	// Self-check of the axis convention: 1 km toward +Y (south) must lower the latitude.
	FGeographicCoordinates A, B;
	Geo->EngineToGeographic(FVector::ZeroVector, A);
	Geo->EngineToGeographic(FVector(0, 100000, 0), B);
	bGeoValid = B.Latitude < A.Latitude && FMath::Abs(A.Latitude - Tile.CenterLat) < 0.2;
	UE_LOG(LogWildfire, Log, TEXT("GeoReferencing %s: window corner at %.5f N %.5f E (%s)"), *Tile.Crs, A.Latitude, A.Longitude,
		bGeoValid ? TEXT("ok") : TEXT("axis check failed, lat/lon hidden"));
}

FVector AWildfireWorld::FireCenter() const
{
	const UWildfireSimSubsystem* Sub = SimSubsystem.Get();
	if (!Sub || !Sub->HasEpisode() || !ViewFrame.IsValid())
	{
		return FVector(Wildfire::WindowSizeM * 50.0, Wildfire::WindowSizeM * 50.0, 0);
	}
	const TArray<int32>& Burning = Sub->GetSimulation()->GetFire().BurningCells();
	if (Burning.Num() == 0)
	{
		return ViewFrame.ToWorld(FVector2D(Wildfire::WindowSizeM * 0.5f, Wildfire::WindowSizeM * 0.5f));
	}
	FVector2D Sum = FVector2D::ZeroVector;
	for (int32 Cell : Burning)
	{
		Sum += Wildfire::CellCenterM(Cell / Wildfire::MapCells, Cell % Wildfire::MapCells);
	}
	return ViewFrame.ToWorld(Sum / Burning.Num());
}

FVector AWildfireWorld::UnitLocation(int32 Slot) const
{
	return UnitActors.IsValidIndex(Slot) && UnitActors[Slot] ? UnitActors[Slot]->GetActorLocation() : FireCenter();
}

FWildfireHoverInfo AWildfireWorld::Describe(const FVector& WorldPoint) const
{
	FWildfireHoverInfo Info;
	const UWildfireSimSubsystem* Sub = SimSubsystem.Get();
	if (!Sub || !Sub->HasEpisode() || !ViewFrame.IsValid())
	{
		return Info;
	}
	const FWildfireSimulation& Sim = *Sub->GetSimulation();
	const FVector2D PosM = FWildfireViewFrame::ToSimM(WorldPoint);
	const FWildfireTerrain& Tile = Sim.GetTile();
	const int32 TileCell = ViewFrame.TileCellAt(PosM);
	if (TileCell == INDEX_NONE)
	{
		return Info;
	}
	const FLandCoverRule* Rule = Sim.GetConfig().Fire.FindLandCover(Tile.LandCover[TileCell]);
	FString Text = FString::Printf(TEXT("%s  |  %.0f m"), Rule ? *Rule->Name : TEXT("?"), Tile.Elevation[TileCell]);

	int32 Row, Col;
	if (FWildfireViewFrame::WorldToCell(WorldPoint, Row, Col))
	{
		const FWildfireTerrain& W = Sim.GetTerrain();
		const FFireGrid& F = Sim.GetFire();
		const int32 Cell = W.Index(Row, Col);
		Info.bValid = true;
		Info.Row = Row;
		Info.Col = Col;
		const int32 FuelIdx = W.Fuel[Cell];
		Text = FString::Printf(TEXT("cell %d,%d  sector %d\n%s\nfuel %s (%s), value %.1f\n%s%s\nhead ROS %.1f m/min, slope %.0f%%"),
			Row, Col, Wildfire::SectorOfCell(Row, Col), *Text,
			FuelIdx >= 0 ? *Sim.GetConfig().Fire.FuelModels[FuelIdx].Key.ToString() : TEXT("-"), CategoryName(W.Category[Cell]), W.Value[Cell],
			Wildfire::CellStateName(F.GetState(Cell)), F.IsCrown(Cell) && F.GetState(Cell) == ECellState::Burning ? TEXT(" (crown fire)") : TEXT(""),
			F.HeadRos(Cell), 100.f * W.TanSlope[Cell]);
		const float Arrival = Sim.GetArrivalMin().IsValidIndex(Cell) ? Sim.GetArrivalMin()[Cell] : TNumericLimits<float>::Max();
		if (Arrival < 1.0e6f && F.GetState(Cell) != ECellState::Burning)
		{
			Text += FString::Printf(TEXT("\nfire arrives in ~%.0f min (threat %.2f)"), Arrival, Sim.GetThreat()[Cell]);
		}
	}
	else
	{
		Text += TEXT("\noutside the simulated window");
	}
	if (bGeoValid && Geo)
	{
		FGeographicCoordinates G;
		Geo->EngineToGeographic(FVector(WorldPoint.X, WorldPoint.Y, 0), G);
		Text += FString::Printf(TEXT("\n%.5f N  %.5f E"), G.Latitude, G.Longitude);
	}
	Info.Text = Text;
	return Info;
}

void AWildfireWorld::ToggleThreat()
{
	Terrain->SetShowThreat(!Terrain->IsShowingThreat());
}

void AWildfireWorld::ToggleSectors()
{
	Terrain->SetShowSectors(!Terrain->IsShowingSectors());
}

void AWildfireWorld::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	// Marker labels face the camera and stay readable from far away.
	APlayerController* PC = UGameplayStatics::GetPlayerController(this, 0);
	if (!PC)
	{
		return;
	}
	FVector CamLoc;
	FRotator CamRot;
	PC->GetPlayerViewPoint(CamLoc, CamRot);
	for (int32 I = 0; I < MarkerLabels.Num(); ++I)
	{
		UTextRenderComponent* L = MarkerLabels[I];
		const FVector Loc = Markers[I]->GetComponentLocation() + FVector(0, 0, 3700);
		L->SetWorldLocation(Loc);
		L->SetWorldRotation((CamLoc - Loc).Rotation());
		L->SetWorldSize(FMath::Clamp(FVector::Distance(CamLoc, Loc) * 0.02f, 400.f, 12000.f));
	}
}
