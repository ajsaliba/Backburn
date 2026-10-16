// Contract v1 mirrored in C++ (source of truth: src/contract.py, PROJECT.md §5 + §10).
//
// This file is the third mirror of the frozen contract (Python, TypeScript, C++). It holds only
// shapes, enums and orderings — never tunable numbers (those come from configs/*.yaml, sent by
// Python as JSON). scripts/check_contract_sync.py-style test: tests/test_ue_core.py checks the
// values below against src/contract.py, so a contract change cannot silently skip Unreal.
//
// Pure C++17, no Unreal types: compiled both by Unreal Build Tool (plugin WildfireCore) and by the
// standalone CMake build (unreal/core_build) used for tests and headless training.
#pragma once

#include <array>
#include <cstdint>

namespace wf
{
constexpr int kContractVersion = 1;

// ---------------------------------------------------------------- space & time (§5.1)
constexpr double kCellSizeM = 30.0;
constexpr int kMapCells = 128;
constexpr int kSectorCells = 16;
constexpr int kSectorsPerSide = kMapCells / kSectorCells;  // 8
constexpr int kNumSectors = kSectorsPerSide * kSectorsPerSide;  // 64
constexpr int kDecisionEveryMin = 5;
constexpr int kEpisodeMaxDecisions = 72;
constexpr int kEpisodeMaxMin = kEpisodeMaxDecisions * kDecisionEveryMin;  // 360
constexpr double kCellAreaHa = kCellSizeM * kCellSizeM / 10000.0;  // 0.09
constexpr double kMapSizeM = kMapCells * kCellSizeM;  // 3840

// ---------------------------------------------------------------- cell states (§5.2)
enum CellState : uint8_t
{
	UNBURNED = 0,
	BURNING = 1,
	BURNED = 2,
	WET = 3,
	FIREBREAK = 4,
	NONFUEL = 5,
};
constexpr std::array<const char*, 6> kCellStateNames = {"UNBURNED", "BURNING", "BURNED", "WET", "FIREBREAK", "NONFUEL"};

// ---------------------------------------------------------------- observation (§5.5)
enum Channel : int
{
	CH_BURNING = 0,
	CH_BURNED = 1,
	CH_WET = 2,
	CH_FIREBREAK = 3,
	CH_NONFUEL = 4,
	CH_SPREAD_POTENTIAL = 5,
	CH_ELEVATION = 6,
	CH_SLOPE = 7,
	CH_VALUE = 8,
	CH_THREAT = 9,
	CH_HELI_POS = 10,
	CH_CREW_POS = 11,
	CH_DRONE_POS = 12,
	CH_SEEN = 13,
};
constexpr int kNumChannels = 14;
constexpr int kVecGlobalFields = 13;  // time sin/cos, night, min to dark, wind (3), forecast (3), moisture one-hot (3)
constexpr int kVecUnitFields = 12;  // available, x, y, status one-hot (5), water, fuel/battery, sector, mode
constexpr std::array<const char*, 3> kMoistureScenarios = {"very_dry", "dry", "moderate"};

inline int VecSize(int numSlots) { return kVecGlobalFields + numSlots * kVecUnitFields; }

// ---------------------------------------------------------------- units & actions (§5.4, §5.6)
enum class UnitType : int
{
	Heli = 0,
	Crew = 1,
	Drone = 2,
};
constexpr std::array<const char*, 3> kUnitTypeNames = {"heli", "crew", "drone"};

enum HeliMode : int { HELI_DROP = 0, HELI_REFILL = 1, HELI_HOLD = 2 };
enum CrewMode : int { CREW_LINE = 0, CREW_ATTACK = 1, CREW_REFILL = 2, CREW_RETREAT = 3 };
enum DroneMode : int { DRONE_SCAN = 0, DRONE_HOLD = 1, DRONE_RETURN = 2 };

constexpr std::array<const char*, 3> kHeliModeNames = {"DROP", "REFILL", "HOLD"};
constexpr std::array<const char*, 4> kCrewModeNames = {"LINE", "ATTACK", "REFILL", "RETREAT"};
constexpr std::array<const char*, 3> kDroneModeNames = {"SCAN", "HOLD", "RETURN"};

inline int NumModes(UnitType type) { return type == UnitType::Crew ? 4 : 3; }

inline const char* ModeName(UnitType type, int mode)
{
	if (type == UnitType::Heli) return kHeliModeNames[static_cast<size_t>(mode)];
	if (type == UnitType::Crew) return kCrewModeNames[static_cast<size_t>(mode)];
	return kDroneModeNames[static_cast<size_t>(mode)];
}

enum class UnitStatus : int
{
	Idle = 0,
	Traveling = 1,
	Working = 2,
	Refilling = 3,
	Grounded = 4,
};
constexpr int kNumStatuses = 5;
constexpr std::array<const char*, 5> kUnitStatusNames = {"idle", "traveling", "working", "refilling", "grounded"};

// ---------------------------------------------------------------- sectors (§5.6)
inline int SectorOfCell(int row, int col) { return (row / kSectorCells) * kSectorsPerSide + (col / kSectorCells); }

struct SectorBounds
{
	int r0, r1, c0, c1;  // half-open
};

inline SectorBounds SectorBoundsOf(int sector)
{
	const int sr = sector / kSectorsPerSide;
	const int sc = sector % kSectorsPerSide;
	return {sr * kSectorCells, (sr + 1) * kSectorCells, sc * kSectorCells, (sc + 1) * kSectorCells};
}

inline void SectorCenterM(int sector, double& x, double& y)
{
	const SectorBounds b = SectorBoundsOf(sector);
	x = (b.c0 + b.c1) / 2.0 * kCellSizeM;
	y = (b.r0 + b.r1) / 2.0 * kCellSizeM;
}

// The 8 neighbour directions (d_row, d_col) and compass bearings — src/fire/terrain.py NEIGHBORS.
constexpr std::array<int, 8> kNbrDR = {-1, -1, 0, 1, 1, 1, 0, -1};
constexpr std::array<int, 8> kNbrDC = {0, 1, 1, 1, 0, -1, -1, -1};
constexpr std::array<double, 8> kNbrBearing = {0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0};
}  // namespace wf
