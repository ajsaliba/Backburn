// Scripted units (§5.4). They do not learn: the commander gives each one a sector + mode, and the
// unit's script reads the map and acts, with real constraints (water, fuel, travel, night, safety).
//
// Every unit is ticked once per physics minute with a time budget of 1 minute. Inside the tick the
// script spends that minute on travel, filling, dropping, cutting... in order, so cycle times are
// exact even though the simulation only advances in whole minutes (e.g. a helicopter refill cycle is
// exactly 2 x distance / speed + fill + drop, as §15 requires).

#pragma once

#include "CoreMinimal.h"
#include "Units/GroundRouter.h"
#include "WildfireConfig.h"
#include "WildfireContract.h"

struct FWildfireTerrain;
class FFireGrid;

/** Something a unit did that the viewer and the episode file show (§10.2 event types). */
struct FSimEvent
{
	FName Type;           // drop, spray, firebreak, spot, ignite, caught, wind_shift
	FVector2D PosM = FVector2D::ZeroVector;
	float Liters = 0.f;
	FString UnitId;
	int32 Cell = INDEX_NONE;
};

/** Everything a unit script may read or change during one tick. */
struct FUnitWorld
{
	const FWildfireTerrain* Terrain = nullptr;
	FFireGrid* Fire = nullptr;
	const FWildfireConfig* Config = nullptr;
	const TArray<float>* Threat = nullptr; // 0-1 per cell, higher = fire arrives sooner
	const TArray<float>* ArrivalMin = nullptr; // predicted minutes until the fire reaches each cell...
	float ArrivalComputedAt = 0.f;             // ...counted from this episode minute

	/** Predicted minutes from now until the fire reaches a window cell (huge if never). */
	float ArrivalFromNow(int32 Cell) const;
	FRandomStream* Rng = nullptr;
	float Now = 0.f;            // episode minutes
	float HourOfDay = 12.f;     // local time
	bool bHeliNight = false;    // helicopters grounded
	float WindMps = 0.f;
	float WindFromDeg = 0.f;

	// Bases and water, in metres in the window frame (may lie outside the window).
	FVector2D HeliBase = FVector2D::ZeroVector;
	FVector2D CrewStation = FVector2D::ZeroVector;
	FVector2D Staging = FVector2D::ZeroVector;
	TArray<FVector2D> DipSites;
	TArray<FVector2D> WaterPoints;

	// Outputs, accumulated by the scripts.
	TArray<FSimEvent>* Events = nullptr;
	float WaterUsedL = 0.f;
	float FlightMin = 0.f;
	float CrewMin = 0.f;
	TArray<float>* SeenTime = nullptr; // per cell, last minute a drone saw it (-1 = never)

	FVector2D NearestOf(const TArray<FVector2D>& Points, const FVector2D& From) const;
	/** Unit vector (east, south) the wind blows toward. */
	FVector2D WindDownM() const;
};

/** Common state of every unit slot. */
class WILDFIRESIM_API FWildfireUnit
{
public:
	virtual ~FWildfireUnit() = default;

	FString Id;
	EUnitType Type = EUnitType::Heli;
	int32 Slot = 0;

	FVector2D Pos = FVector2D::ZeroVector;
	float HeadingDeg = 0.f;   // compass bearing of the last movement
	EUnitStatus Status = EUnitStatus::Idle;
	bool bAvailable = true;   // false once a crew is caught or a slot is out of service
	int32 OrderSector = 0;
	int32 OrderMode = 0;
	bool bHasOrder = false;

	float Water = 0.f;        // litres on board
	float WaterCapacity = 0.f;
	float Energy = 1.f;       // fuel (helicopter) or battery (drone) fraction 0-1
	float TurnoutLeft = 0.f;  // minutes before the unit can leave its base
	int32 WorkSector = INDEX_NONE; // sector the unit is currently working in (viewer)
	FVector2D WorkTarget = FVector2D::ZeroVector; // what it is heading to / working on
	bool bAirborne = false;

	/** A new order. Repeating the same order means "keep doing it" (§5.6). */
	void GiveOrder(int32 Sector, int32 Mode, FUnitWorld& World);

	/** Advance one physics step. */
	virtual void Tick(FUnitWorld& World, float Dt) = 0;

	/** Mode legality for the action mask. */
	virtual bool IsModeAllowed(int32 Mode, const FUnitWorld& World) const = 0;

	/** Short human-readable task ("filling at dip site", "cutting line") for the HUD. */
	virtual FString TaskLabel() const = 0;

protected:
	virtual void OnNewOrder(FUnitWorld& World) = 0;

	/** Move straight toward Target at Speed (m/min) for at most Budget minutes; returns true on arrival. */
	bool MoveStraight(const FVector2D& Target, float SpeedMPerMin, float& Budget);

