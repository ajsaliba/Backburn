// What one episode is (§5.7): which map, where and when the fire starts, the weather, the bases.
//
// FWildfireScenarioRequest is what a caller asks for (the HUD, a Python script through the bridge,
// a frozen evaluation set). Every value left negative/empty is sampled from FScenarioConfig with
// the request's seed, so the same request + seed always gives the same episode.

#pragma once

#include "CoreMinimal.h"
#include "Map/WildfireTerrain.h"
#include "WildfireConfig.h"
#include "WildfireScenario.generated.h"

USTRUCT(BlueprintType)
struct WILDFIRESIM_API FWildfireScenarioRequest
{
	GENERATED_BODY()

	/** Tile id (folder in Data/Tiles). Empty = random tile of Split. "synthetic" = generated map. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scenario") FString TileId;
	/** Tiles to sample from when TileId is empty: train (default) or val. Test tiles must be named explicitly. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scenario") FString Split = TEXT("train");
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scenario") int32 Seed = 42;
	/** Local time of the first decision (hours). Negative = sample. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scenario") float StartHour = -1.f;
	/** 10-m wind speed, m/s. Negative = sample. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scenario") float WindSpeedMps = -1.f;
	/** Wind direction, meteorological "from", degrees. Negative = sample. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scenario") float WindFromDeg = -1.f;
	/** Base moisture: 1 very_dry, 2 dry, 3 moderate. Negative = sample. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scenario") int32 MoistureClass = -1;
	/** First ignition, tile row/col (before variation). Negative = sample. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scenario") FIntPoint IgnitionRowCol = FIntPoint(-1, -1);
	/** Simultaneous fires. Negative = from the config. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scenario") int32 NumFires = -1;
	/** Minutes from ignition to alarm. Negative = sample. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scenario") float AlarmDelayMin = -1.f;
	/** Map variation (rotate/flip, load noise, terrain scale): -1 = config default, 0 off, 1 on. Off for evaluation. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scenario") int32 Variation = -1;
	/** Explicit permission to run on a frozen test tile (evaluation only; never for training). */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Scenario") bool bAllowTestTiles = false;
};

/** Everything resolved: the episode is fully determined by this plus the config. */
USTRUCT(BlueprintType)
struct WILDFIRESIM_API FWildfireScenario
{
	GENERATED_BODY()

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") FString TileId;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") FString TileName;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") FString Split;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") int32 Seed = 0;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") float StartHour = 12.f;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") float WindSpeedMps = 5.f;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") float WindFromDeg = 250.f;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") int32 MoistureClass = 2;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") bool bHotDryWind = false;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") float AlarmDelayMin = 15.f;
	/** Ignitions in window cells (row, col) and their start time relative to the first ignition. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") TArray<FIntPoint> Ignitions;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") TArray<float> IgnitionDelaysMin;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") TArray<float> TurnoutMin;
	/** Map variation applied: clockwise quarter turns, east-west mirror, vertical scale. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") int32 Rotation = 0;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") bool bFlip = false;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") float TerrainScale = 1.f;
	/** Window origin inside the (transformed) tile. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") FIntPoint WindowOrigin = FIntPoint::ZeroValue;
	// Bases, metres in the window frame (may be outside the window).
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") FVector2D HeliBase = FVector2D::ZeroVector;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") FVector2D CrewStation = FVector2D::ZeroVector;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") FVector2D Staging = FVector2D::ZeroVector;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") TArray<FVector2D> DipSites;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") TArray<FVector2D> WaterPoints;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") bool bDipSiteAssumed = false;
	/** Wind shift (v2): minute of the shift (-1 = none) and its size in degrees. */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") float WindShiftAtMin = -1.f;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Scenario") float WindShiftDeltaDeg = 0.f;
};

/** Builds the episode's maps and resolves a request into a scenario. */
namespace Wildfire::ScenarioBuilder
{
	/**
	 * @param OutTile    the whole (transformed) source tile, for the viewer's surroundings
	 * @param OutWindow  the 128 x 128 window the simulation runs on (derived layers filled)
	 */
	WILDFIRESIM_API bool Build(const FWildfireScenarioRequest& Request, const FWildfireConfig& Config,
		const FString& TilesDirectory, FWildfireScenario& OutScenario, FWildfireTerrain& OutTile,
		FWildfireTerrain& OutWindow, FString& OutError);
}
