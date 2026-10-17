// Every tunable number of the simulator, in one place (PROJECT.md §5.8 and configs/*.yaml).
//
// Tags in the comments (they become tooltips in Project Settings > Wildfire):
//   [SOURCED]    published value, approximate for Lebanon   (yaml: 🟡)
//   [ASSUMPTION] our own assumption -> sensitivity analysis (yaml: 🔴)
//
// Ranges are FVector2D with X = min, Y = max. The simulation copies this struct when an episode
// starts, so changing a setting never alters an episode that is already running.

#pragma once

#include "CoreMinimal.h"
#include "WildfireConfig.generated.h"

/** Fuel category: decides burn time, line-cutting rate, water needed and spotting. */
UENUM(BlueprintType)
enum class EFuelCategory : uint8
{
	Grass,
	Shrub,
	Forest,
	Village,
	NonFuel,
};

/** One Anderson (1982) fire behaviour fuel model, in the US units Rothermel (1972) was written in. */
USTRUCT(BlueprintType)
struct WILDFIRESIM_API FFuelModelParams
{
	GENERATED_BODY()

	/** Key used by the land-cover rules, e.g. FM10. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fuel") FName Key;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fuel") FString Description;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fuel") EFuelCategory Category = EFuelCategory::Grass;
	/** 1-h dead fuel load, US short tons per acre. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fuel") float Load1h = 0.f;
	/** 10-h dead fuel load, tons/acre. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fuel") float Load10h = 0.f;
	/** 100-h dead fuel load, tons/acre. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fuel") float Load100h = 0.f;
	/** Live fuel load, tons/acre. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fuel") float LoadLive = 0.f;
	/** Surface-area-to-volume ratio of 1-h fuel, 1/ft. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fuel") float Sav1h = 2000.f;
	/** Surface-area-to-volume ratio of live fuel, 1/ft. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fuel") float SavLive = 1500.f;
	/** Fuel bed depth, ft. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fuel") float DepthFt = 1.f;
	/** Dead fuel moisture of extinction, percent. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fuel") float MxDeadPct = 25.f;
	/** [SOURCED] Wind adjustment factor: midflame wind = this x 10-m wind (Andrews 2012). Canopy-sheltered fuels ~0.2. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fuel") float WindAdjustment = 0.4f;
};

/** One dead/live fuel moisture scenario (Scott & Burgan 2005), percent. */
USTRUCT(BlueprintType)
struct WILDFIRESIM_API FMoistureClass
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Moisture") FName Name;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Moisture") float Dead1hPct = 6.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Moisture") float Dead10hPct = 7.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Moisture") float Dead100hPct = 8.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Moisture") float LivePct = 90.f;
};

/** How one ESA WorldCover land-cover class becomes fuel, value and truck speed. */
USTRUCT(BlueprintType)
struct WILDFIRESIM_API FLandCoverRule
{
	GENERATED_BODY()

