#include "WfRouting.h"

#include <algorithm>
#include <cmath>
#include <functional>
#include <map>
#include <queue>
#include <string>

#include "WfContract.h"
#include "WfMath.h"

namespace wf
{
namespace
{
// ESA WorldCover class code → name used in crew.routing.speed_factor.
const char* WorldCoverName(int code)
{
	switch (code)
	{
	case 10: return "tree";
	case 20: return "shrub";
	case 30: return "grass";
	case 40: return "crop";
	case 50: return "built";
	case 60: return "bare";
	case 70: return "snow";
	case 80: return "water";
	case 90: return "wetland";
	case 95: return "wetland";
	case 100: return "grass";
	default: return "";
	}
}
constexpr int kBuilt = 50;

using QueueItem = std::pair<double, int>;  // (distance, node)
using MinQueue = std::priority_queue<QueueItem, std::vector<QueueItem>, std::greater<QueueItem>>;
}  // namespace

double ToblerGrade(double grade) { return std::exp(-3.5 * std::fabs(grade + 0.05)) / std::exp(-3.5 * 0.05); }

GroundRouter::GroundRouter(const std::vector<float>& elevation, const std::vector<uint8_t>& landcover, int rows, int cols,
                           const RoutingConfig& cfg)
    : rows_(rows), cols_(cols), maxGrade_(cfg.maxGrade)
{
	const size_t n = static_cast<size_t>(rows) * cols;
	h_.resize(n);
	for (size_t i = 0; i < n; ++i) h_[i] = static_cast<double>(elevation[i]);
	factor_.assign(n, 0.0f);
	for (size_t i = 0; i < n; ++i)
	{
		const auto it = cfg.speedFactor.find(WorldCoverName(landcover[i]));
		factor_[i] = it == cfg.speedFactor.end() ? 0.0f : static_cast<float>(it->second);
	}
	// Village cores: a built-up cell with ≥ village_core_neighbours built-up neighbours (off-map = not built).
	for (int r = 0; r < rows; ++r)
		for (int c = 0; c < cols; ++c)
		{
			if (landcover[static_cast<size_t>(r) * cols + c] != kBuilt) continue;
			int neighbours = 0;
			for (int dr = -1; dr <= 1; ++dr)
				for (int dc = -1; dc <= 1; ++dc)
				{
					if (dr == 0 && dc == 0) continue;
					const int rr = r + dr, cc = c + dc;
					if (rr >= 0 && rr < rows && cc >= 0 && cc < cols && landcover[static_cast<size_t>(rr) * cols + cc] == kBuilt)
						++neighbours;
				}
			if (neighbours >= cfg.villageCoreNeighbours) factor_[static_cast<size_t>(r) * cols + c] = 0.0f;
		}

	// All drivable steps, same rules (and the same side cells) as pathing.py _build_edges.
	adj_.assign(n, {});
	const int steps[8][2] = {{-1, 0}, {1, 0}, {0, -1}, {0, 1}, {-1, -1}, {-1, 1}, {1, -1}, {1, 1}};
	for (const auto& st : steps)
	{
		const int dr = st[0], dc = st[1];
		const double length = (dr && dc ? std::sqrt(2.0) : 1.0) * kCellSizeM;
		for (int r1 = 0; r1 < rows; ++r1)
			for (int c1 = 0; c1 < cols; ++c1)
			{
				const int r2 = r1 + dr, c2 = c1 + dc;
				if (r2 < 0 || r2 >= rows || c2 < 0 || c2 >= cols) continue;
				const size_t a = static_cast<size_t>(r1) * cols + c1, b = static_cast<size_t>(r2) * cols + c2;
				const double grade = (h_[b] - h_[a]) / length;
				const double f1 = factor_[a], f2 = factor_[b];
				const double f = f1 > 0 ? 0.5 * (f1 + f2) : f2;
				bool ok = f2 > 0 && std::fabs(grade) <= maxGrade_;
				const int sideA = r1 * cols + c2, sideB = r2 * cols + c1;
				if (dr && dc) ok = ok && factor_[static_cast<size_t>(sideA)] > 0 && factor_[static_cast<size_t>(sideB)] > 0;
				if (!ok) continue;
				adj_[a].push_back({static_cast<int>(b), sideA, sideB, length / (f * ToblerGrade(grade))});
			}
	}
}

std::pair<int, int> GroundRouter::CellOf(double x, double y) const
{
	const int col = static_cast<int>(Clamp(FloorDiv(x, kCellSizeM), 0, cols_ - 1));
	const int row = static_cast<int>(Clamp(FloorDiv(y, kCellSizeM), 0, rows_ - 1));
	return {row, col};
}

std::pair<double, double> GroundRouter::Center(int row, int col) { return {(col + 0.5) * kCellSizeM, (row + 0.5) * kCellSizeM}; }

double GroundRouter::StepSpeed(std::pair<int, int> a, std::pair<int, int> b, double lengthM) const
{
	const double fa = Factor(a.first, a.second), fb = Factor(b.first, b.second);
	if (fb <= 0) return 0.0;
	const double grade = (h_[static_cast<size_t>(b.first) * cols_ + b.second] - h_[static_cast<size_t>(a.first) * cols_ + a.second]) / lengthM;
	if (std::fabs(grade) > maxGrade_) return 0.0;
	const double f = fa > 0 ? 0.5 * (fa + fb) : fb;
	return f * ToblerGrade(grade);
}

std::pair<double, double> GroundRouter::NearestPassable(double x, double y) const
{
	const auto rc = CellOf(x, y);
	if (Factor(rc.first, rc.second) > 0) return {x, y};
	int best = -1;
	long long bestD = 0;
	for (int r = 0; r < rows_; ++r)
		for (int c = 0; c < cols_; ++c)
		{
			if (Factor(r, c) <= 0) continue;
			const long long d = static_cast<long long>(r - rc.first) * (r - rc.first) + static_cast<long long>(c - rc.second) * (c - rc.second);
			if (best < 0 || d < bestD)
			{
				best = r * cols_ + c;
				bestD = d;
			}
		}
	if (best < 0) return {x, y};
	return Center(best / cols_, best % cols_);
}

std::vector<std::pair<double, double>> GroundRouter::Route(std::pair<double, double> start, std::pair<double, double> goal,
                                                           const std::vector<uint8_t>* blocked, bool& reached) const
{
	const auto s = CellOf(start.first, start.second);
	const auto g = CellOf(goal.first, goal.second);
	const int sIdx = s.first * cols_ + s.second, gIdx = g.first * cols_ + g.second;
	if (sIdx == gIdx)
	{
		reached = true;
		return {goal};
	}
	const size_t n = static_cast<size_t>(rows_) * cols_;
	std::vector<double> dist(n, kInf);
	std::vector<int> parent(n, -1);
	std::vector<uint8_t> done(n, 0);
	MinQueue queue;
	dist[static_cast<size_t>(sIdx)] = 0.0;
	queue.push({0.0, sIdx});
	while (!queue.empty())
	{
		const QueueItem top = queue.top();
		queue.pop();
		const int u = top.second;
		if (done[static_cast<size_t>(u)]) continue;
		done[static_cast<size_t>(u)] = 1;
		for (const Edge& e : adj_[static_cast<size_t>(u)])
		{
			// Burning target or side cells cut the edge (pathing.py: cut = b[dst] | b[side_a] | b[side_b]).
			if (blocked && ((*blocked)[static_cast<size_t>(e.dst)] || (*blocked)[static_cast<size_t>(e.sideA)] ||
			                (*blocked)[static_cast<size_t>(e.sideB)]))
				continue;
			const double nd = dist[static_cast<size_t>(u)] + e.cost;
			if (nd < dist[static_cast<size_t>(e.dst)])
			{
				dist[static_cast<size_t>(e.dst)] = nd;
				parent[static_cast<size_t>(e.dst)] = u;
				queue.push({nd, e.dst});
			}
		}
	}
	int end = gIdx;
	if (!std::isfinite(dist[static_cast<size_t>(gIdx)]))
	{
		// Unreachable: stop at the reachable cell closest (straight line) to the goal.
		long long bestD = -1;
		for (size_t i = 0; i < n; ++i)
		{
			if (!std::isfinite(dist[i])) continue;
			const long long dr = static_cast<long long>(i) / cols_ - g.first, dc = static_cast<long long>(i) % cols_ - g.second;
			const long long d2 = dr * dr + dc * dc;
			if (bestD < 0 || d2 < bestD)
			{
				bestD = d2;
				end = static_cast<int>(i);
			}
		}
	}
	std::vector<int> cells;
	while (end != sIdx && end >= 0)
	{
		cells.push_back(end);
		end = parent[static_cast<size_t>(end)];
	}
	std::reverse(cells.begin(), cells.end());
	std::vector<std::pair<double, double>> waypoints;
	for (int c : cells) waypoints.push_back(Center(c / cols_, c % cols_));
	reached = !cells.empty() && cells.back() == gIdx;
	if (reached) waypoints.back() = goal;
	return waypoints;
}

std::vector<float> ThreatMap(const std::vector<uint8_t>& state, const std::vector<float>& ros,
                             const std::vector<float>& wetLeft, int h, int w, double horizonMin)
{
	const size_t n = static_cast<size_t>(h) * w;
	std::vector<double> dist(n, kInf);
	MinQueue queue;
	for (size_t i = 0; i < n; ++i)
		if (state[i] == BURNING)
		{
			dist[i] = 0.0;
			queue.push({0.0, static_cast<int>(i)});
		}
	std::vector<uint8_t> done(n, 0);
	while (!queue.empty())
	{
		const QueueItem top = queue.top();
		queue.pop();
		const int u = top.second;
		if (done[static_cast<size_t>(u)]) continue;
		done[static_cast<size_t>(u)] = 1;
		const uint8_t su = state[static_cast<size_t>(u)];
		if (!(su == UNBURNED || su == WET || su == BURNING)) continue;  // can_pass
		const int r = u / w, c = u % w;
		for (int k = 0; k < 8; ++k)
		{
			const int rr = r + kNbrDR[k], cc = c + kNbrDC[k];
			if (rr < 0 || rr >= h || cc < 0 || cc >= w) continue;
			const size_t v = static_cast<size_t>(rr) * w + cc;
			if (!(state[v] == UNBURNED || state[v] == WET)) continue;  // can_receive
			const double rate = static_cast<double>(ros[static_cast<size_t>(k) * n + v]);
			if (!(rate > 1e-6)) continue;
			const double dk = (k % 2 == 0 ? 1.0 : std::sqrt(2.0)) * kCellSizeM;
			const double nd = dist[static_cast<size_t>(u)] + (dk / rate + static_cast<double>(wetLeft[v]));
			if (nd > horizonMin) continue;  // scipy dijkstra(limit=horizon)
			if (nd < dist[v])
			{
				dist[v] = nd;
				queue.push({nd, static_cast<int>(v)});
			}
		}
	}
	std::vector<float> threat(n, 0.0f);
	for (size_t i = 0; i < n; ++i)
		threat[i] = std::isfinite(dist[i]) ? static_cast<float>(Clamp(1.0 - dist[i] / horizonMin, 0.0, 1.0)) : 0.0f;
	return threat;
}
}  // namespace wf
