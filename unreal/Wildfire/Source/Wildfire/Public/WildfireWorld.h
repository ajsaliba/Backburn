// The view of the simulation: owns the terrain, vegetation, fire effects, sky, map markers and
// unit actors, and keeps them in step with UWildfireSimSubsystem's events. Spawned by the game mode.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "WildfireUnitActor.h"
#include "WildfireVegetationComponent.h"
#include "WildfireViewFrame.h"
#include "WildfireWorld.generated.h"

class AGeoReferencingSystem;
class UMaterialInterface;
class UStaticMeshComponent;
class UTextRenderComponent;
class UWildfireFireComponent;
class UWildfireSkyComponent;
class UWildfireSimSubsystem;
class UWildfireTerrainComponent;
struct FWildfireStepResult;

/** What is under the mouse, for the HUD. */
struct FWildfireHoverInfo
{
	bool bValid = false;
	int32 Row = 0;
	int32 Col = 0;
	FString Text;
};

UCLASS()
class WILDFIRE_API AWildfireWorld : public AActor
{
	GENERATED_BODY()

public:
	AWildfireWorld();

	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void Tick(float DeltaSeconds) override;

	const FWildfireViewFrame& Frame() const { return ViewFrame; }
	UWildfireTerrainComponent* GetTerrain() const { return Terrain; }
	UWildfireSkyComponent* GetSky() const { return Sky; }

	/** Centre of the burning area (or the window centre), on the ground. */
	FVector FireCenter() const;
	/** World location of a unit slot. */
	FVector UnitLocation(int32 Slot) const;

	/** Describe the cell under a world point (state, fuel, ROS, threat, value, lat/lon). */
	FWildfireHoverInfo Describe(const FVector& WorldPoint) const;

	void ToggleThreat();
	void ToggleSectors();

	/** Called when a new episode has been built (camera re-frames the fire). */
	DECLARE_MULTICAST_DELEGATE(FOnViewRebuilt);
	FOnViewRebuilt OnViewRebuilt;

private:
	void LoadAssets();
	void OnEpisodeStarted();
	void OnMinute(const TArray<int32>& Changed);
	void OnDecision(const FWildfireStepResult& Result);
	void RebuildMarkers();
	void RebuildUnits();
	void SetupGeoReferencing();
	void AddMarker(const FVector2D& PosM, const FString& Text, const FLinearColor& Color);

	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UWildfireTerrainComponent> Terrain;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UWildfireVegetationComponent> Vegetation;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UWildfireFireComponent> Fire;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UWildfireSkyComponent> Sky;

	UPROPERTY(Transient) TObjectPtr<UMaterialInterface> TerrainMaterial;
	UPROPERTY(Transient) TObjectPtr<UMaterialInterface> MarkerMaterial;
	UPROPERTY(Transient) FWildfireVegetationMeshes VegetationMeshes;
	UPROPERTY(Transient) FWildfireUnitMeshes UnitMeshes;
	UPROPERTY(Transient) TObjectPtr<UStaticMesh> BeaconMesh;
	UPROPERTY(Transient) TArray<TObjectPtr<AWildfireUnitActor>> UnitActors;
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> Markers;
	UPROPERTY(Transient) TArray<TObjectPtr<UTextRenderComponent>> MarkerLabels;
	UPROPERTY(Transient) TObjectPtr<AGeoReferencingSystem> Geo;

	TWeakObjectPtr<UWildfireSimSubsystem> SimSubsystem;
	FWildfireViewFrame ViewFrame;
	bool bGeoValid = false;
	FDelegateHandle StartedHandle;
	FDelegateHandle MinuteHandle;
	FDelegateHandle DecisionHandle;
};