	/** ESA WorldCover code (10 tree, 20 shrub, 30 grass, 40 crop, 50 built, 60 bare, 70 snow, 80 water, 90 wetland, 95 mangrove, 100 moss). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Land cover") int32 Code = 0;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Land cover") FString Name;
	/** Fuel model key; None = never burns (NONFUEL). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Land cover") FName FuelModel;
	/** [ASSUMPTION] Fuel model used instead when canopy cover is below SparseCanopyBelow (open forest). None = no switch. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Land cover") FName SparseFuelModel;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Land cover") float SparseCanopyBelow = 0.f;
	/** [ASSUMPTION] Fuel load multiplier of this class (crop = low grass). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Land cover") float LoadMultiplier = 1.f;
	/** [ASSUMPTION] Value weight per cell (village 100, farm 20, forest 1, shrub 0.5, grass 0.3). Used when a tile has no value layer. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Land cover") float Value = 0.f;
	/** [ASSUMPTION] Truck speed factor on this cover (x drive speed); 0 = impassable. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Land cover") float RoutingSpeedFactor = 1.f;
};

USTRUCT(BlueprintType)
struct WILDFIRESIM_API FCrownFireConfig
{
	GENERATED_BODY()

	/** Crown-fire proxy (Rothermel 1991), accepted 2026-10-14 (W3). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crown") bool bEnabled = true;
	/** [ASSUMPTION] Active when the CURRENT moisture class index is this dry or drier (0 extreme, 1 very_dry). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crown") int32 MaxMoistureClass = 1;
	/** [ASSUMPTION] 10-m wind at or above this, m/s. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crown") float MinWindMps = 7.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crown") FName ReferenceFuel = TEXT("FM10");
	/** [SOURCED] Crown ROS = this x FM10 surface ROS (Rothermel 1991). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crown") float RosFactor = 3.34f;
	/** [SOURCED] FM10 evaluated at midflame wind = this x 20-ft wind (Rothermel 1991). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crown") float MidflameFactor = 0.4f;
	/** [SOURCED] 20-ft wind = 10-m wind / this (Lawson & Armitage 2008). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crown") float Wind10mTo20ft = 1.15f;
	/** [ASSUMPTION] Crown cells throw embers this many times as often. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crown") float SpotMultiplier = 2.f;
};

USTRUCT(BlueprintType)
struct WILDFIRESIM_API FSpottingConfig
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spotting") bool bEnabled = true;
	/** [ASSUMPTION] No spotting below this 10-m wind speed, m/s. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spotting") float WindThresholdMps = 6.f;
	/** [ASSUMPTION] Ember probability per flaming cell per minute at MaxWindMps (linear ramp from the threshold). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spotting") float ProbPerMinAtMax = 0.004f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spotting") float MaxWindMps = 12.f;
	/** Landing distance downwind, cells (§5.3). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spotting") FVector2D DistanceCells = FVector2D(2.f, 5.f);
	/** [ASSUMPTION] Sideways scatter, cells (1 sigma). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spotting") float LateralSigmaCells = 0.7f;
	/** [ASSUMPTION] Grass embers burn out too fast to start spot fires. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spotting") bool bGrassThrowsEmbers = false;
};

USTRUCT(BlueprintType)
struct WILDFIRESIM_API FWaterEffectConfig
{
	GENERATED_BODY()

	/** [ASSUMPTION] k: a WET cell resists ignition this many minutes, then becomes UNBURNED. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Water") float WetDurationMin = 30.f;
	/** [ASSUMPTION] Water on a BURNING cell can put it out (-> WET). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Water") bool bExtinguishBurning = true;
	/** [ASSUMPTION] Effective litres that put out a burning grass cell (one 700 L drop x 0.5). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Water") float ExtinguishGrassL = 350.f;
	/** [ASSUMPTION] Effective litres that put out a burning shrub cell. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Water") float ExtinguishShrubL = 700.f;
	/** [ASSUMPTION] Effective litres that put out a burning forest cell. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Water") float ExtinguishForestL = 700.f;
	/** [ASSUMPTION] Effective litres that put out a burning village cell. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Water") float ExtinguishVillageL = 700.f;
};

/** Fire physics (§5.3). */
USTRUCT(BlueprintType)
struct WILDFIRESIM_API FFireConfig
{
	GENERATED_BODY()

	FFireConfig();

