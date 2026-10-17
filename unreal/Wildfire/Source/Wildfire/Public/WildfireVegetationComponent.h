// Trees, shrubs and houses standing on the cells, as instanced meshes (thousands per draw call).
// Each instance carries custom data the foliage material reads:
//   [0] burn state: 0 alive, 1 burning (glowing), 2 burned (charred)   [1] colour variation
// When a cell burns its plants glow, then become black snags; houses become blackened ruins.

#pragma once

#include "CoreMinimal.h"
#include "Components/SceneComponent.h"
#include "WildfireVegetationComponent.generated.h"

class FWildfireSimulation;
class UInstancedStaticMeshComponent;
class UMaterialInterface;
class UStaticMesh;
struct FWildfireViewFrame;

/** The meshes used for each kind of plant / building (procedural or artist assets). */
USTRUCT()
struct FWildfireVegetationMeshes
{
	GENERATED_BODY()

	UPROPERTY() TObjectPtr<UStaticMesh> Pine;
	UPROPERTY() TObjectPtr<UStaticMesh> Cedar;
	UPROPERTY() TObjectPtr<UStaticMesh> Oak;
	UPROPERTY() TObjectPtr<UStaticMesh> Shrub;
	UPROPERTY() TObjectPtr<UStaticMesh> House;
};

UCLASS()
class WILDFIRE_API UWildfireVegetationComponent : public USceneComponent
{
	GENERATED_BODY()

public:
	void BuildVegetation(const FWildfireViewFrame& Frame, const FWildfireSimulation& Sim, const FWildfireVegetationMeshes& Meshes);

	/** Update the plants of cells whose state changed. */
	void UpdateCells(const FWildfireSimulation& Sim, const TArray<int32>& Cells);

	int32 NumInstances() const;

private:
	enum EKind : uint8 { Pine, Cedar, Oak, Shrub, House, NumKinds };

	struct FPlant
	{
		uint8 Kind = 0;
		int32 Instance = 0;
	};

	UInstancedStaticMeshComponent* MakeLayer(UStaticMesh* Mesh, const TCHAR* Name, float CullDistanceCm);
	void SetBurnState(int32 WindowCell, float State);

	UPROPERTY(Transient) TArray<TObjectPtr<UInstancedStaticMeshComponent>> Layers;

	/** Plants on each window cell (the surroundings never burn, so they are not indexed). */
	TArray<TArray<FPlant>> CellPlants;
	TArray<FTransform> OriginalTransforms[NumKinds];
	TArray<uint8> DrawnState;
};
