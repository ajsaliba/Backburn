// The burning map: every cell's state and how the fire moves from cell to cell (§5.3).
//
// Spread rule (deterministic arrival-time accumulator, team decision Fix A 2026-10-14):
//   every UNBURNED cell j collects progress  p_j += max_k ROS_kj * dt / d_kj  over its burning
//   neighbours k, and ignites when p_j reaches 1. ROS_kj is the Rothermel elliptical spread rate of
//   cell j in the direction k -> j. A seeded lognormal factor per cell (drawn once per episode) adds
//   natural irregularity, so the fire is not a perfect octagon.
//
// Sub-steps: each minute is cut into n sub-steps so that no front crosses more than one cell per
// sub-step (Courant <= 1). The exact ignition time inside a sub-step is kept, and a freshly ignited
// cell gets credit for the part of the sub-step it already burned (no lost time, no drift).
//
// Burn-out: a cell burns out (BURNED) once its flaming time is over AND it has no neighbour its
// front is still advancing into; edge cells of a slow front keep it alive at most MaxEdgeBurnMin more.

#pragma once

#include "CoreMinimal.h"
#include "Fire/Rothermel.h"
#include "Map/WildfireTerrain.h"
#include "WildfireContract.h"

/** An ember that started a new fire away from the front. */
struct FSpotFire
{
	int32 FromCell = INDEX_NONE;
	int32 ToCell = INDEX_NONE;
};

class WILDFIRESIM_API FFireGrid
{
public:
	/** The 8 neighbour directions: N, NE, E, SE, S, SW, W, NW. */
	static constexpr int32 NumDirs = 8;
	static const int32 DirRow[NumDirs];
	static const int32 DirCol[NumDirs];
	static const float DirBearingDeg[NumDirs];

	/** Bind to a terrain and a configuration (both must outlive the grid) and reset every cell. */
	void Init(const FWildfireTerrain& InTerrain, const FFireConfig& InConfig,
		TSharedPtr<const FFireCoefficientTable> InTable, uint32 Seed);

	/** Weather changed: recompute every cell's directional spread rates (cheap, a few ms). */
	void SetWeather(float Wind10Mps, float WindFromDeg, int32 MoistureClass);

	/** Set a cell on fire at time Time (minutes). Returns false if it cannot burn. */
	bool Ignite(int32 Cell, float Time);

	/** Water reaches a cell: wets it, or puts out a burning cell once enough has landed. Returns true if the state changed. */
	bool ApplyWater(int32 Cell, float EffectiveLitres, float Time);

	/** A crew removes the fuel. Returns true if the cell became FIREBREAK. */
	bool CutFirebreak(int32 Cell);

	/** One physics minute (or Dt minutes) starting at time Time. */
	void Advance(float Time, float Dt);

	// ---- reading the state
	int32 Width() const { return Terrain->Width; }
	int32 Height() const { return Terrain->Height; }
	int32 Num() const { return Terrain->Num(); }
	ECellState GetState(int32 Cell) const { return (ECellState)State[Cell]; }
	const TArray<uint8>& States() const { return State; }
	const TArray<int32>& BurningCells() const { return Burning; }
	int32 NumBurning() const { return Burning.Num(); }
	bool IsCrown(int32 Cell) const { return Crown[Cell] != 0; }
	float IgniteTime(int32 Cell) const { return IgnitionTime[Cell]; }
	/** Ignition progress of an unburned cell, 0-1 (it ignites at 1). */
	float GetProgress(int32 Cell) const { return Progress[Cell]; }
	/** Head spread rate of a cell right now, m/min (0 if it cannot burn). */
	float HeadRos(int32 Cell) const { return HeadRosM[Cell]; }
	/** Spread rate into Cell for a front moving in direction Dir, m/min. */
	float DirectionalRos(int32 Cell, int32 Dir) const { return Ros8[Cell * NumDirs + Dir]; }
	/** Remaining wet time as a 0-1 fraction of the wet duration. */
	float WetFraction(int32 Cell, float Time) const;
	float WindMps() const { return Wind10; }
	float WindFromDeg() const { return WindFrom; }
	int32 MoistureClass() const { return Moisture; }
	bool IsFlaming(int32 Cell, float Time) const;

	// ---- what happened in the last Advance() (and Ignite/ApplyWater/CutFirebreak since)
	/** Cells whose state changed since the last ConsumeChanges(), each listed once. */
	TArray<int32> ConsumeChanges();
	const TArray<int32>& BurnedOutLastStep() const { return BurnedOut; }
	const TArray<FSpotFire>& SpotsLastStep() const { return Spots; }

	/** Total cells that reached BURNED since Init. */
	int32 TotalBurned() const { return NumBurnedTotal; }

private:
	void MarkChanged(int32 Cell);
	void ComputeCell(int32 Cell);
	void RunSubstep(float T0, float H);
	void BurnOut(float TimeEnd);
	void ThrowEmbers(float Time, float Dt);

	const FWildfireTerrain* Terrain = nullptr;
	const FFireConfig* Config = nullptr;
	TSharedPtr<const FFireCoefficientTable> Table;
	FRandomStream Rng;

	float Wind10 = -1.f;
	float WindFrom = 0.f;
	int32 Moisture = -1;
	int32 ReferenceFuel = INDEX_NONE; // crown proxy fuel (FM10)

	TArray<uint8> State;
	TArray<float> Progress;
	TArray<float> IgnitionTime;
	TArray<uint8> Credited;   // a burning cell already got its first (carry-over) credit
	TArray<float> WetUntil;
	TArray<float> WaterL;     // effective litres received while burning
	TArray<float> Noise;      // per-cell ROS factor, drawn once
	TArray<float> HeadRosM;
	TArray<float> Ros8;
	TArray<uint8> Crown;

	TArray<int32> Burning;
	TArray<int32> WetCells;

	// Scratch for one sub-step.
	TArray<float> MaxInc;
	TArray<float> MaxRate;
	TArray<int32> Touched;

	TArray<uint32> ChangeStamp;
	uint32 Stamp = 1;
	TArray<int32> Changed;
	TArray<int32> BurnedOut;
	TArray<FSpotFire> Spots;
	int32 NumBurnedTotal = 0;
};