	/** Anderson (1982) fuel models used by the land-cover rules. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fuel") TArray<FFuelModelParams> FuelModels;
	/** WorldCover class -> fuel model, value and truck speed. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fuel") TArray<FLandCoverRule> LandCover;

	// Rothermel (1972) / Albini (1976) constants, the same for every Anderson model.
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Rothermel") float ParticleDensityLbFt3 = 32.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Rothermel") float HeatContentBtuLb = 8000.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Rothermel") float TotalMineral = 0.0555f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Rothermel") float EffectiveMineral = 0.010f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Rothermel") float Sav10h = 109.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Rothermel") float Sav100h = 30.f;
	/** [ASSUMPTION] Cap on the Anderson (1983) length-to-breadth ratio of the spread ellipse. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Rothermel") float MaxLengthToBreadth = 8.f;
	/** Fuel-load multipliers precomputed in the coefficient table (map variation picks the nearest). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Rothermel") TArray<float> LoadMultipliers;

	/** [ASSUMPTION] Minutes a grass cell flames before it can burn out. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Burn time") float BurnMinGrass = 2.f;
	/** [ASSUMPTION] Minutes a shrub cell flames. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Burn time") float BurnMinShrub = 8.f;
	/** [ASSUMPTION] Minutes a forest cell flames. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Burn time") float BurnMinForest = 20.f;
	/** [ASSUMPTION] Minutes a village cell flames. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Burn time") float BurnMinVillage = 30.f;
	/** [ASSUMPTION] An edge cell whose front still advances keeps burning at most this long after its flaming time. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Burn time") float MaxEdgeBurnMin = 360.f;

	/** Moisture classes, index order dry -> wet: extreme, very_dry, dry, moderate, humid. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Moisture") TArray<FMoistureClass> MoistureClasses;
	/** [ASSUMPTION] One class drier from this hour (local time)... */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Moisture") float AfternoonStartHour = 12.f;
	/** ...until this hour. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Moisture") float AfternoonEndHour = 18.f;
	/** [ASSUMPTION] One class wetter from this hour (wraps midnight)... */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Moisture") float NightStartHour = 20.f;
	/** ...until this hour. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Moisture") float NightEndHour = 6.f;

	/** Sub-steps keep ROS x dt / cell <= this for the fastest cell near the fire. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spread") float MaxCourant = 1.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spread") int32 MaxSubsteps = 4;
	/** Spread-potential observation channel = ROS / this, clipped to 1 (m/min). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spread") float RosNormMPerMin = 30.f;
	/** [ASSUMPTION] Per-cell lognormal ROS noise, drawn once per episode (sigma of ln). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spread") float RosNoiseSigma = 0.15f;
	/** [ASSUMPTION] Slope factor uses tan(slope) <= this (Rothermel's lab data never went steeper than 45 deg). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spread") float MaxTanSlope = 1.f;
	/** [ASSUMPTION] No cell spreads faster than this, m/min (after crown and noise). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spread") float MaxRosMPerMin = 120.f;
	/** [ASSUMPTION] Threat map horizon: a cell the fire reaches in this many minutes or later has threat 0. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spread") float ThreatHorizonMin = 360.f;

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crown") FCrownFireConfig Crown;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Water") FWaterEffectConfig Water;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Spotting") FSpottingConfig Spotting;

	/** Find a fuel model by key; INDEX_NONE if missing. */
	int32 FindFuelModel(FName Key) const;
	/** Find the rule of a WorldCover code; nullptr if missing. */
	const FLandCoverRule* FindLandCover(int32 Code) const;
	float BurnMinutes(EFuelCategory Category) const;
	float ExtinguishLitres(EFuelCategory Category) const;
};

/** Water-bombing helicopter, e.g. AB 212 / Huey II with a Bambi bucket (§5.4, §5.8). */
USTRUCT(BlueprintType)
struct WILDFIRESIM_API FHeliConfig
{
	GENERATED_BODY()

	/** [SOURCED] Bucket, litres (news/interviews: 700-800 L). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Helicopter") float BucketL = 700.f;
	/** [SOURCED] Hover-fill time at the dip site, min. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Helicopter") float FillMin = 1.5f;
	/** [ASSUMPTION] Loaded cruise speed, km/min (~120 km/h). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Helicopter") float SpeedKmPerMin = 2.f;
	/** [ASSUMPTION] Time over the target for one drop, min. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Helicopter") float DropMin = 0.5f;
	/** [ASSUMPTION] Random drop error after drift compensation, m (1 sigma). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Helicopter") float AimErrorSigmaM = 12.f;
	/** [ASSUMPTION] Water drifts downwind this many metres per m/s of wind (the script aims upwind). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Helicopter") float DriftMPerMps = 3.f;
	/** [ASSUMPTION] Fuel endurance, min. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Helicopter") float EnduranceMin = 120.f;
	/** [ASSUMPTION] Refuel turnaround at the base, min. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Helicopter") float RefuelMin = 20.f;
	/** [ASSUMPTION] Head home when fuel left < time-to-base + this reserve, min. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Helicopter") float FuelReserveMin = 10.f;
	/** [SOURCED] Grounded from this hour (simplified night rule)... */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Helicopter") float NightStartHour = 18.f;
	/** ...until this hour. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Helicopter") float NightEndHour = 6.f;
	/** [ASSUMPTION] Off-map helibase distance from the window centre, km (random bearing). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Helicopter") FVector2D BaseDistanceKm = FVector2D(8.f, 25.f);
	/** [ASSUMPTION] Crew to the aircraft + start-up after the alarm, min. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Helicopter") FVector2D TurnoutMin = FVector2D(5.f, 10.f);
	/** [ASSUMPTION] Share of a drop that reaches the fuel (drift, canopy interception). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Helicopter") float DeliveryEfficiency = 0.5f;
};

/** Engine crew: one truck with a tank + ~15-20 people (Civil Defense + volunteers). */
USTRUCT(BlueprintType)
struct WILDFIRESIM_API FCrewConfig
{
	GENERATED_BODY()

