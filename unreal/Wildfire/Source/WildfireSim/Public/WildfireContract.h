// Contract v1 (FROZEN 2026-10-13): the shapes, orders and names every part of the project agrees on.
// Source of truth: PROJECT.md §5 and §10 of the course repo, mirrored from src/contract.py.
// Changing anything here is a contract change: log it in PROJECT.md §16 and bump ContractVersion
// on every side (Python, web viewer, this simulator).
//
// Only shapes and names live here. Tunable numbers (speeds, tank sizes, ROS parameters...)
// live in FWildfireConfig (WildfireConfig.h), editable in Project Settings > Wildfire.

#pragma once

#include "CoreMinimal.h"
#include "WildfireContract.generated.h"

namespace Wildfire
{
	inline constexpr int32 ContractVersion = 1;

	// ---- space & time (§5.1)
	inline constexpr float CellSizeM = 30.f;              // one cell = 30 m x 30 m
	inline constexpr int32 MapCells = 128;                // observation window, centred on the fire
	inline constexpr int32 NumCells = MapCells * MapCells;
	inline constexpr int32 SectorCells = 16;              // one command sector = 480 m x 480 m
	inline constexpr int32 SectorsPerSide = MapCells / SectorCells; // 8
	inline constexpr int32 NumSectors = SectorsPerSide * SectorsPerSide; // 64
	inline constexpr int32 PhysicsStepMin = 1;            // fire and units advance once per sim-minute
	inline constexpr int32 DecisionEveryMin = 5;          // the commander acts every 5 sim-minutes
	inline constexpr int32 EpisodeMaxDecisions = 72;      // 72 x 5 min = 6 h ("initial attack")
	inline constexpr int32 EpisodeMaxMin = EpisodeMaxDecisions * DecisionEveryMin;
	inline constexpr float CellAreaHa = CellSizeM * CellSizeM / 10000.f; // 0.09 ha
	inline constexpr float WindowSizeM = MapCells * CellSizeM;           // 3,840 m

	// ---- observation (§5.5)
	inline constexpr int32 NumChannels = 14;
	inline constexpr int32 VecGlobalFields = 13;
	inline constexpr int32 VecUnitFields = 12;
	inline constexpr int32 NumMoistureScenarios = 3;      // very_dry, dry, moderate (one-hot order)

	// ---- reward (§5.6)
	inline constexpr double Gamma = 0.99;

	/** Length of the status vector for a fleet with NumSlots unit slots. */
	inline constexpr int32 VecSize(int32 NumSlots) { return VecGlobalFields + NumSlots * VecUnitFields; }

	/** Flat cell index used everywhere (and in the episode file): row * 128 + col. */
	inline constexpr int32 CellIndex(int32 Row, int32 Col) { return Row * MapCells + Col; }

	/** Sector id (0-63, row-major) containing a cell. */
	inline constexpr int32 SectorOfCell(int32 Row, int32 Col)
	{
		return (Row / SectorCells) * SectorsPerSide + (Col / SectorCells);
	}
}

/** Dynamic state of one cell (§5.2). The numeric values are part of the contract. */
UENUM(BlueprintType)
enum class ECellState : uint8
{
	Unburned = 0,  // can ignite
	Burning = 1,   // spreads to neighbours; burns for a fuel-dependent time
	Burned = 2,    // no fuel left
	Wet = 3,       // water dropped; cannot ignite for k minutes, then Unburned
	Firebreak = 4, // fuel removed by a crew; cannot ignite (spotting can jump it)
	NonFuel = 5,   // never burns (water, rock, road, bare)
};

/** Observation grid channel order, float32[14, 128, 128] (§5.5). */
UENUM(BlueprintType)
enum class EObsChannel : uint8
{
	Burning = 0,
	Burned = 1,
	Wet = 2,             // remaining wet time, 0-1
	Firebreak = 3,
	NonFuel = 4,
	SpreadPotential = 5, // ROS now, normalised
	Elevation = 6,       // normalised over the window
	Slope = 7,
	Value = 8,           // log-scaled value map
	Threat = 9,          // estimated time until the fire arrives, 0-1, higher = sooner
	HeliPos = 10,
	CrewPos = 11,
	DronePos = 12,
	Seen = 13,           // all 1s when the fire is fully visible (v1)
};

UENUM(BlueprintType)
enum class EUnitType : uint8
{
	Heli = 0,
	Crew = 1,
	Drone = 2,
};

UENUM(BlueprintType)
enum class EHeliMode : uint8
{
	Drop = 0,
	Refill = 1,
	Hold = 2,
};

UENUM(BlueprintType)
enum class ECrewMode : uint8
{
	Line = 0,
	Attack = 1,
	Refill = 2,
	Retreat = 3,
};

UENUM(BlueprintType)
enum class EDroneMode : uint8
{
	Scan = 0,
	Hold = 1,
	Return = 2,
};

/** Unit status, in the one-hot order of the status vector; lowercase names go in the episode file. */
UENUM(BlueprintType)
enum class EUnitStatus : uint8
{
	Idle = 0,
	Traveling = 1,
	Working = 2,
	Refilling = 3,
	Grounded = 4,
};

namespace Wildfire
{
	/** Number of modes of a unit type (3 / 4 / 3). */
	inline int32 NumModes(EUnitType Type) { return Type == EUnitType::Crew ? 4 : 3; }

	/** The v1 fleet: 2 helicopters, 2 crews, 2 drones, in this fixed slot order. */
	WILDFIRESIM_API const TArray<EUnitType>& V1Fleet();

	/** MultiDiscrete sizes: for every slot, (sector 0-63, mode). v1 = [64,3, 64,3, 64,4, 64,4, 64,3, 64,3]. */
	WILDFIRESIM_API TArray<int32> ActionNvec(const TArray<EUnitType>& Fleet);

	/** Half-open cell bounds of a sector: rows [R0, R1), cols [C0, C1). */
	WILDFIRESIM_API void SectorBounds(int32 Sector, int32& R0, int32& R1, int32& C0, int32& C1);

	/** Centre of a sector in metres from the window's top-left corner (x east, y south). */
	WILDFIRESIM_API FVector2D SectorCenterM(int32 Sector);

	/** Centre of a cell in metres from the window's top-left corner. */
	inline FVector2D CellCenterM(int32 Row, int32 Col) { return FVector2D((Col + 0.5f) * CellSizeM, (Row + 0.5f) * CellSizeM); }

	// Names written into the episode file (§10.2).
	WILDFIRESIM_API const TCHAR* CellStateName(ECellState State);  // "UNBURNED", "BURNING", ...
	WILDFIRESIM_API const TCHAR* UnitTypeName(EUnitType Type);     // "heli", "crew", "drone"
	WILDFIRESIM_API const TCHAR* UnitStatusName(EUnitStatus Status); // "idle", "traveling", ...
	WILDFIRESIM_API const TCHAR* ModeName(EUnitType Type, int32 Mode); // "DROP", "LINE", "SCAN", ...
}
