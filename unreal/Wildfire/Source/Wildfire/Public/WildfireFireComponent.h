// Flames, smoke and fire light.
//
// Flames: one pooled instance per burning cell, sized by fuel (grass ~2 m, maquis ~4 m, crown fire
// ~13 m), small embers when the cell only smoulders. Custom data: [0] intensity, [1] random phase.
// Smoke: pooled puffs rising from flaming cells and drifting with the simulated wind.
// Light: a few pooled point lights placed on the biggest fire clusters every minute.

#pragma once

#include "CoreMinimal.h"
#include "Components/SceneComponent.h"
#include "WildfireViewFrame.h"
#include "WildfireFireComponent.generated.h"

class FWildfireSimulation;
class UInstancedStaticMeshComponent;
class UPointLightComponent;
class UStaticMesh;

UCLASS()
class WILDFIRE_API UWildfireFireComponent : public USceneComponent
{
	GENERATED_BODY()

public:
	UWildfireFireComponent();

	void Setup(UStaticMesh* FlameMesh, UStaticMesh* SmokeMesh);

	/** New episode: clear every flame, puff and light. */
	void ResetFire(const FWildfireViewFrame& InFrame);

	/** Sync flames and lights with the simulation (every simulated minute). */
	void UpdateFire(const FWildfireSimulation& Sim);

	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

	int32 NumFlames() const { return CellToSlot.Num(); }

private:
	struct FPuff
	{
		FVector Pos = FVector::ZeroVector;
		FVector Vel = FVector::ZeroVector;
		float Age = 0.f;
		float Life = 1.f;
		float Size = 1.f;
		float Spin = 0.f;
		bool bActive = false;
	};

	UPROPERTY(Transient) TObjectPtr<UInstancedStaticMeshComponent> Flames;
	UPROPERTY(Transient) TObjectPtr<UInstancedStaticMeshComponent> Smoke;
	UPROPERTY(Transient) TArray<TObjectPtr<UPointLightComponent>> Lights;

	FWildfireViewFrame Frame;
	TMap<int32, int32> CellToSlot;
	TArray<int32> FreeSlots;
	TArray<FPuff> Puffs;
	TArray<int32> FlamingCells;
	TArray<float> LightBase;
	FVector WindDrift = FVector::ZeroVector;
	float EmitCarry = 0.f;
	float Clock = 0.f;
};
