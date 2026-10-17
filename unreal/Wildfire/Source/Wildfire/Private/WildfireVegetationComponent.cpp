#include "WildfireVegetationComponent.h"

#include "Components/InstancedStaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Env/WildfireSimulation.h"
#include "WildfireViewFrame.h"
#include "WildfireVisualSettings.h"

namespace
{
	/** Deterministic pseudo-random number in [0, 1) for (cell, k): the same forest every time. */
	float Rand01(int32 Cell, int32 K)
	{
		uint32 H = (uint32)Cell * 2654435761u + (uint32)K * 40503u + 0x9E3779B9u;
		H ^= H >> 15;
		H *= 2246822519u;
		H ^= H >> 13;
		return (H & 0xFFFFFF) / float(0x1000000);
	}
}

UInstancedStaticMeshComponent* UWildfireVegetationComponent::MakeLayer(UStaticMesh* Mesh, const TCHAR* Name, float CullDistanceCm)
{
	UInstancedStaticMeshComponent* Layer = NewObject<UInstancedStaticMeshComponent>(GetOwner(), Name);
	Layer->SetupAttachment(this);
	Layer->SetStaticMesh(Mesh);
	Layer->SetNumCustomDataFloats(2);
	Layer->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Layer->SetCullDistances(0, (int32)CullDistanceCm);
	Layer->SetCastShadow(true);
	Layer->bAffectDistanceFieldLighting = false;
	Layer->RegisterComponent();
	return Layer;
}

int32 UWildfireVegetationComponent::NumInstances() const
{
	int32 N = 0;
	for (const UInstancedStaticMeshComponent* L : Layers)
	{
		N += L ? L->GetInstanceCount() : 0;
	}
	return N;
}

void UWildfireVegetationComponent::BuildVegetation(const FWildfireViewFrame& Frame, const FWildfireSimulation& Sim, const FWildfireVegetationMeshes& Meshes)
{
	for (UInstancedStaticMeshComponent* L : Layers)
	{
		if (L)
		{
			L->DestroyComponent();
		}
	}
	Layers.Reset();
	const UWildfireVisualSettings* V = UWildfireVisualSettings::Get();
	Layers.Add(MakeLayer(Meshes.Pine, TEXT("Pines"), 900000.f));
	Layers.Add(MakeLayer(Meshes.Cedar, TEXT("Cedars"), 900000.f));
	Layers.Add(MakeLayer(Meshes.Oak, TEXT("Oaks"), 700000.f));
	Layers.Add(MakeLayer(Meshes.Shrub, TEXT("Shrubs"), 350000.f));
	Layers.Last()->SetCastShadow(false); // 1-2 m bushes: their shadows are invisible from the air but cost a lot
	Layers.Add(MakeLayer(Meshes.House, TEXT("Houses"), 1200000.f));

	const FWildfireTerrain& Tile = *Frame.Tile;
	const FIntPoint Origin = Sim.GetScenario().WindowOrigin;
	CellPlants.Reset();
	CellPlants.SetNum(Wildfire::NumCells);
	DrawnState.Init(0, Wildfire::NumCells);

	TArray<FTransform> Transforms[NumKinds];
	TArray<float> Tints[NumKinds];
	TArray<int32> Owners[NumKinds]; // window cell of each instance (-1 = surroundings)

	for (int32 R = 0; R < Tile.Height; ++R)
	{
		for (int32 C = 0; C < Tile.Width; ++C)
		{
			const int32 WR = R - Origin.X;
			const int32 WC = C - Origin.Y;
			const bool bInWindow = WR >= 0 && WC >= 0 && WR < Wildfire::MapCells && WC < Wildfire::MapCells;
			if (!bInWindow && !V->bDrawSurroundings)
			{
				continue;
			}
			const int32 TileCell = Tile.Index(R, C);
			const int32 WindowCell = bInWindow ? WR * Wildfire::MapCells + WC : INDEX_NONE;
			const float Density = bInWindow ? 1.f : 0.35f;
			const int32 Code = Tile.LandCover[TileCell];
			const float Elev = Tile.Elevation[TileCell];

			auto Place = [&](EKind Kind, int32 K, float Scale)
			{
				const FVector2D CellMin = Frame.TileOriginM + FVector2D(C * Tile.CellM, R * Tile.CellM);
				const FVector2D P = CellMin + FVector2D(Rand01(TileCell, 3 * K + 1), Rand01(TileCell, 3 * K + 2)) * Tile.CellM;
				const float Yaw = 360.f * Rand01(TileCell, 3 * K + 3);
				// Sink the base slightly so trunks never float on slopes.
				const FVector Location = Frame.ToWorld(P) - FVector(0, 0, 40);
				Transforms[Kind].Add(FTransform(FRotator(0, Yaw, 0), Location, FVector(Scale)));
				Tints[Kind].Add(0.85f + 0.3f * Rand01(TileCell, 97 + K));
				Owners[Kind].Add(WindowCell);
			};

			switch (Code)
			{
			case 10: // tree cover: pine and oak; cedar in the high cedar reserves
			{
				const float Canopy = Tile.Canopy.IsValidIndex(TileCell) ? Tile.Canopy[TileCell] : 0.5f;
				const int32 Count = FMath::RoundToInt(V->TreesPerForestCell * FMath::Clamp(Canopy / 0.6f, 0.3f, 1.f) * Density + 0.3f * Rand01(TileCell, 0));
				const bool bCedarZone = Elev >= V->CedarAboveM && (Tile.Value[TileCell] >= 50.f || Elev >= V->CedarAboveM + 250.f);
				for (int32 K = 0; K < Count; ++K)
				{
					const EKind Kind = bCedarZone ? Cedar : (Rand01(TileCell, 50 + K) < 0.7f ? Pine : Oak);
					Place(Kind, K, 0.75f + 0.5f * Rand01(TileCell, 70 + K));
				}
				break;
			}
			case 20: // maquis, with the odd oak
			{
				const int32 Count = FMath::RoundToInt(V->BushesPerShrubCell * Density);
				for (int32 K = 0; K < Count; ++K)
				{
					Place(Shrub, K, 0.7f + 0.7f * Rand01(TileCell, 70 + K));
				}
				if (Rand01(TileCell, 40) < 0.15f * Density)
				{
					Place(Oak, 9, 0.6f + 0.3f * Rand01(TileCell, 41));
				}
				break;
			}
			case 30: // grassland: scattered bushes
				if (Rand01(TileCell, 40) < 0.12f * Density)
				{
					Place(Shrub, 0, 0.6f + 0.4f * Rand01(TileCell, 41));
				}
				break;
			case 40: // terraces and orchards: olive trees (small oaks)
				if (Rand01(TileCell, 40) < 0.4f * Density)
				{
					Place(Oak, 0, 0.45f + 0.15f * Rand01(TileCell, 41));
				}
				break;
			case 50: // village houses
			{
				const int32 Count = FMath::Max(1, FMath::RoundToInt(V->HousesPerVillageCell * Density));
				for (int32 K = 0; K < Count; ++K)
				{
					Place(House, K, 0.85f + 0.3f * Rand01(TileCell, 70 + K));
				}
				break;
			}
			default:
				break;
			}
		}
	}

	for (int32 Kind = 0; Kind < NumKinds; ++Kind)
	{
		UInstancedStaticMeshComponent* Layer = Layers[Kind];
		const TArray<int32> Indices = Layer->AddInstances(Transforms[Kind], true, true);
		OriginalTransforms[Kind] = Transforms[Kind];
		for (int32 I = 0; I < Indices.Num(); ++I)
		{
			Layer->SetCustomDataValue(Indices[I], 0, 0.f, false);
			Layer->SetCustomDataValue(Indices[I], 1, Tints[Kind][I], false);
			if (Owners[Kind][I] != INDEX_NONE)
			{
				CellPlants[Owners[Kind][I]].Add({(uint8)Kind, Indices[I]});
			}
		}
		Layer->MarkRenderStateDirty();
	}
	UpdateCells(Sim, Sim.GetFire().BurningCells());
	TArray<int32> All;
	for (int32 I = 0; I < Wildfire::NumCells; ++I)
	{
		if (Sim.GetFire().GetState(I) == ECellState::Burned)
		{
			All.Add(I);
		}
	}
	UpdateCells(Sim, All);
}

