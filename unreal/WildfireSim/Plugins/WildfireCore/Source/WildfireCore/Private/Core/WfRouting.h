// Ground routing for engine crews (port of src/units/pathing.py) and the threat map (port of
// src/env/threat.py). Both are Dijkstra shortest paths on the 8-neighbour grid.
//
// Router: truck speed factor per cell from land cover (0 = impassable), village cores blocked, steps
// steeper than max_grade blocked, no corner-cutting on diagonals, cost = metres / (factor × Tobler).
// Threat: earliest fire arrival time from every burning cell (edge time = d / ROS + wet time left),
// threat = clip(1 − minutes / horizon, 0, 1).
#pragma once

#include <cstdint>
#include <utility>
#include <vector>

#include "WfConfig.h"

namespace wf
{
double ToblerGrade(double grade);

class GroundRouter
{
public:
	GroundRouter() = default;
	GroundRouter(const std::vector<float>& elevation, const std::vector<uint8_t>& landcover, int rows, int cols,
	             const RoutingConfig& cfg);

	bool Valid() const { return rows_ > 0; }
	std::pair<int, int> CellOf(double x, double y) const;
	static std::pair<double, double> Center(int row, int col);
	double StepSpeed(std::pair<int, int> a, std::pair<int, int> b, double lengthM) const;
	std::pair<double, double> NearestPassable(double x, double y) const;
	double Factor(int row, int col) const { return factor_[static_cast<size_t>(row) * cols_ + col]; }

	// Quickest route; `blocked` (burning) cells cut their edges. Returns waypoints (cell centres after the
	// start cell, last = exact goal if reachable) and whether the goal is reached.
	std::vector<std::pair<double, double>> Route(std::pair<double, double> start, std::pair<double, double> goal,
	                                             const std::vector<uint8_t>* blocked, bool& reached) const;

private:
	struct Edge
	{
		int dst, sideA, sideB;
		double cost;
	};
	int rows_ = 0, cols_ = 0;
	double maxGrade_ = 0.35;
	std::vector<double> h_;
	std::vector<float> factor_;
	std::vector<std::vector<Edge>> adj_;  // outgoing edges per cell
};

// Channel 9: threat per cell (float32). `state` may be the belief map under partial observability.
std::vector<float> ThreatMap(const std::vector<uint8_t>& state, const std::vector<float>& ros,
                             const std::vector<float>& wetLeft, int h, int w, double horizonMin = 360.0);
}  // namespace wf
