// The ground: a mesh of the whole tile (heights from the Copernicus DEM, colours from WorldCover),
// with the fire drawn by the terrain material from two small textures the simulation updates:
//   StateTex   (128 x 128): R burning, G burned, B wet (remaining), A firebreak
//   OverlayTex (128 x 128): R threat map, G sectors where units work
// Physics never reads these; they are pictures of the simulation state.

#pragma once

#include "CoreMinimal.h"
#include "ProceduralMeshComponent.h"
#include "WildfireTerrainComponent.generated.h"

class FWildfireSimulation;
class UMaterialInstanceDynamic;
class UMaterialInterface;
class UTexture2D;
struct FWildfireViewFrame;

UCLASS()
class WILDFIRE_API UWildfireTerrainComponent : public UProceduralMeshComponent
{
	GENERATED_BODY()

public:
	UWildfireTerrainComponent(const FObjectInitializer& ObjectInitializer);

	/** Rebuild the mesh for a new episode (new tile / window). */
	void BuildTerrain(const FWildfireViewFrame& Frame, const FWildfireSimulation& Sim, UMaterialInterface* Material);

	/** Redraw the cell states (call every simulated minute). */
	void UpdateStates(const FWildfireSimulation& Sim);

	/** Redraw the threat map and working sectors (call every decision). */
	void UpdateOverlay(const FWildfireSimulation& Sim);

	void SetShowThreat(bool bShow);
	void SetShowSectors(bool bShow);
	bool IsShowingThreat() const { return bShowThreat; }
	bool IsShowingSectors() const { return bShowSectors; }

private:
	void Upload(UTexture2D* Texture, const TArray<FColor>& Pixels);

	/** Coarse hills fading out 6 km beyond the tile, so the map does not end in a void. Returns the next section index. */
	int32 BuildSkirt(const FWildfireViewFrame& Frame, const FVector2D& Min, const FVector2D& Max, int32 FirstSection);

	UPROPERTY(Transient) TObjectPtr<UMaterialInstanceDynamic> Material;
	UPROPERTY(Transient) TObjectPtr<UTexture2D> StateTexture;
	UPROPERTY(Transient) TObjectPtr<UTexture2D> OverlayTexture;

	TArray<FColor> StatePixels;
	TArray<FColor> OverlayPixels;
	bool bShowThreat = false;
	bool bShowSectors = false;
};
