// AWildfireSimActor — the wildfire simulator inside Unreal Engine.
//
// Owns one contract-v1 environment (Private/Core, the same C++ the parity tests check against Python) and
// draws it. Simulation and view are kept apart (the split VisibleSim makes between BuildingBlock and GlBlock):
//   Private/Core          the simulated world (cells, units, wind) - never changed by the view
//   Private/View          how each kind of thing looks, built from Content/Visuals/objects.json:
//     UWildfireCellObjects  trees, shrubs, houses on the cells (instanced; swapped for snags / ruins when BURNED)
//     UWildfireUnitVisual   one per unit; subclasses for the helicopter, the engine and the drone
//     UWildfireFireVisual   flames, smoke and fire light from the BURNING cells, pushed by the wind
//   this actor            terrain (30 m DEM, coloured by land cover / fire state), sun from the simulated hour,
//                         the minute queue, and the one sync step that hands each minute to the visuals.
// The HUD (AWildfireHUD in the game module) shows time, wind, damage and orders. No binary assets: every object
// is an assembly of engine shapes at true size, described in the catalog.
//
// Two modes:
//   Demo   — loads episode setups from Content/Scenarios/*.json (written by scripts/export_ue_scenarios.py)
//            and lets a built-in baseline (nearest flames / do nothing) command the units. Nothing else needed.
//   Bridge — listens on 127.0.0.1:BridgePort; Python (src/ue_bridge, UnrealWildfireEnv(transport="tcp")) sends
//            reset/step requests, e.g. while training or evaluating PPO, and Unreal shows every minute.
// Simulation runs in whole physics minutes; the view interpolates units between minutes at MinutesPerSecond.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"

#include "WildfireSimActor.generated.h"

class UProceduralMeshComponent;
class UDirectionalLightComponent;
class USkyLightComponent;
class UMaterialInterface;
class UWildfireShapeLibrary;
class UWildfireCellObjects;
class UWildfireFireVisual;
class UWildfireUnitVisual;
struct FWildfireRuntime;

UENUM(BlueprintType)
enum class EWildfireRunMode : uint8
{
	Demo,
	Bridge,
};

UENUM(BlueprintType)
enum class EWildfireDemoPolicy : uint8
{
	NearestFlames,
	DoNothing,
};

// What the HUD shows (plain data, refreshed every frame by the actor).
struct FWildfireHudUnit
{
	FString Id;
	FString Status;
	FString Order;
	FVector World = FVector::ZeroVector;
	bool bVisible = false;
	float WaterFraction = 0.f;
};

struct FWildfireHudEvent
{
	FString Type;
	FVector World = FVector::ZeroVector;
	float AgeMinutes = 0.f;
};

struct FWildfireHudData
{
	bool bReady = false;
	FString ModeText;
	FString ScenarioText;
	FString StatusText;
	int32 TMin = 0;
	float Hour = 0.f;
	float WindSpeed = 0.f;
	float WindFromDeg = 0.f;
	float BurnedHa = 0.f;
	float ValueLost = 0.f;
	float EpisodeReturn = 0.f;
	float MinutesPerSecond = 0.f;
	bool bPaused = false;
	bool bDone = false;
	TArray<FWildfireHudUnit> Units;
	TArray<FWildfireHudEvent> Events;
};

UCLASS()
class WILDFIRECORE_API AWildfireSimActor : public AActor
{
	GENERATED_BODY()

public:
	AWildfireSimActor();
	virtual ~AWildfireSimActor() override;
	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire")
	EWildfireRunMode Mode = EWildfireRunMode::Demo;

	// Bridge mode: TCP port on 127.0.0.1 that Python connects to.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire")
	int32 BridgePort = 7777;

	// Bridge mode: at most this many Python requests are answered per rendered frame.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire")
	int32 MaxBridgeRequestsPerFrame = 8;

	// Demo mode: folder under Content/ holding episode setup JSON files.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire")
	FString ScenarioFolder = TEXT("Scenarios");

	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire")
	EWildfireDemoPolicy DemoPolicy = EWildfireDemoPolicy::NearestFlames;

	// Playback speed: simulated minutes shown per real second.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire", meta = (ClampMin = "0.1"))
	float MinutesPerSecond = 10.f;

	// Visual only: terrain height × this (the simulation always uses the true DEM).
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire", meta = (ClampMin = "0.1"))
	float VerticalExaggeration = 1.5f;

	// Visual only: file under Content/ describing every object's look (trees, houses, units, fire colours...).
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire|Look")
	FString VisualCatalogFile = TEXT("Visuals/objects.json");

	// Visual only: draw units at true size (a 17 m helicopter) instead of the catalog's enlarged display length.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire|Look")
	bool bTrueSizeUnits = false;

	// Visual only: the sun follows the simulated local hour (dark at night); off = fixed afternoon sun. Key L.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire|Look")
	bool bDayNightCycle = true;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire|Look")
	float SunriseHour = 6.f;
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire|Look")
	float SunsetHour = 19.5f;

	UPROPERTY(VisibleAnywhere, Category = "Wildfire")
	TObjectPtr<UProceduralMeshComponent> Terrain;

	// Controls (keyboard, see AWildfireCameraPawn).
	void TogglePause();
	void ScaleSpeed(float Factor);
	void NextScenario();
	void RestartScenario();
	void TogglePolicy();
	void ToggleDayNight() { bDayNightCycle = !bDayNightCycle; ShownFrameT = -1; }

	const FWildfireHudData& GetHudData() const { return Hud; }
	FVector GetMapCenterWorld() const;
	float GetMapSizeWorld() const;
	// World position (cm) of a point given in simulator metres (x east, y south), on the terrain + height.
	FVector SimToWorld(double XMeters, double YMeters, double HeightAboveGroundM) const;

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

private:
	bool LoadScenario(int32 Index);
	void DemoAdvance();
	void LoadVisuals();
	void BuildWorld();
	void BuildUnits();
	void UpdateTerrainColors();
	void UpdateFire();
	void UpdateSun(float Hour);
	void UpdateUnits(float Alpha, float DeltaSeconds);
	void RefreshHud(float Alpha);
	float TerrainZ(double XMeters, double YMeters) const;

	FWildfireRuntime* Runtime = nullptr;  // simulation + bridge + frame queue (defined in the .cpp)
	FWildfireHudData Hud;
	TArray<FString> ScenarioFiles;
	int32 ScenarioIndex = 0;
	float PlayClock = 0.f;
	float FlickerClock = 0.f;
	bool bPaused = false;
	int32 ShownFrameT = -1;
	float EpisodeReturn = 0.f;
	float DoneHoldSeconds = 0.f;

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInterface> TerrainMaterial;

	// The view (Private/View): shared shapes and materials, objects on the cells, fire, one visual per unit.
	UPROPERTY(Transient)
	TObjectPtr<UWildfireShapeLibrary> Shapes;
	UPROPERTY(Transient)
	TObjectPtr<UWildfireCellObjects> CellObjects;
	UPROPERTY(Transient)
	TObjectPtr<UWildfireFireVisual> Fire;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UWildfireUnitVisual>> UnitVisuals;
	FString VisualError;  // non-empty if the catalog could not be loaded (shown on the HUD)

	// The sun and sky light spawned by the game mode (found at BeginPlay), with their daytime intensities.
	UPROPERTY(Transient)
	TObjectPtr<UDirectionalLightComponent> SunLight;
	UPROPERTY(Transient)
	TObjectPtr<USkyLightComponent> SkyLight;
	float SunDayIntensity = 8.f;
	float SkyDayIntensity = 1.5f;
};
