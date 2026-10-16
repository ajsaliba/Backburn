// FireGrid: the cellular fire-spread engine — line-for-line port of src/fire/spread.py (sim-v1).
//
// Per physics minute, in adaptive sub-steps (Courant ≤ max_courant):
//   1. Deterministic arrival-time accumulator: each UNBURNED cell keeps one progress value per incoming
//      direction k; a burning neighbour advances its own front by ROS_k·dt/d_k; the cell ignites when the
//      first front reaches 1 ("lead" = overshoot carried into the next sub-step).
//   2. Burn-out: flaming time over AND nothing left to push into AND no WET neighbour (or the safety cap).
//   3. Spotting (random, strong wind only) from flaming shrub/forest/village cells, 2–5 cells downwind.
//   4. WET cells dry out and become UNBURNED again.
// Storage mirrors NumPy's dtypes (float32 grids, float64 arithmetic) so results match Python.
#pragma once

#include <cstdint>
#include <vector>

#include "WfConfig.h"
#include "WfMath.h"

namespace wf
{
struct FireStepResult
{
	std::vector<int> newlyBurning;  // flat indices that ignited this minute (ascending)
	std::vector<int> newlyBurned;  // flat indices that finished burning (ascending)
	std::vector<int> spotCells;  // flat indices ignited by embers
};

class FireGrid
{
public:
	// `rosFactor` = per-cell lognormal ROS noise; empty → drawn from `rng` with fire.spread.ros_noise_sigma.
	FireGrid(int h, int w, const std::vector<uint8_t>& burnable, const std::vector<float>& burnMinutes,
	         const std::vector<uint8_t>& spotSource, const std::vector<float>& extinguishL,
	         const std::vector<float>& rosFactor, const FireConfig& cfg, Rng* rng);

	// New directional ROS field (after a wind or moisture change): × per-cell noise, re-capped.
	void SetConditions(const std::vector<float>& ros, double windSpeedMps, double windFromDeg, const std::vector<uint8_t>& crown);

	std::vector<int> Ignite(const std::vector<int>& rows, const std::vector<int>& cols);
	// litres < 0 means "enough water" (Python litres=None).
	bool ApplyWater(int row, int col, double litres = -1.0);
	bool MakeFirebreak(int row, int col);

	FireStepResult Step(double dtMin = 1.0);
	int NumSubsteps(double dtMin) const;
	bool IsOut() const;
	int BurningCount() const;

	int h, w;
	std::vector<uint8_t> state;
	std::vector<float> burnMinutes, burnAge, wetLeft, extinguishL, waterApplied, lead, rosFactor;
	std::vector<float> edgeProgress;  // [8][h*w]
	std::vector<float> ros;  // [8][h*w]
	std::vector<uint8_t> spotSource, crown;
	double windSpeedMps = 0, windFromDeg = 0;

private:
	struct Box
	{
		int r0, r1, c0, c1;
		bool valid;
	};
	Box FireBox(int margin) const;
	void SpreadSubstep(const Box& box, double dt);
	std::vector<int> Spotting(double dtMin);
	void UpdateWet(double dtMin);
	void ResetProgress(size_t cell);

	const FireConfig* cfg_;
	Rng* rng_;
};
}  // namespace wf