void UWildfireVegetationComponent::SetBurnState(int32 WindowCell, float State)
{
	for (const FPlant& Plant : CellPlants[WindowCell])
	{
		UInstancedStaticMeshComponent* Layer = Layers[Plant.Kind];
		Layer->SetCustomDataValue(Plant.Instance, 0, State, false);
		if (State >= 2.f)
		{
			// Burned: trees become thin black snags, shrubs collapse, houses become low ruins.
			FTransform T = OriginalTransforms[Plant.Kind][Plant.Instance];
			const FVector S = T.GetScale3D();
			T.SetScale3D(Plant.Kind == House ? S * FVector(1.f, 1.f, 0.55f) : Plant.Kind == Shrub ? S * FVector(0.6f, 0.6f, 0.25f) : S * FVector(0.3f, 0.3f, 0.85f));
			Layer->UpdateInstanceTransform(Plant.Instance, T, true, false, true);
		}
		else if (DrawnState[WindowCell] >= 2)
		{
			Layer->UpdateInstanceTransform(Plant.Instance, OriginalTransforms[Plant.Kind][Plant.Instance], true, false, true);
		}
	}
}

void UWildfireVegetationComponent::UpdateCells(const FWildfireSimulation& Sim, const TArray<int32>& Cells)
{
	if (CellPlants.Num() != Wildfire::NumCells)
	{
		return;
	}
	const FFireGrid& Fire = Sim.GetFire();
	bool bChanged = false;
	for (int32 Cell : Cells)
	{
		if (!CellPlants.IsValidIndex(Cell) || CellPlants[Cell].Num() == 0)
		{
			continue;
		}
		const ECellState S = Fire.GetState(Cell);
		const uint8 Wanted = S == ECellState::Burned ? 2 : S == ECellState::Burning ? 1 : 0;
		if (Wanted != DrawnState[Cell])
		{
			SetBurnState(Cell, Wanted);
			DrawnState[Cell] = Wanted;
			bChanged = true;
		}
	}
	if (bChanged)
	{
		for (UInstancedStaticMeshComponent* L : Layers)
		{
			L->MarkRenderStateDirty();
		}
	}
}
