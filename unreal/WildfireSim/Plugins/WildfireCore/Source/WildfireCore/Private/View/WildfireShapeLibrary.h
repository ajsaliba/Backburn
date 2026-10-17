// UWildfireShapeLibrary — loads each mesh once and makes one coloured material per colour, shared by every object.
//
// The VisibleSim equivalent is the ObjLoader that each World keeps for its robot type: one mesh in memory, drawn
// for every block with that block's colour. Sharing matters here: tens of thousands of tree parts use a handful of
// materials, which keeps draw calls and memory low.
#pragma once

#include "CoreMinimal.h"
#include "UObject/Object.h"

#include "WildfireShapeLibrary.generated.h"

class UMaterialInterface;
class UStaticMesh;
struct FWildfirePartSpec;
struct FWildfireVisualCatalog;

UCLASS(Transient)
class UWildfireShapeLibrary : public UObject
{
	GENERATED_BODY()

public:
	// BaseMaterial: a lit opaque material with a vector parameter "Color" (the engine's BasicShapeMaterial).
	void Init(UMaterialInterface* InBaseMaterial) { BaseMaterial = InBaseMaterial; }

	UStaticMesh* Mesh(const FWildfireVisualCatalog& Catalog, const FWildfirePartSpec& Part);
	// Shared material for this colour (nullptr if the part keeps the mesh's own materials).
	UMaterialInterface* Paint(const FWildfirePartSpec& Part);

private:
	UPROPERTY()
	TObjectPtr<UMaterialInterface> BaseMaterial;
	UPROPERTY()
	TMap<FString, TObjectPtr<UStaticMesh>> Meshes;
	UPROPERTY()
	TMap<FString, TObjectPtr<UMaterialInterface>> Paints;
};
