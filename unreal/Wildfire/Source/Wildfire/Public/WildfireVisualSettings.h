// Project Settings > Wildfire > Visuals: how the simulation is drawn. View only, never physics.
//
// Materials are assets made by Tools/build_assets.py (re-run it after changing the script).
// Meshes are built procedurally at start-up (FWildfireMeshKit); assign a mesh here to replace a
// placeholder with an artist asset (e.g. a scanned pine from Fab) without touching code.

#pragma once

#include "CoreMinimal.h"
#include "Engine/DeveloperSettings.h"
#include "WildfireVisualSettings.generated.h"

class UMaterialInterface;
class UMaterialParameterCollection;
class UStaticMesh;

UCLASS(Config = Game, DefaultConfig, meta = (DisplayName = "Visuals"))
class WILDFIRE_API UWildfireVisualSettings : public UDeveloperSettings
{
	GENERATED_BODY()

public:
	UWildfireVisualSettings();
	virtual FName GetCategoryName() const override { return TEXT("Wildfire"); }
	static const UWildfireVisualSettings* Get() { return GetDefault<UWildfireVisualSettings>(); }

	// ---- materials (Tools/build_assets.py)
	UPROPERTY(Config, EditAnywhere, Category = "Materials") TSoftObjectPtr<UMaterialInterface> TerrainMaterial;
	UPROPERTY(Config, EditAnywhere, Category = "Materials") TSoftObjectPtr<UMaterialInterface> FoliageMaterial;
	UPROPERTY(Config, EditAnywhere, Category = "Materials") TSoftObjectPtr<UMaterialInterface> FlameMaterial;
	UPROPERTY(Config, EditAnywhere, Category = "Materials") TSoftObjectPtr<UMaterialInterface> SmokeMaterial;
	UPROPERTY(Config, EditAnywhere, Category = "Materials") TSoftObjectPtr<UMaterialInterface> UnitMaterial;
	UPROPERTY(Config, EditAnywhere, Category = "Materials") TSoftObjectPtr<UMaterialInterface> WaterDropMaterial;
	UPROPERTY(Config, EditAnywhere, Category = "Materials") TSoftObjectPtr<UMaterialInterface> MarkerMaterial;
	/** Values every material reads each frame (FireGlow). */
	UPROPERTY(Config, EditAnywhere, Category = "Materials") TSoftObjectPtr<UMaterialParameterCollection> ParameterCollection;

	// ---- optional artist meshes (empty = procedural placeholder)
	UPROPERTY(Config, EditAnywhere, Category = "Meshes") TSoftObjectPtr<UStaticMesh> PineMesh;
	UPROPERTY(Config, EditAnywhere, Category = "Meshes") TSoftObjectPtr<UStaticMesh> CedarMesh;
	UPROPERTY(Config, EditAnywhere, Category = "Meshes") TSoftObjectPtr<UStaticMesh> OakMesh;
	UPROPERTY(Config, EditAnywhere, Category = "Meshes") TSoftObjectPtr<UStaticMesh> ShrubMesh;
	UPROPERTY(Config, EditAnywhere, Category = "Meshes") TSoftObjectPtr<UStaticMesh> HouseMesh;
	UPROPERTY(Config, EditAnywhere, Category = "Meshes") TSoftObjectPtr<UStaticMesh> HelicopterMesh;
	UPROPERTY(Config, EditAnywhere, Category = "Meshes") TSoftObjectPtr<UStaticMesh> EngineTruckMesh;
	UPROPERTY(Config, EditAnywhere, Category = "Meshes") TSoftObjectPtr<UStaticMesh> DroneMesh;

	// ---- terrain
	/** Terrain vertex spacing, metres (the cells stay 30 m; this only smooths the look). */
	UPROPERTY(Config, EditAnywhere, Category = "Terrain", meta = (ClampMin = "5", ClampMax = "30")) float TerrainVertexSpacingM = 15.f;
	/** Vertical exaggeration of the drawn terrain (1 = true scale). View only. */
	UPROPERTY(Config, EditAnywhere, Category = "Terrain", meta = (ClampMin = "0.5", ClampMax = "3")) float VerticalExaggeration = 1.f;
	/** Draw the whole source tile around the 128 x 128 simulated window. */
	UPROPERTY(Config, EditAnywhere, Category = "Terrain") bool bDrawSurroundings = true;

