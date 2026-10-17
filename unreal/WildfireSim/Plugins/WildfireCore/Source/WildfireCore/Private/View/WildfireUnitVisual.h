// UWildfireUnitVisual — how one simulated unit (helicopter, engine crew, drone) appears in Unreal.
//
// VisibleSim pairs every simulated BuildingBlock with a GlBlock that only knows how to draw it, and each robot type
// has its own GlBlock subclass (Catoms3DGlBlock, BlinkyBlocksGlBlock...). Same idea here:
//   - the unit itself (position, status, water) lives in Private/Core (wf::Unit) and is never touched by the view;
//   - this component is its look: it builds the model from the catalog (Content/Visuals/objects.json) and, every
//     frame, takes two snapshots of the unit (this minute, next minute) and places the model between them;
//   - each unit type has a subclass for the behaviour that is specific to it (a helicopter dips its nose and spins
//     its rotors, an engine sits on the slope, a drone spins four propellers).
// Adding a unit type = one catalog entry + (if it behaves differently) one subclass + one line in Create().
#pragma once

#include "Components/SceneComponent.h"
#include "CoreMinimal.h"
#include "WfEnv.h"

#include "WildfireUnitVisual.generated.h"

class AWildfireSimActor;
class UStaticMeshComponent;
class UWildfireShapeLibrary;
struct FWildfireUnitSpec;
struct FWildfireVisualCatalog;

UCLASS(Abstract)
class UWildfireUnitVisual : public USceneComponent
{
	GENERATED_BODY()

public:
	// Factory: the subclass for this unit type, built from the catalog. Null if the catalog has no such unit.
	static UWildfireUnitVisual* Create(AWildfireSimActor* Owner, USceneComponent* Parent, wf::UnitType Type,
	                                   const FWildfireVisualCatalog& Catalog, UWildfireShapeLibrary* Shapes, bool bTrueSize);

	// Places the model between snapshot A (this minute) and B (next minute) at Alpha in [0, 1].
	void Apply(const wf::UnitSnapshot& A, const wf::UnitSnapshot& B, float Alpha, float DeltaSeconds, bool bShow, bool bAnimate);
	void DestroyVisual();

protected:
	// Orientation at a point given the heading; default: heading plus the cruise pitch while moving.
	virtual FRotator Attitude(double XMeters, double YMeters, float InYawDeg, bool bMoving) const;
	// Whether the rotors/propellers turn.
	virtual bool IsPowered(const wf::UnitSnapshot& S, bool bMoving) const { return false; }

	const AWildfireSimActor* Sim() const;
	float DrawnLengthM() const { return LengthM * Scale; }

	float LengthM = 1.f;
	float HeightAboveGroundM = 0.f;
	float CruisePitchDeg = 0.f;
	float Scale = 1.f;  // drawn size / true size
	float YawDeg = 0.f;

private:
	void Build(const FWildfireUnitSpec& Spec, const FWildfireVisualCatalog& Catalog, UWildfireShapeLibrary* Shapes, bool bTrueSize);

	UPROPERTY(Transient)
	TArray<TObjectPtr<USceneComponent>> Spinners;  // one hub per spinning group (rotor, propeller)
	TArray<FRotator> SpinRate;  // degrees per second, about the group's axis
	UPROPERTY(Transient)
	TArray<TObjectPtr<USceneComponent>> Pieces;  // every part and hub, destroyed with the unit
};

// Agusta-Bell 212: nose down while flying, rotors turn while airborne.
UCLASS()
class UWildfireHelicopterVisual : public UWildfireUnitVisual
{
	GENERATED_BODY()

protected:
	virtual bool IsPowered(const wf::UnitSnapshot& S, bool bMoving) const override;
};

// 4x4 engine: wheels on the ground, body tilted with the slope under it.
UCLASS()
class UWildfireEngineVisual : public UWildfireUnitVisual
{
	GENERATED_BODY()

protected:
	virtual FRotator Attitude(double XMeters, double YMeters, float InYawDeg, bool bMoving) const override;
};

// Quadcopter: propellers always turn while it is in the air.
UCLASS()
class UWildfireDroneVisual : public UWildfireUnitVisual
{
	GENERATED_BODY()

protected:
	virtual bool IsPowered(const wf::UnitSnapshot& S, bool bMoving) const override;
};
