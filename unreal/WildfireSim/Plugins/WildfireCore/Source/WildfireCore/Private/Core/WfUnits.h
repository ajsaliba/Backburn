// Unit scripts (port of src/units/base.py, helicopter.py, crew.py, drone.py). Units are scripts, not
// learners: the commander gives each slot a (sector, mode) order; every physics minute the env calls
// Tick() and the script spends a 1-minute budget on travel, filling, dropping, cutting or spraying.
//
// Positions are metres from the window's top-left corner (x east, y south), like the episode file.
#pragma once

#include <memory>
#include <string>
#include <utility>
#include <vector>

#include "WfConfig.h"
#include "WfContract.h"
#include "WfFireGrid.h"
#include "WfMath.h"
#include "WfRouting.h"

namespace wf
{
struct Event
{
	std::string type;  // contract EVENT_TYPES
	double x = 0, y = 0;
	double liters = -1;  // < 0 → not written
	double dir = -1;  // wind_shift only
	std::string unit;
};

// Everything a unit script may read during one tick (and the fire grid it may change).
struct WorldContext
{
	FireGrid* fire = nullptr;
	const std::vector<float>* tanSlope = nullptr;
	const std::vector<float>* upslopeDeg = nullptr;
	const std::vector<std::string>* fuelCategory = nullptr;  // "" = non-fuel
	const std::vector<float>* value = nullptr;
	const std::vector<float>* threat = nullptr;
	double windSpeedMps = 0, windFromDeg = 0;
	double hour = 0;
	int tMin = 0;
	std::pair<double, double> staging, heliBase;
	const std::vector<std::pair<double, double>>* dipSites = nullptr;
	const std::vector<std::pair<double, double>>* waterPoints = nullptr;
	Rng* rng = nullptr;
	const GroundRouter* router = nullptr;  // null → straight lines (unit tests)
	std::vector<Event> events;
	double waterUsedL = 0;
};

std::pair<int, int> CellOf(double x, double y);
std::pair<double, double> CellCenter(int row, int col);
bool OnMap(double x, double y);
double ToblerFactor(const WorldContext& ctx, double x, double y, double headingDeg);
std::pair<double, double> NearestPoint(const std::vector<std::pair<double, double>>& points, double x, double y);
std::pair<double, double> OffsetPoint(double x, double y, double bearingDeg, double distM);

class Unit
{
public:
	Unit(UnitType type, int slot, int indexOfType, double arriveMin, double x, double y);
	virtual ~Unit() = default;

	virtual int DefaultMode() const = 0;
	virtual void SetOrder(int sector, int mode);
	virtual bool Available(double tMin) const { return tMin >= arriveMin && !injured; }
	virtual void Tick(WorldContext& ctx, double dtMin) = 0;
	virtual double FuelFraction() const { return 1.0; }
	double WaterFraction() const { return capacityL > 0 ? waterL / capacityL : 0.0; }

	// Straight-line move; returns (arrived, minutes left in the budget).
	std::pair<bool, double> MoveTowards(double tx, double ty, double speedMMin, double budgetMin);
	double HeadingTo(double tx, double ty) const;

	UnitType type;
	int slot;
	std::string uid;
	double arriveMin;
	double x, y;
	UnitStatus status = UnitStatus::Idle;
	int orderSector = 0;
	int orderMode = 0;
	bool orderChanged = true;  // never reset, exactly like base.py (see docs/how-unreal-works.md)
	bool injured = false;
	double waterL = 0, capacityL = 0;
	double busyMin = 0;
	double airborneMin = 0;  // helicopters only
	std::vector<uint8_t> revealed;  // drones only: cells seen this minute
};

class Helicopter : public Unit
{
public:
	Helicopter(int slot, int index, const HeliConfig& cfg, double arriveMin, std::pair<double, double> base);
	int DefaultMode() const override { return HELI_HOLD; }
	void Tick(WorldContext& ctx, double dtMin) override;
	double FuelFraction() const override { return fuelMin / cfg_.enduranceMin; }
	bool ChooseTarget(const WorldContext& ctx, int& row, int& col) const;

	enum class Phase { Landed, Flying, Filling, Dropping, Refueling };
	Phase phase = Phase::Landed;
	double phaseLeft = 0;
	double fuelMin;
	bool hasTarget = false;
	int targetRow = 0, targetCol = 0;

private:
	double Advance(WorldContext& ctx, double budget);
	void Drop(WorldContext& ctx);
	bool IsNight(const WorldContext& ctx) const;
	bool NeedsFuel(const WorldContext& ctx) const;
	int GoalForOrder(const WorldContext& ctx) const;  // 0 base, 1 dip, 2 sector
	HeliConfig cfg_;
	double speed_;
};

class Crew : public Unit
{
public:
	Crew(int slot, int index, const CrewConfig& cfg, double arriveMin, std::pair<double, double> staging);
	int DefaultMode() const override { return CREW_RETREAT; }
	void SetOrder(int sector, int mode) override;
	void Tick(WorldContext& ctx, double dtMin) override;
	bool CheckCaught(WorldContext& ctx);

	std::vector<std::pair<int, int>> lineCells;
	double cutProgressM = 0, fillingLeft = 0;
	bool refilling = false, retreating = false, caught = false;
	std::vector<std::pair<double, double>> waypoints;
	bool hasRouteGoal = false;
	std::pair<int, int> routeGoal{0, 0};
	bool routeReaches = true;

private:
	std::pair<bool, double> Go(WorldContext& ctx, double tx, double ty, double budget, bool escaping = false);
	std::pair<bool, double> DriveRoute(WorldContext& ctx, double tx, double ty, double budget);
	double FireDistanceCells(const WorldContext& ctx) const;
	std::pair<double, double> EscapePoint(const WorldContext& ctx) const;
	std::pair<double, double> AwayFromNearest(const WorldContext& ctx, const std::vector<int>& rows, const std::vector<int>& cols) const;
	void PlanLine(const WorldContext& ctx);
	double WorkLine(WorldContext& ctx, double budget);
	bool AttackTarget(const WorldContext& ctx, int& row, int& col) const;
	bool StandoffCell(const WorldContext& ctx, int tr, int tc, int& row, int& col) const;
	double WorkAttack(WorldContext& ctx, double budget);
	double WorkRefill(WorldContext& ctx, double budget);
	CrewConfig cfg_;
	double walk_, drive_;
};

class Drone : public Unit
{
public:
	Drone(int slot, int index, const DroneConfig& cfg, double arriveMin, std::pair<double, double> staging);
	int DefaultMode() const override { return DRONE_RETURN; }
	bool Available(double tMin) const override { return cfg_.enabled && Unit::Available(tMin); }
	void SetOrder(int sector, int mode) override;
	void Tick(WorldContext& ctx, double dtMin) override;
	double FuelFraction() const override { return batteryMin / cfg_.enduranceMin; }
	bool Enabled() const { return cfg_.enabled; }

	double batteryMin;
	double swapLeft = 0;
	bool flying = false;
	std::vector<std::pair<double, double>> waypoints;

private:
	std::vector<std::pair<double, double>> Lawnmower() const;
	void Reveal(int h, int w);
	std::pair<bool, double> Fly(WorldContext& ctx, double tx, double ty, double budget);
	DroneConfig cfg_;
	double speed_;
};
}  // namespace wf