	// ---- vegetation (counts are per 30 m cell at full canopy)
	UPROPERTY(Config, EditAnywhere, Category = "Vegetation", meta = (ClampMin = "0", ClampMax = "12")) int32 TreesPerForestCell = 5;
	UPROPERTY(Config, EditAnywhere, Category = "Vegetation", meta = (ClampMin = "0", ClampMax = "12")) int32 BushesPerShrubCell = 6;
	UPROPERTY(Config, EditAnywhere, Category = "Vegetation", meta = (ClampMin = "0", ClampMax = "6")) int32 HousesPerVillageCell = 2;
	/** Above this altitude (m) pine forest turns to Lebanon cedar (the cedar groves sit at 1,400-2,000 m). */
	UPROPERTY(Config, EditAnywhere, Category = "Vegetation") float CedarAboveM = 1400.f;

	// ---- fire
	UPROPERTY(Config, EditAnywhere, Category = "Fire", meta = (ClampMin = "100", ClampMax = "20000")) int32 MaxFlames = 6000;
	UPROPERTY(Config, EditAnywhere, Category = "Fire", meta = (ClampMin = "0", ClampMax = "2000")) int32 MaxSmokePuffs = 600;
	UPROPERTY(Config, EditAnywhere, Category = "Fire", meta = (ClampMin = "0", ClampMax = "16")) int32 MaxFireLights = 6;
	/** Brightness of glowing cells, flames and embers. */
	UPROPERTY(Config, EditAnywhere, Category = "Fire") float FireEmissiveScale = 25.f;
	/** Fire glow multiplier in full daylight: real flames are ~10^4 cd/m2, as bright as sunlit ground (75,000 lux)... */
	UPROPERTY(Config, EditAnywhere, Category = "Fire") float FireGlowDay = 400.f;
	/** ...and at night (auto-exposure already brightens a dark scene). */
	UPROPERTY(Config, EditAnywhere, Category = "Fire") float FireGlowNight = 8.f;

	// ---- sky
	/** Calendar day used for the sun position (Lebanon, fire season; Oct 2019 fires). */
	UPROPERTY(Config, EditAnywhere, Category = "Sky") FIntVector SunDate = FIntVector(2019, 10, 15);
	/** UTC offset of local time (Lebanon: +2, +3 in summer time). */
	UPROPERTY(Config, EditAnywhere, Category = "Sky") float TimeZone = 2.f;
	UPROPERTY(Config, EditAnywhere, Category = "Sky") bool bDaylightSaving = true;
	/** Sun intensity at noon, lux. */
	UPROPERTY(Config, EditAnywhere, Category = "Sky") float SunLux = 75000.f;
	/** Moonlight at night, lux, so the night terrain stays readable around the fire glow. */
	UPROPERTY(Config, EditAnywhere, Category = "Sky") float MoonLux = 0.6f;

	// ---- exposure (set on the command camera, so it wins over any post-process volume in the level)
	/** Darkest scene auto-exposure may brighten, EV100. Moonlit ground (0.6 lux) is about EV100 -1.6. */
	UPROPERTY(Config, EditAnywhere, Category = "Exposure") float ExposureMinEV100 = -3.f;
	/** Brightest scene auto-exposure may darken, EV100 (sunlit ground at noon is about 15). */
	UPROPERTY(Config, EditAnywhere, Category = "Exposure") float ExposureMaxEV100 = 16.f;
	/** Exposure bias at night, EV stops: below 0 keeps night darker than day while the ground stays readable. */
	UPROPERTY(Config, EditAnywhere, Category = "Exposure") float NightExposureBias = -2.f;
};
