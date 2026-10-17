// UWildfireCellObjects — the things standing on the map's cells: trees, shrubs and houses.
//
// In VisibleSim a World places one block per lattice cell and draws all blocks of a type with one shared mesh.
// Here the "lattice" is the 128 x 128 fire grid, and each cell gets a few objects chosen by its land cover
// (Content/Visuals/objects.json, land_cover.<code>.objects). Every object kind is a multi-part assembly (a pine is
// a trunk and two cones); each part of each kind is ONE instanced mesh component, so 80,000 tree parts cost a few
// draw calls. Instance k of a kind uses index k in each of its parts' instanced meshes.
//
// When the simulator marks a cell BURNED, its objects are swapped for their catalog "burned" kind (tree -> snag,
// house -> ruin, shrub -> nothing). That is the only link to the simulation: the cell state, read once a minute.
#pragma once

#include "Components/SceneComponent.h"
#include "CoreMinimal.h"

#include "WildfireCellObjects.generated.h"

class AWildfireSimActor;
class UInstancedStaticMeshComponent;
class UWildfireShapeLibrary;
struct FWildfireVisualCatalog;

UCLASS()
class UWildfireCellObjects : public USceneComponent
{
	GENERATED_BODY()

public:
	// Creates one instanced mesh per part of every kind the catalog can place (and their burned kinds).
	void Init(const FWildfireVisualCatalog& Catalog, UWildfireShapeLibrary* Shapes);
	// Places objects on every cell from its land-cover code (same layout every time: fixed seed).
	void Populate(const AWildfireSimActor& Sim, const FWildfireVisualCatalog& Catalog, TArrayView<const uint8> LandCover, int32 CellsPerSide,
	              double CellSizeM);
	// Swaps the objects of cells that turned BURNED since the last call. BurnedState = the contract's BURNED value.
	void ApplyCellStates(TArrayView<const uint8> State, uint8 BurnedState);

	int32 NumPlaced() const { return Placed.Num(); }

private:
	struct FKind
	{
		FName Name;
		int32 Burned = INDEX_NONE;  // kind index of the burned version
		TArray<FTransform> PartLocal;  // each part relative to the object's ground point (cm)
		TArray<int32> PartMesh;  // index into Meshes, one per part
		int32 Count = 0;  // instances placed so far
	};
	struct FPlaced
	{
		int32 Kind = 0;
		int32 Index = 0;
		FTransform Object;  // ground point, heading and size of this object
	};

	int32 KindOf(FName Name, const FWildfireVisualCatalog& Catalog, UWildfireShapeLibrary* Shapes);
	int32 AddInstance(int32 Kind, const FTransform& Object, TArray<TArray<FTransform>>& PendingPerMesh);
	void Flush(TArray<TArray<FTransform>>& PendingPerMesh);

	TArray<FKind> Kinds;
	TMap<FName, int32> KindIndex;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UInstancedStaticMeshComponent>> Meshes;
	TArray<FPlaced> Placed;
	TArray<int32> CellFirst, CellCount;  // objects of cell i are Placed[CellFirst[i] .. + CellCount[i]]
	TArray<bool> CellBurned;
};