	/** [ASSUMPTION] Truck tank, litres (light wildland engine). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") float TankL = 1500.f;
	/** [ASSUMPTION] Litres sprayed per minute on the target cell in ATTACK. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") float SprayLPerMin = 200.f;
	/** [ASSUMPTION] Hose stream: share that reaches the fuel. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") float DeliveryEfficiency = 1.f;
	/** [ASSUMPTION] Minutes from the alarm until the engine leaves the station. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") FVector2D TurnoutMin = FVector2D(5.f, 10.f);
	/** [ASSUMPTION] A village of at least this many cells has a Civil Defense station. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") int32 StationMinCells = 6;
	/** [ASSUMPTION] No such village in the tile -> station off-map at this distance, km. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") float OffmapStationKm = 5.f;
	/** [ASSUMPTION] Hose reach from the truck, cells. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") int32 HoseReachCells = 3;
	/** [ASSUMPTION] Refill time at a water point, min. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") float FillMin = 10.f;
	/** [ASSUMPTION] Walking speed along the line on flat ground, km/h (Tobler slope factor applies). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") float WalkSpeedKmh = 3.f;
	/** [ASSUMPTION] Truck speed off-road/tracks on flat ground, km/h (x land-cover factor x Tobler). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") float DriveSpeedKmh = 15.f;
	/** Auto-retreat if fire is within this many cells (§5.4). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") int32 SafetyRadiusCells = 2;
	/** [ASSUMPTION] Also retreat when the threat map predicts the fire at the crew's cell within this many minutes
	 *  (a wind-driven grass head covers 2 cells in under a minute); ATTACK positions need twice this margin. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") float SafetyArrivalMin = 10.f;
	/** [ASSUMPTION] Retreat until the fire is at least this far, cells. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") int32 RetreatClearanceCells = 5;
	/** Retreat checks this many directions and picks the safest clear path. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") int32 EscapeDirections = 16;
	/** [SOURCED] Line production in grass, m per minute (NWCG-style, whole crew). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") float LineRateGrass = 4.f;
	/** [SOURCED] Line production in shrub/maquis, m/min. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") float LineRateShrub = 1.5f;
	/** [SOURCED] Line production in forest, m/min. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") float LineRateForest = 2.f;
	/** [ASSUMPTION] Line production in village gardens, m/min. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") float LineRateVillage = 1.f;
	/** [ASSUMPTION] Steeper than this grade on a 30 m step: no truck. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") float MaxGrade = 0.35f;
	/** [ASSUMPTION] A built-up cell with this many built-up neighbours has lanes too narrow for the truck. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") int32 VillageCoreNeighbours = 8;
	/** [ASSUMPTION] Staging point (retreat target, drone home) this many cells upwind of the ignition. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") int32 StagingDistanceCells = 50;
	/** [ASSUMPTION] Used only if the window has no water point, km. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Crew") float OffmapWaterPointKm = 3.f;

	float LineRate(EFuelCategory Category) const;
};

/** Scout drone (§5.4). Disabled in v1: slots exist, masked to RETURN, seen mask all 1s. */
USTRUCT(BlueprintType)
struct WILDFIRESIM_API FDroneConfig
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Drone") bool bEnabled = false;
	/** [ASSUMPTION] Cruise speed, m/s. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Drone") float SpeedMps = 10.f;
	/** [ASSUMPTION] Reveals this many cells square around itself. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Drone") int32 FootprintCells = 7;
	/** [ASSUMPTION] Battery endurance, min. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Drone") float EnduranceMin = 30.f;
	/** [ASSUMPTION] Battery swap at the staging point, min. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Drone") float SwapMin = 10.f;
};

/** One component of the fire-season wind direction climatology (meteorological "from", degrees). */
USTRUCT(BlueprintType)
struct WILDFIRESIM_API FWindDirectionMode
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Wind") float Weight = 1.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Wind") float MeanDeg = 250.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Wind") float StdDeg = 30.f;
};

/** Per-episode scenario sampling (§5.7). Training only; frozen evaluation sets fix every value. */
USTRUCT(BlueprintType)
struct WILDFIRESIM_API FScenarioConfig
{
	GENERATED_BODY()

	FScenarioConfig();

