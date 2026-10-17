// UWildfireFireVisual — flames, smoke and fire light drawn from the simulator's BURNING cells, pushed by the wind.
//
// Fire is not an object with a fixed shape: it is a property of cells (state BURNING in the fire grid). So, like
// VisibleSim recolouring a block when its state changes, the fire is redrawn from the cell states:
//   - flames: thin glowing pyramids on each burning cell, height from the cell's fuel (catalog land_cover
//     flame_height_m), flickering, leaning downwind;
//   - smoke: puffs rising over the largest burning sectors, bent downwind (stronger wind = flatter plume);
//   - light: orange point lights over the largest burning sectors (the scene at night is lit by the fire).
// Wind (FWildfireWind) is the simulator's 10 m wind for the minute on screen; flames and smoke read it.
// Every look number is in the catalog's "fire" block.
#pragma once

#include "Components/SceneComponent.h"
#include "CoreMinimal.h"
#include "WildfireVisualCatalog.h"

#include "WildfireFireVisual.generated.h"

class AWildfireSimActor;
class UMaterialInterface;
class UPointLightComponent;
class UProceduralMeshComponent;
class UStaticMesh;
class UStaticMeshComponent;

// The wind as the view uses it: where it blows to (unit vector, map x east / y south) and how hard.
struct FWildfireWind
{
	FVector BlowsTo = FVector(1, 0, 0);
	float SpeedMps = 0.f;

	// From the simulator's meteorological convention (direction the wind comes FROM, degrees clockwise from north).
	static FWildfireWind FromCompass(double FromDeg, double InSpeedMps);
};

UCLASS()
class UWildfireFireVisual : public USceneComponent
{
	GENERATED_BODY()

public:
	// Glow: additive material with a "Color" parameter (flames). Smoke: lit translucent with "Color". Puff: a sphere.
	void Init(const FWildfireFireSpec& Spec, UMaterialInterface* Glow, UMaterialInterface* Smoke, UStaticMesh* Puff);
	void Clear();
	// Redraws everything for one moment. FlameHeight(code) gives the flame height (m) for a land-cover code.
	void Update(const AWildfireSimActor& Sim, TArrayView<const uint8> State, TArrayView<const uint8> LandCover, uint8 BurningState,
	            const FWildfireWind& Wind, double NowSeconds, TFunctionRef<float(int32)> FlameHeight);

private:
	FWildfireFireSpec Spec;
	UPROPERTY(Transient)
	TObjectPtr<UProceduralMeshComponent> Flames;  // section 0 = outer flame, 1 = bright core
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInterface> OuterMaterial;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInterface> CoreMaterial;
	// Plain components, not instanced: these engine materials are not flagged for instanced meshes and would
	// silently fall back to the default material outside the editor.
	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMeshComponent>> Puffs;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UPointLightComponent>> Lights;
};
