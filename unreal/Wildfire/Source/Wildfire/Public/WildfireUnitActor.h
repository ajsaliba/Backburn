// One unit slot drawn in the world: helicopter (with rotor, cable and Bambi bucket), engine truck,
// or drone. Position comes from the simulation, interpolated between minutes; altitude, heading,
// rotor spin and the water effects are view-only.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "WildfireContract.h"
#include "WildfireUnitActor.generated.h"

class UMaterialInstanceDynamic;
class UMaterialInterface;
class UStaticMesh;
class UStaticMeshComponent;
class UTextRenderComponent;
struct FWildfireViewFrame;

USTRUCT()
struct FWildfireUnitMeshes
{
	GENERATED_BODY()

	UPROPERTY() TObjectPtr<UStaticMesh> Helicopter;
	UPROPERTY() TObjectPtr<UStaticMesh> MainRotor;
	UPROPERTY() TObjectPtr<UStaticMesh> Bucket;
	UPROPERTY() TObjectPtr<UStaticMesh> Cable;
	UPROPERTY() TObjectPtr<UStaticMesh> Truck;
	UPROPERTY() TObjectPtr<UStaticMesh> Drone;
	UPROPERTY() TObjectPtr<UStaticMesh> DroneRotor;
	UPROPERTY() TObjectPtr<UStaticMesh> Curtain;
	UPROPERTY() TObjectPtr<UMaterialInterface> WaterMaterial;
};

UCLASS()
class WILDFIRE_API AWildfireUnitActor : public AActor
{
	GENERATED_BODY()

public:
	AWildfireUnitActor();

	void Init(int32 InSlot, EUnitType InType, const FString& InId, const FWildfireUnitMeshes& Meshes, const FWildfireViewFrame* InFrame);
	virtual void Tick(float DeltaSeconds) override;

	/** A helicopter drop landed at Landing (world): show the falling water. */
	void PlayDrop(const FVector& Landing);
	/** A crew sprays at Target (world). */
	void PlaySpray(const FVector& Target);

	int32 GetSlot() const { return Slot; }
	EUnitType GetUnitType() const { return Type; }

private:
	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Root;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Body;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Rotor;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Cable;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Bucket;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Curtain;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Spray;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UTextRenderComponent> Label;
	UPROPERTY(Transient) TObjectPtr<UMaterialInstanceDynamic> WaterMid;

	const FWildfireViewFrame* Frame = nullptr;
	int32 Slot = 0;
	EUnitType Type = EUnitType::Heli;
	FString Id;
	FVector2D LastPos = FVector2D::ZeroVector;
	float Altitude = 0.f;   // metres above ground
	float Yaw = 0.f;
	float Bank = 0.f;
	float RotorAngle = 0.f;
	float DropTime = -1.f;  // seconds since the last drop started
	FVector DropTarget = FVector::ZeroVector;
	float SprayTime = -1.f;
	FVector SprayTarget = FVector::ZeroVector;
};