	/** Simultaneous fires: 1 in v1, 2 from W4, up to 3 in W5. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Ignition") int32 NumFires = 1;
	/** [ASSUMPTION] Ignition weight multiplier for cells within NearValueRadiusM of a village or farm. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Ignition") float NearValueBoost = 4.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Ignition") float NearValueRadiusM = 1000.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Ignition") int32 MinSeparationCells = 20;
	/** Later fires start this many minutes after the first (one value picked at random). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Ignition") TArray<float> ExtraFireDelaysMin;

	/** Map variation (training only): rot90 x flip, fuel-load noise, terrain exaggeration. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Variation") bool bVariation = true;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Variation") bool bRotateFlip = true;
	/** [ASSUMPTION] Lognormal per-cell fuel-load noise (smoothed). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Variation") float FuelLoadSigma = 0.10f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Variation") int32 NoiseSmoothCells = 4;
	/** [ASSUMPTION] Vertical terrain scale range. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Variation") FVector2D TerrainExaggeration = FVector2D(0.85f, 1.15f);

	/** 10-m wind speed, uniform, m/s. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Wind") FVector2D WindSpeedMps = FVector2D(2.f, 12.f);
	/** [ASSUMPTION] Fire-season climatology: sea breeze (W/SW) + the dry easterly "sharqiyeh" of Oct 2019. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Wind") TArray<FWindDirectionMode> WindDirections;
	/** [ASSUMPTION] Probability of the "Oct 2019" hot dry easterly scenario. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Wind") float HotDryWindProb = 0.2f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Wind") FVector2D HotDryWindSpeedMps = FVector2D(8.f, 12.f);
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Wind") float HotDryWindMeanDeg = 90.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Wind") float HotDryWindStdDeg = 20.f;
	/** Noise of the 1-hour forecast in the status vector. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Wind") float ForecastSpeedSigmaMps = 1.f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Wind") float ForecastDirSigmaDeg = 15.f;
	/** v2 (W4): one random wind shift mid-episode. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Wind") bool bWindShift = false;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Wind") FVector2D WindShiftTimeMin = FVector2D(60.f, 300.f);
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Wind") FVector2D WindShiftDeltaDeg = FVector2D(45.f, 135.f);

	/** Base moisture class probabilities (fire season June-Oct). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Moisture") float ProbVeryDry = 0.3f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Moisture") float ProbDry = 0.4f;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Moisture") float ProbModerate = 0.3f;

	/** [ASSUMPTION] Training start hours: DayProb of starts uniform in DayHours, the rest in the other hours. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Time") FVector2D DayHours = FVector2D(8.f, 18.f);
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Time") float DayProb = 0.75f;
	/** [ASSUMPTION] Minutes from ignition until the fire is reported (counted once; then each unit's turnout). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Time") FVector2D AlarmDelayMin = FVector2D(10.f, 20.f);
	/** Synthetic dip-site distance when the tile has no sea/reservoir, km. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Bases") FVector2D DipSiteDistanceKm = FVector2D(5.f, 15.f);
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Bases") bool bPreferRealDipSites = true;

	/** v2: only drone-seen cells show fire (POMDP). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Observation") bool bPartialObservability = false;
};

/** Reward (§5.6). The terms are contract; these numbers were decided 2026-10-14. All in value units. */
USTRUCT(BlueprintType)
struct WILDFIRESIM_API FRewardConfig
{
	GENERATED_BODY()

	/** [ASSUMPTION] V_norm: the single divisor of the whole loss. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Reward") float ValueNorm = 1000.f;
	/** [ASSUMPTION] c_fly: value units per helicopter flight minute. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Reward") float HeliFlightMinCost = 1.f;
	/** [ASSUMPTION] C_crew: value units per crew caught by fire (= 50 village cells). */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Reward") float CrewCaughtPenalty = 5000.f;
	/** [ASSUMPTION] B_out: value units, once, when no cell burns before the 6 h limit. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Reward") float FireOutBonus = 500.f;
};

/** The whole simulator configuration. */
USTRUCT(BlueprintType)
struct WILDFIRESIM_API FWildfireConfig
{
	GENERATED_BODY()

	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Fire") FFireConfig Fire;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Units") FHeliConfig Heli;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Units") FCrewConfig Crew;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Units") FDroneConfig Drone;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Scenario") FScenarioConfig Scenario;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category = "Reward") FRewardConfig Reward;

	/** Short stable hash of every number, written into episode files so results can be traced to a config. */
	FString Hash() const;
};
