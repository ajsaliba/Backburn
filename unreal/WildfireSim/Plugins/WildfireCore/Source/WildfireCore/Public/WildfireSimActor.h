// AWildfireSimActor — the wildfire simulator inside Unreal Engine.
//
// Owns one contract-v1 environment (Private/Core, the same C++ the parity tests check against Python) and
// draws it: terrain from the 30 m DEM (one quad per cell, coloured by land cover / fire state, hillshaded),
// the units as simple shapes, and a HUD (AWildfireHUD in the game module) with time, wind, damage and orders.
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
class UStaticMeshComponent;
class UMaterialInterface;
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

	// Visual only: unit shapes are drawn this many metres across so they stay visible over a 3.84 km map.
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire", meta = (ClampMin = "1.0"))
	float UnitSizeM = 40.f;

	UPROPERTY(VisibleAnywhere, Category = "Wildfire")
	TObjectPtr<UProceduralMeshComponent> Terrain;

	UPROPERTY(Transient)
	TArray<TObjectPtr<UStaticMeshComponent>> UnitMeshes;

	// Controls (keyboard, see AWildfireCameraPawn).
	void TogglePause();
	void ScaleSpeed(float Factor);
	void NextScenario();
	void RestartScenario();
	void TogglePolicy();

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
	void BuildWorld();
	void BuildUnits();
	void UpdateTerrainColors(bool bForce);
	void UpdateUnits(float Alpha);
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

	UPROPERTY(Transient)
	TObjectPtr<UMaterialInterface> ShapeMaterial;
};