	/** Follow Route; returns true when its last leg is done. */
	bool FollowRoute(float& Budget);

	TArray<FRouteLeg> Route;
};

/** Water-bombing helicopter with a Bambi bucket. */
class WILDFIRESIM_API FHelicopter final : public FWildfireUnit
{
public:
	// Standby = landed in the ordered sector with a full bucket (REFILL, decision D11).
	enum class EPhase : uint8 { AtBase, ToSector, Searching, Dropping, ToDip, Filling, ToStandby, Standby, ToBase, Refueling };

	EPhase Phase = EPhase::AtBase;
	float PhaseLeft = 0.f;     // minutes left in a timed phase (fill, drop, refuel)
	FVector2D ReleasePoint = FVector2D::ZeroVector;
	FVector2D IntendedPoint = FVector2D::ZeroVector;
	int32 DropsMade = 0;

	virtual void Tick(FUnitWorld& World, float Dt) override;
	virtual bool IsModeAllowed(int32 Mode, const FUnitWorld& World) const override;
	virtual FString TaskLabel() const override;

	/** The cell a drop would aim at in a sector (burning cell nearest the most-threatened asset). */
	static bool PickDropTarget(const FUnitWorld& World, int32 Sector, FVector2D& OutIntended);

protected:
	virtual void OnNewOrder(FUnitWorld& World) override;

private:
	float MinutesToBase(const FUnitWorld& World) const;
	void StartAfterBase(FUnitWorld& World);
	void ReleaseWater(FUnitWorld& World);
};

/** Engine crew: a truck with a water tank and 15-20 firefighters. */
class WILDFIRESIM_API FEngineCrew final : public FWildfireUnit
{
public:
	enum class EPhase : uint8 { AtStation, Driving, Cutting, Spraying, ToWater, Filling, Escaping, Standby, Caught };

	EPhase Phase = EPhase::AtStation;
	float PhaseLeft = 0.f;
	TArray<int32> LineCells;   // cells still to cut (LINE)
	int32 SprayTarget = INDEX_NONE;
	bool bCaught = false;
	int32 CellsCut = 0;

	virtual void Tick(FUnitWorld& World, float Dt) override;
	virtual bool IsModeAllowed(int32 Mode, const FUnitWorld& World) const override;
	virtual FString TaskLabel() const override;

	/** Called by the environment after the fire moved: a crew standing on a burning cell is caught. */
	bool CheckCaught(FUnitWorld& World);

protected:
	virtual void OnNewOrder(FUnitWorld& World) override;

private:
	enum class EGoal : uint8 { None, LineStart, AttackPosition, Water, Staging, Escape };
	EGoal Goal = EGoal::None;
	bool bResumeAfterRefill = false;
	bool bNeedsPlan = false;
	float CutLeft = -1.f; // minutes left on the current line cell, -1 = not started

	/** Chebyshev distance (cells) from Pos to the nearest burning cell, searching up to MaxCells. */
	int32 DistanceToFire(const FUnitWorld& World, const FVector2D& PosM, int32 MaxCells) const;
	bool FireWithin(const FUnitWorld& World, int32 Cells) const;
	/** Fire within the safety radius, or predicted at the crew's cell within SafetyArrivalMin. */
	bool InDanger(const FUnitWorld& World) const;
	/** No burning cell on or next to the next ~minute of the route. */
	bool RouteAheadSafe(const FUnitWorld& World) const;
	void Plan(FUnitWorld& World);
	bool PlanLine(FUnitWorld& World);
	bool PlanAttack(FUnitWorld& World);
	void PlanRefill(FUnitWorld& World);
	void PlanEscape(FUnitWorld& World);
	void DriveTo(FUnitWorld& World, const FVector2D& Target, EGoal NewGoal);
	void OnArrived(FUnitWorld& World);
};

/** Scout drone with a thermal camera (v2; disabled in v1 by FDroneConfig::bEnabled). */
class WILDFIRESIM_API FScoutDrone final : public FWildfireUnit
{
public:
	enum class EPhase : uint8 { AtHome, Transit, Scanning, Hovering, Returning, Swapping };

	EPhase Phase = EPhase::AtHome;
	float PhaseLeft = 0.f;
	int32 ScanIndex = 0;

	virtual void Tick(FUnitWorld& World, float Dt) override;
	virtual bool IsModeAllowed(int32 Mode, const FUnitWorld& World) const override;
	virtual FString TaskLabel() const override;

protected:
	virtual void OnNewOrder(FUnitWorld& World) override;

private:
	void Reveal(FUnitWorld& World) const;
	FVector2D ScanWaypoint(int32 Index) const;
};
