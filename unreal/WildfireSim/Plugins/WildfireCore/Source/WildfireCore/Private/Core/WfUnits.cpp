#include "WfUnits.h"

#include <algorithm>
#include <cmath>

#include "WfFirePhysics.h"

namespace wf
{
// ================================================================ shared helpers (base.py)
std::pair<int, int> CellOf(double x, double y)
{
	const int col = static_cast<int>(Clamp(FloorDiv(x, kCellSizeM), 0, kMapCells - 1));
	const int row = static_cast<int>(Clamp(FloorDiv(y, kCellSizeM), 0, kMapCells - 1));
	return {row, col};
}

std::pair<double, double> CellCenter(int row, int col) { return {(col + 0.5) * kCellSizeM, (row + 0.5) * kCellSizeM}; }

bool OnMap(double x, double y) { return 0.0 <= x && x < kMapSizeM && 0.0 <= y && y < kMapSizeM; }

double ToblerFactor(const WorldContext& ctx, double x, double y, double headingDeg)
{
	// Tobler (1993): v ∝ exp(−3.5·|s + 0.05|), s = slope along the travel direction; 1 on flat ground.
	// Evaluated in float32 like NumPy does (tan_slope and upslope are float32 grids).
	if (!OnMap(x, y)) return 1.0;
	const auto rc = CellOf(x, y);
	const size_t i = static_cast<size_t>(rc.first) * kMapCells + rc.second;
	const float diff = static_cast<float>(headingDeg) - (*ctx.upslopeDeg)[i];
	const float slopeAlong = (*ctx.tanSlope)[i] * std::cos(diff * static_cast<float>(kDegToRad));
	const float num = std::exp(-3.5f * std::fabs(slopeAlong + 0.05f));
	return static_cast<double>(num) / std::exp(-3.5 * 0.05);
}

std::pair<double, double> NearestPoint(const std::vector<std::pair<double, double>>& points, double x, double y)
{
	size_t best = 0;
	double bestD = kInf;
	for (size_t i = 0; i < points.size(); ++i)
	{
		const double d = std::hypot(points[i].first - x, points[i].second - y);
		if (d < bestD)
		{
			bestD = d;
			best = i;
		}
	}
	return points[best];
}

std::pair<double, double> OffsetPoint(double x, double y, double bearingDeg, double distM)
{
	double east = 0, north = 0;
	BearingToVector(bearingDeg, east, north);
	return {x + east * distM, y - north * distM};  // y grows south
}

// ================================================================ Unit
Unit::Unit(UnitType typeIn, int slotIn, int indexOfType, double arrive, double xIn, double yIn)
    : type(typeIn), slot(slotIn), arriveMin(arrive), x(xIn), y(yIn)
{
	uid = std::string(kUnitTypeNames[static_cast<size_t>(typeIn)]) + "_" + std::to_string(indexOfType);
}

void Unit::SetOrder(int sector, int mode)
{
	if (sector != orderSector || mode != orderMode) orderChanged = true;
	orderSector = sector;
	orderMode = mode;
}

std::pair<bool, double> Unit::MoveTowards(double tx, double ty, double speedMMin, double budgetMin)
{
	const double dist = std::hypot(tx - x, ty - y);
	if (dist <= 1e-6) return {true, budgetMin};
	const double reach = speedMMin * budgetMin;
	if (reach >= dist)
	{
		x = tx;
		y = ty;
		return {true, budgetMin - dist / speedMMin};
	}
	x += (tx - x) / dist * reach;
	y += (ty - y) / dist * reach;
	return {false, 0.0};
}

double Unit::HeadingTo(double tx, double ty) const { return PyMod(std::atan2(tx - x, -(ty - y)) / kDegToRad, 360.0); }

// ================================================================ Helicopter (helicopter.py)
Helicopter::Helicopter(int slotIn, int index, const HeliConfig& cfg, double arrive, std::pair<double, double> base)
    : Unit(UnitType::Heli, slotIn, index, arrive, base.first, base.second), fuelMin(cfg.enduranceMin), cfg_(cfg)
{
	orderMode = DefaultMode();
	capacityL = cfg.bucketL;
	waterL = cfg.bucketL;  // leaves base with a full bucket
	speed_ = cfg.speedKmPerMin * 1000.0;
}

bool Helicopter::IsNight(const WorldContext& ctx) const { return InHours(ctx.hour, cfg_.nightHours); }

bool Helicopter::NeedsFuel(const WorldContext& ctx) const
{
	const double toBase = std::hypot(ctx.heliBase.first - x, ctx.heliBase.second - y) / speed_;
	return fuelMin < toBase + cfg_.fuelReserveMin;
}

bool Helicopter::ChooseTarget(const WorldContext& ctx, int& row, int& col) const
{
	// 1. most-threatened asset (max value × threat over UNBURNED cells) 2. burning cell of the sector
	// closest to it 3. aim one cell ahead of the front on the asset's side if that cell is UNBURNED.
	const FireGrid& fire = *ctx.fire;
	const SectorBounds b = SectorBoundsOf(orderSector);
	std::vector<int> rows, cols;
	for (int r = b.r0; r < b.r1; ++r)
		for (int c = b.c0; c < b.c1; ++c)
			if (fire.state[static_cast<size_t>(r) * fire.w + c] == BURNING)
			{
				rows.push_back(r);
				cols.push_back(c);
			}
	if (rows.empty()) return false;
	int ar = (b.r0 + b.r1) / 2, ac = (b.c0 + b.c1) / 2;
	float best = 0.0f;
	int bestIdx = -1;
	for (size_t i = 0; i < fire.state.size(); ++i)
	{
		const float p = fire.state[i] == UNBURNED ? (*ctx.value)[i] * (*ctx.threat)[i] : 0.0f;
		if (bestIdx < 0 || p > best)
		{
			best = p;
			bestIdx = static_cast<int>(i);
		}
	}
	if (best > 0)
	{
		ar = bestIdx / fire.w;
		ac = bestIdx % fire.w;
	}
	size_t pick = 0;
	long long bestD = -1;
	for (size_t i = 0; i < rows.size(); ++i)
	{
		const long long d = static_cast<long long>(rows[i] - ar) * (rows[i] - ar) + static_cast<long long>(cols[i] - ac) * (cols[i] - ac);
		if (bestD < 0 || d < bestD)
		{
			bestD = d;
			pick = i;
		}
	}
	const int br = rows[pick], bc = cols[pick];
	const int stepR = Sign(ar - br), stepC = Sign(ac - bc);
	const int aheadR = br + stepR, aheadC = bc + stepC;
	if ((stepR || stepC) && aheadR >= 0 && aheadR < fire.h && aheadC >= 0 && aheadC < fire.w &&
	    fire.state[static_cast<size_t>(aheadR) * fire.w + aheadC] == UNBURNED)
	{
		row = aheadR;
		col = aheadC;
		return true;
	}
	row = br;
	col = bc;
	return true;
}

void Helicopter::Drop(WorldContext& ctx)
{
	// Water drifts downwind by drift × wind speed; the script aims upwind by the same amount, so only the
	// random aiming error remains. D4: only delivery_efficiency of the water reaches the fuel.
	const auto t = CellCenter(targetRow, targetCol);
	double east = 0, north = 0;
	BearingToVector(ctx.windFromDeg + 180.0, east, north);
	const double drift = cfg_.driftMPerMps * ctx.windSpeedMps;
	const double aimX = t.first - east * drift, aimY = t.second + north * drift;
	const double landX = aimX + east * drift + ctx.rng->Normal(0.0, cfg_.aimErrorSigmaM);
	const double landY = aimY - north * drift + ctx.rng->Normal(0.0, cfg_.aimErrorSigmaM);
	const int nCells = std::max(1, static_cast<int>(RoundHalfEven(waterL / cfg_.coverageLPerM2 / (kCellSizeM * kCellSizeM))));
	const double effectivePerCell = waterL * cfg_.deliveryEfficiency / nCells;
	const auto lrc = CellOf(landX, landY);
	const int pattern[5][2] = {{0, 0}, {0, 1}, {1, 0}, {0, -1}, {-1, 0}};
	for (int i = 0; i < std::min(nCells, 5); ++i)
	{
		const int r = lrc.first + pattern[i][0], c = lrc.second + pattern[i][1];
		if (r >= 0 && r < ctx.fire->h && c >= 0 && c < ctx.fire->w) ctx.fire->ApplyWater(r, c, effectivePerCell);
	}
	Event e;
	e.type = "drop";
	e.x = std::round(landX * 10.0) / 10.0;
	e.y = std::round(landY * 10.0) / 10.0;
	e.liters = waterL;
	e.unit = uid;
	ctx.events.push_back(e);
	ctx.waterUsedL += waterL;
	waterL = 0.0;
}

void Helicopter::Tick(WorldContext& ctx, double dtMin)
{
	if (!Available(ctx.tMin))
	{
		status = UnitStatus::Idle;
		return;
	}
	double budget = dtMin;
	for (int i = 0; i < 8; ++i)  // a few phase changes can happen inside one minute
	{
		if (budget <= 1e-9) break;
		budget = Advance(ctx, budget);
	}
	if (phase == Phase::Flying || phase == Phase::Dropping || phase == Phase::Filling)
	{
		airborneMin += dtMin;
		fuelMin = std::max(fuelMin - dtMin, 0.0);
		busyMin += dtMin;
	}
}

int Helicopter::GoalForOrder(const WorldContext& ctx) const
{
	if (IsNight(ctx) || NeedsFuel(ctx) || orderMode == HELI_HOLD) return 0;
	if (waterL < capacityL && (orderMode == HELI_REFILL || waterL <= 0)) return 1;
	return 2;
}

double Helicopter::Advance(WorldContext& ctx, double budget)
{
	// Timed phases (fill, drop, refuel) run to completion first.
	if ((phase == Phase::Filling || phase == Phase::Dropping || phase == Phase::Refueling) && phaseLeft > 0)
	{
		const double used = std::min(budget, phaseLeft);
		phaseLeft -= used;
		budget -= used;
		if (phaseLeft > 1e-9)
		{
			status = phase == Phase::Dropping ? UnitStatus::Working : UnitStatus::Refilling;
			return 0.0;
		}
		if (phase == Phase::Filling) waterL = capacityL;
		else if (phase == Phase::Dropping) Drop(ctx);
		else fuelMin = cfg_.enduranceMin;
		phase = phase != Phase::Refueling ? Phase::Flying : Phase::Landed;
		return budget;
	}

	const int goal = GoalForOrder(ctx);
	const bool night = IsNight(ctx);

	if (goal == 0)  // base
	{
		const auto moved = MoveTowards(ctx.heliBase.first, ctx.heliBase.second, speed_, budget);
		budget = moved.second;
		if (!moved.first)
		{
			phase = Phase::Flying;
			status = UnitStatus::Traveling;
			return 0.0;
		}
		// Refuel when low (or overnight); a half-full helicopter can launch again at once.
		if (fuelMin < cfg_.enduranceMin * (night ? 1.0 : 0.5))
		{
			phase = Phase::Refueling;
			phaseLeft = cfg_.refuelMin;
			status = UnitStatus::Refilling;
			return budget;
		}
		phase = Phase::Landed;
		status = night ? UnitStatus::Grounded : UnitStatus::Idle;
		return 0.0;
	}

	if (goal == 1)  // dip site
	{
		const auto dip = NearestPoint(*ctx.dipSites, x, y);
		const auto moved = MoveTowards(dip.first, dip.second, speed_, budget);
		budget = moved.second;
		if (!moved.first)
		{
			phase = Phase::Flying;
			status = UnitStatus::Traveling;
			return 0.0;
		}
		phase = Phase::Filling;
		phaseLeft = cfg_.fillMin;
		status = UnitStatus::Refilling;
		return budget;
	}

	// goal == sector
	double sx = 0, sy = 0;
	SectorCenterM(orderSector, sx, sy);
	if (orderMode == HELI_DROP)
	{
		const uint8_t s = hasTarget ? ctx.fire->state[static_cast<size_t>(targetRow) * ctx.fire->w + targetCol] : 0;
		if (!hasTarget || !(s == BURNING || s == UNBURNED)) hasTarget = ChooseTarget(ctx, targetRow, targetCol);
		if (hasTarget)
		{
			const auto c = CellCenter(targetRow, targetCol);
			sx = c.first;
			sy = c.second;
		}
	}
	const auto moved = MoveTowards(sx, sy, speed_, budget);
	budget = moved.second;
	if (!moved.first)
	{
		phase = Phase::Flying;
		status = UnitStatus::Traveling;
		return 0.0;
	}
	if (orderMode == HELI_DROP)
	{
		hasTarget = ChooseTarget(ctx, targetRow, targetCol);  // re-check on arrival
		if (hasTarget)
		{
			phase = Phase::Dropping;
			phaseLeft = cfg_.dropMin;
			status = UnitStatus::Working;
			return budget;
		}
	}
	// Nothing to drop on (or REFILL done): land at the sector and wait without burning fuel.
	phase = Phase::Landed;
	status = UnitStatus::Idle;
	return 0.0;
}

// ================================================================ Crew (crew.py)
Crew::Crew(int slotIn, int index, const CrewConfig& cfg, double arrive, std::pair<double, double> staging)
    : Unit(UnitType::Crew, slotIn, index, arrive, staging.first, staging.second), cfg_(cfg)
{
	orderMode = DefaultMode();
	capacityL = cfg.tankL;
	waterL = cfg.tankL;
	walk_ = cfg.walkSpeedKmh * 1000.0 / 60.0;
	drive_ = cfg.driveSpeedKmh * 1000.0 / 60.0;
}

void Crew::SetOrder(int sector, int mode)
{
	Unit::SetOrder(sector, mode);
	if (orderChanged) lineCells.clear();
}

std::pair<bool, double> Crew::Go(WorldContext& ctx, double tx, double ty, double budget, bool escaping)
{
	// Drive (far) or walk (within 3 cells), slowed by slope. Crews never move INTO the safety zone:
	// a move that would end within safety_radius of a burning cell is undone (unless escaping).
	const bool isFar = std::hypot(tx - x, ty - y) > 3 * kCellSizeM;
	const double oldX = x, oldY = y;
	std::pair<bool, double> res;
	if (isFar && !escaping && ctx.router != nullptr && OnMap(x, y) && OnMap(tx, ty))
	{
		res = DriveRoute(ctx, tx, ty, budget);
	}
	else
	{
		hasRouteGoal = false;  // walking / escaping leaves any planned route
		const double speed = (isFar ? drive_ : walk_) * ToblerFactor(ctx, x, y, HeadingTo(tx, ty));
		res = MoveTowards(tx, ty, speed, budget);
	}
	if (!escaping && FireDistanceCells(ctx) <= cfg_.safetyRadiusCells)
	{
		x = oldX;
		y = oldY;
		return {false, 0.0};
	}
	return res;
}

std::pair<bool, double> Crew::DriveRoute(WorldContext& ctx, double tx, double ty, double budget)
{
	// Planned once per goal cell, re-planned when fire now blocks a waypoint. If the truck can't reach the
	// goal it parks as close as it can and the crew walks the rest (≤ max_walk_cells).
	const GroundRouter& router = *ctx.router;
	const FireGrid& fire = *ctx.fire;
	std::vector<uint8_t> burning(fire.state.size());
	for (size_t i = 0; i < burning.size(); ++i) burning[i] = fire.state[i] == BURNING;
	const auto goalCell = router.CellOf(tx, ty);
	bool blocked = false;
	for (const auto& wp : waypoints)
	{
		const auto c = router.CellOf(wp.first, wp.second);
		if (burning[static_cast<size_t>(c.first) * fire.w + c.second])
		{
			blocked = true;
			break;
		}
	}
	if (!hasRouteGoal || goalCell != routeGoal || blocked)
	{
		bool reaches = false;
		waypoints = router.Route({x, y}, {tx, ty}, &burning, reaches);
		routeReaches = reaches;
		routeGoal = goalCell;
		hasRouteGoal = true;
	}
	while (!waypoints.empty() && budget > 1e-9)
	{
		const double wx = waypoints.front().first, wy = waypoints.front().second;
		const auto a = router.CellOf(x, y), b = router.CellOf(wx, wy);
		const double length = std::max(std::hypot(wx - x, wy - y), 1.0);
		const double factor = a != b ? router.StepSpeed(a, b, length) : router.Factor(b.first, b.second);
		const auto moved = MoveTowards(wx, wy, drive_ * std::max(factor, 0.05), budget);
		budget = moved.second;
		if (moved.first) waypoints.erase(waypoints.begin());
	}
	if (!waypoints.empty()) return {false, 0.0};
	if (routeReaches) return {true, budget};
	if (std::hypot(tx - x, ty - y) <= cfg_.maxWalkCells * kCellSizeM)
	{
		const double speed = walk_ * ToblerFactor(ctx, x, y, HeadingTo(tx, ty));
		return MoveTowards(tx, ty, speed, budget);
	}
	return {false, 0.0};
}

double Crew::FireDistanceCells(const WorldContext& ctx) const
{
	// Chebyshev distance (cells) to the nearest burning cell within a small box (inf if none / off-map).
	if (!OnMap(x, y)) return kInf;
	const auto rc = CellOf(x, y);
	const int k = cfg_.retreatClearanceCells + 1;
	const FireGrid& fire = *ctx.fire;
	double best = kInf;
	for (int r = std::max(rc.first - k, 0); r <= std::min(rc.first + k, fire.h - 1); ++r)
		for (int c = std::max(rc.second - k, 0); c <= std::min(rc.second + k, fire.w - 1); ++c)
			if (fire.state[static_cast<size_t>(r) * fire.w + c] == BURNING)
				best = std::min(best, static_cast<double>(std::max(std::abs(r - rc.first), std::abs(c - rc.second))));
	return best;
}

std::pair<double, double> Crew::EscapePoint(const WorldContext& ctx) const
{
	// The safest point retreat_clearance + 1 cells away, checked in escape_directions directions: a way that
	// crosses a burning cell is rejected; of the rest, the end point farthest from any fire wins (D15, D16).
	const FireGrid& fire = *ctx.fire;
	std::vector<int> rows, cols;
	for (int r = 0; r < fire.h; ++r)
		for (int c = 0; c < fire.w; ++c)
			if (fire.state[static_cast<size_t>(r) * fire.w + c] == BURNING)
			{
				rows.push_back(r);
				cols.push_back(c);
			}
	const int nDir = cfg_.escapeDirections;
	const int nCells = cfg_.retreatClearanceCells + 1;
	const int nSteps = 2 * nCells;  // check the path every half cell
	bool found = false;
	std::pair<double, double> best{0, 0};
	double bestGap = -1.0;
	for (int d = 0; d < nDir; ++d)
	{
		const double angle = d * (2.0 * kPi / nDir);
		const double tx = x + std::cos(angle) * nCells * kCellSizeM;
		const double ty = y + std::sin(angle) * nCells * kCellSizeM;
		bool crosses = false;
		for (int s = 1; s <= nSteps; ++s)
		{
			const double step = s == nSteps ? 1.0 : s * (1.0 / nSteps);  // np.linspace(0, 1, 2n+1)[1:]
			const int pr = static_cast<int>(FloorDiv(y + (ty - y) * step, kCellSizeM));
			const int pc = static_cast<int>(FloorDiv(x + (tx - x) * step, kCellSizeM));
			if (pr >= 0 && pr < fire.h && pc >= 0 && pc < fire.w && fire.state[static_cast<size_t>(pr) * fire.w + pc] == BURNING)
			{
				crosses = true;
				break;
			}
		}
		if (crosses) continue;  // this way runs through the fire
		const int er = static_cast<int>(FloorDiv(ty, kCellSizeM)), ec = static_cast<int>(FloorDiv(tx, kCellSizeM));
		double gap = kInf;
		for (size_t i = 0; i < rows.size(); ++i)
			gap = std::min(gap, static_cast<double>(std::max(std::abs(rows[i] - er), std::abs(cols[i] - ec))));
		if (gap > bestGap)
		{
			best = {tx, ty};
			bestGap = gap;
			found = true;
		}
	}
	return found ? best : AwayFromNearest(ctx, rows, cols);
}

std::pair<double, double> Crew::AwayFromNearest(const WorldContext& ctx, const std::vector<int>& rows, const std::vector<int>& cols) const
{
	const auto rc = CellOf(x, y);
	size_t pick = 0;
	long long bestD = -1;
	for (size_t i = 0; i < rows.size(); ++i)
	{
		const long long d = static_cast<long long>(rows[i] - rc.first) * (rows[i] - rc.first) +
		                    static_cast<long long>(cols[i] - rc.second) * (cols[i] - rc.second);
		if (bestD < 0 || d < bestD)
		{
			bestD = d;
			pick = i;
		}
	}
	const auto f = CellCenter(rows[pick], cols[pick]);
	double ax = x - f.first, ay = y - f.second;
	const double norm = std::hypot(ax, ay);
	if (norm > 0)
	{
		ax /= norm;
		ay /= norm;
	}
	else
	{
		ax = 0.0;
		ay = 1.0;
	}
	const double dist = (cfg_.retreatClearanceCells + 1) * kCellSizeM;
	const double size = ctx.fire->w * kCellSizeM;
	return {Clamp(x + ax * dist, 15, size - 15), Clamp(y + ay * dist, 15, size - 15)};
}

void Crew::PlanLine(const WorldContext& ctx)
{
	// Cells along the sector edge that faces the fire, nearest end first (§5.4 LINE).
	const SectorBounds b = SectorBoundsOf(orderSector);
	const FireGrid& fire = *ctx.fire;
	double sumR = 0, sumC = 0;
	int count = 0;
	for (int r = 0; r < fire.h; ++r)
		for (int c = 0; c < fire.w; ++c)
			if (fire.state[static_cast<size_t>(r) * fire.w + c] == BURNING)
			{
				sumR += r;
				sumC += c;
				++count;
			}
	lineCells.clear();
	if (count == 0) return;
	const double dr = sumR / count - (b.r0 + b.r1) / 2.0;
	const double dc = sumC / count - (b.c0 + b.c1) / 2.0;
	if (std::fabs(dr) >= std::fabs(dc))
	{
		const int edgeRow = dr < 0 ? b.r0 : b.r1 - 1;
		for (int c = b.c0; c < b.c1; ++c) lineCells.push_back({edgeRow, c});
	}
	else
	{
		const int edgeCol = dc < 0 ? b.c0 : b.c1 - 1;
		for (int r = b.r0; r < b.r1; ++r) lineCells.push_back({r, edgeCol});
	}
	const auto rc = CellOf(x, y);
	auto d2 = [&](const std::pair<int, int>& p) {
		return (p.first - rc.first) * (p.first - rc.first) + (p.second - rc.second) * (p.second - rc.second);
	};
	if (d2(lineCells.back()) < d2(lineCells.front())) std::reverse(lineCells.begin(), lineCells.end());
}

double Crew::WorkLine(WorldContext& ctx, double budget)
{
	if (lineCells.empty()) PlanLine(ctx);
	FireGrid& fire = *ctx.fire;
	auto stateAt = [&](const std::pair<int, int>& p) { return fire.state[static_cast<size_t>(p.first) * fire.w + p.second]; };
	while (!lineCells.empty() && !(stateAt(lineCells.front()) == UNBURNED || stateAt(lineCells.front()) == WET))
		lineCells.erase(lineCells.begin());  // already burned / non-fuel / firebreak: skip
	if (lineCells.empty())
	{
		status = UnitStatus::Idle;
		return 0.0;
	}
	const int row = lineCells.front().first, col = lineCells.front().second;
	const auto c = CellCenter(row, col);
	const auto moved = Go(ctx, c.first, c.second, budget);
	budget = moved.second;
	if (!moved.first)
	{
		status = UnitStatus::Traveling;
		return 0.0;
	}
	const std::string& category = (*ctx.fuelCategory)[static_cast<size_t>(row) * fire.w + col];
	const auto it = cfg_.lineRateMPerMin.find(category);
	const double rate = it == cfg_.lineRateMPerMin.end() ? 1.0 : it->second;
	cutProgressM += rate * budget;
	status = UnitStatus::Working;
	if (cutProgressM >= kCellSizeM)
	{
		const double leftover = (cutProgressM - kCellSizeM) / rate;
		cutProgressM = 0.0;
		if (fire.MakeFirebreak(row, col))
		{
			Event e;
			e.type = "firebreak";
			e.x = c.first;
			e.y = c.second;
			e.unit = uid;
			ctx.events.push_back(e);
		}
		lineCells.erase(lineCells.begin());
		return leftover;
	}
	return 0.0;
}

bool Crew::AttackTarget(const WorldContext& ctx, int& row, int& col) const
{
	// Nearest burning cell in the ordered sector.
	const SectorBounds b = SectorBoundsOf(orderSector);
	const FireGrid& fire = *ctx.fire;
	const auto rc = CellOf(x, y);
	long long bestD = -1;
	for (int r = b.r0; r < b.r1; ++r)
		for (int c = b.c0; c < b.c1; ++c)
		{
			if (fire.state[static_cast<size_t>(r) * fire.w + c] != BURNING) continue;
			const long long d = static_cast<long long>(r - rc.first) * (r - rc.first) + static_cast<long long>(c - rc.second) * (c - rc.second);
			if (bestD < 0 || d < bestD)
			{
				bestD = d;
				row = r;
				col = c;
			}
		}
	return bestD >= 0;
}

bool Crew::StandoffCell(const WorldContext& ctx, int tr, int tc, int& row, int& col) const
{
	// Closest cell exactly hose_reach cells from the target that is outside the safety zone (D13).
	const int reach = cfg_.hoseReachCells, safety = cfg_.safetyRadiusCells;
	const FireGrid& fire = *ctx.fire;
	std::vector<int> br, bc;
	for (int r = 0; r < fire.h; ++r)
		for (int c = 0; c < fire.w; ++c)
			if (fire.state[static_cast<size_t>(r) * fire.w + c] == BURNING)
			{
				br.push_back(r);
				bc.push_back(c);
			}
	const auto rc = CellOf(x, y);
	double bestD = kInf;
	bool found = false;
	for (int dr = -reach; dr <= reach; ++dr)
		for (int dc = -reach; dc <= reach; ++dc)
		{
			if (std::max(std::abs(dr), std::abs(dc)) != reach) continue;  // only the ring at hose reach
			const int cr = tr + dr, cc = tc + dc;
			if (!(cr >= 0 && cr < fire.h && cc >= 0 && cc < fire.w)) continue;
			int nearest = 1 << 30;
			for (size_t i = 0; i < br.size(); ++i) nearest = std::min(nearest, std::max(std::abs(br[i] - cr), std::abs(bc[i] - cc)));
			if (nearest <= safety) continue;  // too close to some other burning cell
			const double d = static_cast<double>((cr - rc.first) * (cr - rc.first) + (cc - rc.second) * (cc - rc.second));
			if (d < bestD)
			{
				bestD = d;
				row = cr;
				col = cc;
				found = true;
			}
		}
	return found;
}

double Crew::WorkAttack(WorldContext& ctx, double budget)
{
	int tr = 0, tc = 0;
	if (!AttackTarget(ctx, tr, tc))
	{
		double sx = 0, sy = 0;
		SectorCenterM(orderSector, sx, sy);
		const auto moved = Go(ctx, sx, sy, budget);
		status = moved.first ? UnitStatus::Idle : UnitStatus::Traveling;
		return 0.0;
	}
	const auto rc = CellOf(x, y);
	const int reach = cfg_.hoseReachCells;
	if (std::max(std::abs(tr - rc.first), std::abs(tc - rc.second)) > reach || !OnMap(x, y))
	{
		int sr = 0, sc = 0;
		if (StandoffCell(ctx, tr, tc, sr, sc))
		{
			const auto c = CellCenter(sr, sc);
			Go(ctx, c.first, c.second, budget);
		}
		status = UnitStatus::Traveling;
		return 0.0;
	}
	status = UnitStatus::Working;
	int sprayed = 0;
	const double litres = cfg_.waterPerCellL;
	while (sprayed < cfg_.sprayCellsPerMin && waterL >= litres)
	{
		// D4: the hose delivers effective litres; a forest cell needs ~700 L, so a crew may spray it for
		// several minutes. Water is spent either way.
		ctx.fire->ApplyWater(tr, tc, litres * cfg_.deliveryEfficiency);
		const auto c = CellCenter(tr, tc);
		Event e;
		e.type = "spray";
		e.x = c.first;
		e.y = c.second;
		e.liters = litres;
		e.unit = uid;
		ctx.events.push_back(e);
		waterL -= litres;
		ctx.waterUsedL += litres;
		++sprayed;
		if (!AttackTarget(ctx, tr, tc) || std::max(std::abs(tr - rc.first), std::abs(tc - rc.second)) > reach) break;
	}
	return 0.0;
}

double Crew::WorkRefill(WorldContext& ctx, double budget)
{
	if (fillingLeft <= 0)
	{
		const auto wp = NearestPoint(*ctx.waterPoints, x, y);
		const auto moved = Go(ctx, wp.first, wp.second, budget);
		budget = moved.second;
		if (!moved.first)
		{
			status = UnitStatus::Traveling;
			return 0.0;
		}
		fillingLeft = cfg_.fillMin;
	}
	const double used = std::min(budget, fillingLeft);
	fillingLeft -= used;
	status = UnitStatus::Refilling;
	if (fillingLeft <= 1e-9)
	{
		fillingLeft = 0.0;
		waterL = capacityL;
		refilling = false;
		return budget - used;
	}
	return 0.0;
}

void Crew::Tick(WorldContext& ctx, double dtMin)
{
	if (!Available(ctx.tMin))
	{
		status = injured ? UnitStatus::Grounded : UnitStatus::Idle;
		return;
	}
	double budget = dtMin;
	// Safety first (§5.4): fire within safety_radius → retreat until it is ≥ retreat_clearance away.
	const double dist = FireDistanceCells(ctx);
	if (dist <= cfg_.safetyRadiusCells) retreating = true;
	if (retreating)
	{
		if (dist >= cfg_.retreatClearanceCells)
		{
			retreating = false;
		}
		else
		{
			const auto esc = EscapePoint(ctx);
			Go(ctx, esc.first, esc.second, budget, true);
			status = UnitStatus::Traveling;
			busyMin += dtMin;
			return;
		}
	}
	const int mode = orderMode;
	if (mode == CREW_ATTACK && waterL < cfg_.waterPerCellL) refilling = true;  // auto-refill when empty
	for (int i = 0; i < 4; ++i)
	{
		if (budget <= 1e-9) break;
		if (refilling || mode == CREW_REFILL)
		{
			if (mode == CREW_REFILL && waterL >= capacityL && fillingLeft <= 0)
			{
				status = UnitStatus::Idle;
				break;
			}
			budget = WorkRefill(ctx, budget);
		}
		else if (mode == CREW_RETREAT)
		{
			const auto moved = Go(ctx, ctx.staging.first, ctx.staging.second, budget);
			budget = moved.second;
			status = moved.first ? UnitStatus::Idle : UnitStatus::Traveling;
			break;
		}
		else if (mode == CREW_LINE)
		{
			budget = WorkLine(ctx, budget);
		}
		else
		{
			budget = WorkAttack(ctx, budget);
		}
	}
	if (status != UnitStatus::Idle) busyMin += dtMin;
}

bool Crew::CheckCaught(WorldContext& ctx)
{
	// After the fire moves: is the crew standing in a burning cell? (crew lost, C_crew penalty)
	if (injured || !OnMap(x, y) || !Available(ctx.tMin)) return false;
	const auto rc = CellOf(x, y);
	if (ctx.fire->state[static_cast<size_t>(rc.first) * ctx.fire->w + rc.second] == BURNING)
	{
		injured = caught = true;
		status = UnitStatus::Grounded;
		Event e;
		e.type = "caught";
		e.x = x;
		e.y = y;
		e.unit = uid;
		ctx.events.push_back(e);
		return true;
	}
	return false;
}

// ================================================================ Drone (drone.py)
Drone::Drone(int slotIn, int index, const DroneConfig& cfg, double arrive, std::pair<double, double> staging)
    : Unit(UnitType::Drone, slotIn, index, arrive, staging.first, staging.second), batteryMin(cfg.enduranceMin), cfg_(cfg)
{
	orderMode = DefaultMode();
	speed_ = cfg.speedMps * 60.0;
}

void Drone::SetOrder(int sector, int mode)
{
	Unit::SetOrder(sector, mode);
	if (orderChanged) waypoints.clear();
}

std::vector<std::pair<double, double>> Drone::Lawnmower() const
{
	// Serpentine lanes across the sector spaced one camera footprint apart.
	const SectorBounds b = SectorBoundsOf(orderSector);
	const int half = cfg_.footprintCells / 2;
	std::vector<int> lanes;
	for (int r = b.r0 + half; r < b.r1; r += cfg_.footprintCells) lanes.push_back(r);
	if (lanes.back() < b.r1 - 1 - half) lanes.push_back(b.r1 - 1 - half);
	std::vector<std::pair<double, double>> points;
	for (size_t i = 0; i < lanes.size(); ++i)
	{
		const int ca = i % 2 == 0 ? b.c0 + half : b.c1 - 1 - half;
		const int cb = i % 2 == 0 ? b.c1 - 1 - half : b.c0 + half;
		points.push_back(CellCenter(lanes[i], ca));
		points.push_back(CellCenter(lanes[i], cb));
	}
	return points;
}

void Drone::Reveal(int h, int w)
{
	if (!OnMap(x, y)) return;
	const auto rc = CellOf(x, y);
	const int half = cfg_.footprintCells / 2;
	for (int r = std::max(rc.first - half, 0); r <= std::min(rc.first + half, h - 1); ++r)
		for (int c = std::max(rc.second - half, 0); c <= std::min(rc.second + half, w - 1); ++c)
			revealed[static_cast<size_t>(r) * w + c] = 1;
}

std::pair<bool, double> Drone::Fly(WorldContext& ctx, double tx, double ty, double budget)
{
	// Short hops so every cell passed under the camera is revealed.
	const double hop = 3 * kCellSizeM / speed_;
	bool arrived = false;
	while (budget > 1e-9)
	{
		const double step = std::min(hop, budget);
		const auto moved = MoveTowards(tx, ty, speed_, step);
		arrived = moved.first;
		budget -= step - moved.second;
		Reveal(ctx.fire->h, ctx.fire->w);
		if (arrived) break;
	}
	return {arrived, budget};
}

void Drone::Tick(WorldContext& ctx, double dtMin)
{
	revealed.assign(static_cast<size_t>(ctx.fire->h) * ctx.fire->w, 0);
	if (!Available(ctx.tMin) || !cfg_.enabled)
	{
		status = UnitStatus::Idle;
		return;
	}
	double budget = dtMin;
	const auto home = ctx.staging;
	if (swapLeft > 0)
	{
		const double used = std::min(budget, swapLeft);
		swapLeft -= used;
		status = UnitStatus::Refilling;
		if (swapLeft > 1e-9) return;
		batteryMin = cfg_.enduranceMin;
		budget -= used;
	}
	const double minutesHome = std::hypot(home.first - x, home.second - y) / speed_;
	const bool lowBattery = flying && batteryMin < minutesHome + 2.0;
	if (lowBattery || orderMode == DRONE_RETURN)
	{
		const auto moved = Fly(ctx, home.first, home.second, budget);
		budget = moved.second;
		status = UnitStatus::Traveling;
		if (moved.first)
		{
			flying = false;
			if (lowBattery || batteryMin < cfg_.enduranceMin)
			{
				swapLeft = cfg_.swapMin;
				status = UnitStatus::Refilling;
			}
			else
			{
				status = UnitStatus::Idle;
			}
		}
	}
	else if (orderMode == DRONE_HOLD)
	{
		flying = true;
		double sx = 0, sy = 0;
		SectorCenterM(orderSector, sx, sy);
		const auto moved = Fly(ctx, sx, sy, budget);
		status = moved.first ? UnitStatus::Working : UnitStatus::Traveling;
	}
	else  // SCAN
	{
		flying = true;
		if (waypoints.empty()) waypoints = Lawnmower();
		const size_t nPoints = waypoints.size();
		for (size_t i = 0; i < nPoints + 1; ++i)
		{
			if (budget <= 1e-9) break;
			const auto moved = Fly(ctx, waypoints.front().first, waypoints.front().second, budget);
			budget = moved.second;
			if (moved.first)
			{
				waypoints.push_back(waypoints.front());  // loop the pattern
				waypoints.erase(waypoints.begin());
			}
		}
		status = UnitStatus::Working;
	}
	if (flying || status == UnitStatus::Traveling)
	{
		batteryMin = std::max(batteryMin - dtMin, 0.0);
		busyMin += dtMin;
	}
}
}  // namespace wf
