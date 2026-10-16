#include "WfFireGrid.h"

#include <algorithm>
#include <cmath>

#include "WfContract.h"

namespace wf
{
namespace
{
// Distance to each of the 8 neighbours in metres (30 m or 42.4 m), float64 like Python's _DIST_M.
double NeighbourDistM(int k) { return (k % 2 == 0 ? 1.0 : std::sqrt(2.0)) * kCellSizeM; }
}  // namespace

FireGrid::FireGrid(int hIn, int wIn, const std::vector<uint8_t>& burnable, const std::vector<float>& burnMinutesIn,
                   const std::vector<uint8_t>& spotSourceIn, const std::vector<float>& extinguishLIn,
                   const std::vector<float>& rosFactorIn, const FireConfig& cfg, Rng* rng)
    : h(hIn), w(wIn), cfg_(&cfg), rng_(rng)
{
	const size_t n = static_cast<size_t>(h) * w;
	state.resize(n);
	for (size_t i = 0; i < n; ++i) state[i] = burnable[i] ? UNBURNED : NONFUEL;
	burnMinutes = burnMinutesIn;
	spotSource = spotSourceIn;
	extinguishL = extinguishLIn.empty() ? std::vector<float>(n, 0.0f) : extinguishLIn;
	burnAge.assign(n, 0.0f);
	wetLeft.assign(n, 0.0f);
	waterApplied.assign(n, 0.0f);
	lead.assign(n, 0.0f);
	edgeProgress.assign(8 * n, 0.0f);
	ros.assign(8 * n, 0.0f);
	crown.assign(n, 0);
	if (!rosFactorIn.empty())
	{
		rosFactor = rosFactorIn;  // exported by Python (exact parity with its seeded draw)
	}
	else if (cfg.rosNoiseSigma > 0 && rng != nullptr)
	{
		rosFactor.resize(n);
		for (size_t i = 0; i < n; ++i) rosFactor[i] = static_cast<float>(std::exp(cfg.rosNoiseSigma * rng->StandardNormal()));
	}
	else
	{
		rosFactor.assign(n, 1.0f);
	}
}

void FireGrid::SetConditions(const std::vector<float>& rosIn, double windSpeed, double windFrom,
                             const std::vector<uint8_t>& crownIn)
{
	const float cap = static_cast<float>(cfg_->maxRosMMin);
	const size_t n = state.size();
	for (int k = 0; k < 8; ++k)
		for (size_t i = 0; i < n; ++i)
		{
			const size_t j = static_cast<size_t>(k) * n + i;
			ros[j] = std::min(rosIn[j] * rosFactor[i], cap);  // float32 × float32, like NumPy
		}
	crown = crownIn.empty() ? std::vector<uint8_t>(n, 0) : crownIn;
	windSpeedMps = windSpeed;
	windFromDeg = windFrom;
}

void FireGrid::ResetProgress(size_t cell)
{
	const size_t n = state.size();
	for (int k = 0; k < 8; ++k) edgeProgress[static_cast<size_t>(k) * n + cell] = 0.0f;
}

std::vector<int> FireGrid::Ignite(const std::vector<int>& rows, const std::vector<int>& cols)
{
	// Like NumPy: decide which cells are UNBURNED first, then assign (duplicates are kept).
	std::vector<int> lit;
	std::vector<size_t> cells;
	for (size_t i = 0; i < rows.size(); ++i)
	{
		const size_t c = static_cast<size_t>(rows[i]) * w + cols[i];
		if (state[c] == UNBURNED) cells.push_back(c);
	}
	for (size_t c : cells)
	{
		state[c] = BURNING;
		burnAge[c] = 0.0f;
		waterApplied[c] = 0.0f;
		ResetProgress(c);
		lead[c] = 0.0f;
		lit.push_back(static_cast<int>(c));
	}
	return lit;
}

bool FireGrid::ApplyWater(int row, int col, double litres)
{
	const size_t c = static_cast<size_t>(row) * w + col;
	const uint8_t s = state[c];
	const float wetMin = static_cast<float>(cfg_->wetDurationMin);
	if (s == BURNING)
	{
		if (!cfg_->extinguishBurning) return false;
		// D4 effective water: the cell goes out once it has received its extinguish_L.
		waterApplied[c] = litres < 0 ? static_cast<float>(kInf) : static_cast<float>(waterApplied[c] + litres);
		if (waterApplied[c] < extinguishL[c]) return false;  // not enough yet; the water is remembered
	}
	if (s == UNBURNED || s == WET || s == BURNING)
	{
		waterApplied[c] = 0.0f;
		state[c] = WET;
		wetLeft[c] = std::max(wetLeft[c], wetMin);
		burnAge[c] = 0.0f;
		ResetProgress(c);  // the front starts over once the cell dries
		return true;
	}
	return false;
}

bool FireGrid::MakeFirebreak(int row, int col)
{
	const size_t c = static_cast<size_t>(row) * w + col;
	if (state[c] == UNBURNED || state[c] == WET)
	{
		state[c] = FIREBREAK;
		wetLeft[c] = 0.0f;
		ResetProgress(c);
		return true;
	}
	return false;
}

bool FireGrid::IsOut() const { return std::find(state.begin(), state.end(), static_cast<uint8_t>(BURNING)) == state.end(); }

int FireGrid::BurningCount() const { return static_cast<int>(std::count(state.begin(), state.end(), static_cast<uint8_t>(BURNING))); }

FireGrid::Box FireGrid::FireBox(int margin) const
{
	int rMin = h, rMax = -1, cMin = w, cMax = -1;
	for (int r = 0; r < h; ++r)
		for (int c = 0; c < w; ++c)
			if (state[static_cast<size_t>(r) * w + c] == BURNING)
			{
				rMin = std::min(rMin, r);
				rMax = std::max(rMax, r);
				cMin = std::min(cMin, c);
				cMax = std::max(cMax, c);
			}
	if (rMax < 0) return {0, 0, 0, 0, false};
	return {std::max(rMin - margin, 0), std::min(rMax + margin + 1, h), std::max(cMin - margin, 0), std::min(cMax + margin + 1, w), true};
}

FireStepResult FireGrid::Step(double dtMin)
{
	const std::vector<uint8_t> before = state;
	FireStepResult result;
	if (FireBox(1).valid)
	{
		const int nSub = NumSubsteps(dtMin);
		for (int i = 0; i < nSub; ++i)
		{
			const Box box = FireBox(1);
			if (!box.valid) break;
			SpreadSubstep(box, dtMin / nSub);
		}
		result.spotCells = Spotting(dtMin);
	}
	UpdateWet(dtMin);
	for (size_t i = 0; i < state.size(); ++i)
	{
		if (state[i] == BURNING && before[i] != BURNING) result.newlyBurning.push_back(static_cast<int>(i));
		if (state[i] == BURNED && before[i] != BURNED) result.newlyBurned.push_back(static_cast<int>(i));
	}
	return result;
}

int FireGrid::NumSubsteps(double dtMin) const
{
	// The fastest ROS within active_radius cells of a burning cell may move ≤ max_courant cells per sub-step.
	const int radius = cfg_->activeRadiusCells;
	const Box box = FireBox(radius);
	if (!box.valid) return 1;
	const size_t n = state.size();
	float maxRos = 0.0f;
	const int bh = box.r1 - box.r0, bw = box.c1 - box.c0;
	std::vector<uint8_t> active(static_cast<size_t>(bh) * bw, 0);
	for (int r = box.r0; r < box.r1; ++r)
		for (int c = box.c0; c < box.c1; ++c)
		{
			if (state[static_cast<size_t>(r) * w + c] != BURNING) continue;
			for (int rr = std::max(r - radius, box.r0); rr <= std::min(r + radius, box.r1 - 1); ++rr)
				for (int cc = std::max(c - radius, box.c0); cc <= std::min(c + radius, box.c1 - 1); ++cc)
					active[static_cast<size_t>(rr - box.r0) * bw + (cc - box.c0)] = 1;
		}
	for (int r = box.r0; r < box.r1; ++r)
		for (int c = box.c0; c < box.c1; ++c)
		{
			if (!active[static_cast<size_t>(r - box.r0) * bw + (c - box.c0)]) continue;
			const size_t i = static_cast<size_t>(r) * w + c;
			for (int k = 0; k < 8; ++k) maxRos = std::max(maxRos, ros[static_cast<size_t>(k) * n + i]);
		}
	const int nSub = static_cast<int>(std::ceil(static_cast<double>(maxRos) * dtMin / (cfg_->maxCourant * kCellSizeM)));
	return std::min(std::max(nSub, 1), cfg_->maxSubsteps);
}

void FireGrid::SpreadSubstep(const Box& box, double dt)
{
	const size_t n = state.size();
	const int bh = box.r1 - box.r0, bw = box.c1 - box.c0;
	const int pw = bw + 2;  // padded width (1-cell border of "not burning")
	auto pidx = [pw](int i, int j) { return static_cast<size_t>(i + 1) * pw + (j + 1); };
	auto gidx = [&](int i, int j) { return static_cast<size_t>(box.r0 + i) * w + (box.c0 + j); };

	// Snapshot of the box: which cells burn at the start of the sub-step, and their head start.
	std::vector<uint8_t> srcBurning(static_cast<size_t>(bh + 2) * pw, 0);
	std::vector<float> srcLead(static_cast<size_t>(bh + 2) * pw, 0.0f);
	for (int i = 0; i < bh; ++i)
		for (int j = 0; j < bw; ++j)
		{
			const size_t g = gidx(i, j);
			srcBurning[pidx(i, j)] = state[g] == BURNING;
			srcLead[pidx(i, j)] = lead[g];
		}

	std::vector<uint8_t> waitingSrc(static_cast<size_t>(bh + 2) * pw, 0);
	struct NewFire
	{
		size_t cell;
		float lead;
	};
	std::vector<NewFire> newFire;
	const float dtF = static_cast<float>(dt);

	// Targets: UNBURNED cells touching a burning cell (the thin front ring), row-major like np.nonzero.
	for (int i = 0; i < bh; ++i)
	{
		for (int j = 0; j < bw; ++j)
		{
			const size_t g = gidx(i, j);
			if (state[g] != UNBURNED) continue;
			bool nearFire = false;
			for (int di = -1; di <= 1 && !nearFire; ++di)
				for (int dj = -1; dj <= 1; ++dj)
					if (srcBurning[pidx(i + di, j + dj)])
					{
						nearFire = true;
						break;
					}
			if (!nearFire) continue;

			double overshoot = -1.0;  // earliest front wins
			for (int k = 0; k < 8; ++k)
			{
				// A source at (i − dr_k, j − dc_k) spreads in direction k into this target.
				const int si = i - kNbrDR[k], sj = j - kNbrDC[k];
				const size_t ek = static_cast<size_t>(k) * n + g;
				const double rate = static_cast<double>(ros[ek]) / NeighbourDistM(k);  // progress per minute
				const bool pushed = srcBurning[pidx(si, sj)] && rate > 0;
				if (!pushed) continue;
				// NumPy: (old + rate * (dt + lead_src)).astype(float32), with dt + lead in float32.
				const float s = dtF + srcLead[pidx(si, sj)];
				const float progress = static_cast<float>(static_cast<double>(edgeProgress[ek]) + rate * static_cast<double>(s));
				edgeProgress[ek] = progress;
				if (progress >= 1.0f)
				{
					const double late = static_cast<double>(progress - 1.0f) / std::max(rate, 1e-9);  // minutes since arrival
					overshoot = std::max(overshoot, late);
				}
				else
				{
					waitingSrc[pidx(si, sj)] = 1;  // this source still pushes into an unburned cell
				}
			}
			const float overshootF = static_cast<float>(overshoot);
			if (overshootF >= 0.0f) newFire.push_back({g, std::min(overshootF, dtF)});  // head start ≤ one sub-step
		}
	}

	// Wet cells keep a neighbour smouldering if that neighbour could spread into them once they dry (ROS > 0).
	std::vector<uint8_t> wetSrc(static_cast<size_t>(bh + 2) * pw, 0);
	for (int i = 0; i < bh; ++i)
		for (int j = 0; j < bw; ++j)
		{
			const size_t g = gidx(i, j);
			if (state[g] != WET) continue;
			for (int k = 0; k < 8; ++k)
				if (ros[static_cast<size_t>(k) * n + g] > 0) wetSrc[pidx(i - kNbrDR[k], j - kNbrDC[k])] = 1;
		}

	// Burn-out of the cells that were burning at the start of the sub-step.
	const float maxEdge = static_cast<float>(cfg_->maxEdgeBurnMin);
	for (int i = 0; i < bh; ++i)
		for (int j = 0; j < bw; ++j)
		{
			if (!srcBurning[pidx(i, j)]) continue;
			const size_t g = gidx(i, j);
			lead[g] = 0.0f;  // a source's head start is used once
			burnAge[g] += dtF;
			const bool flamingOver = burnAge[g] >= burnMinutes[g];
			const bool capped = burnAge[g] >= burnMinutes[g] + maxEdge;
			const bool keepsBurning = waitingSrc[pidx(i, j)] || wetSrc[pidx(i, j)];
			if (flamingOver && (!keepsBurning || capped)) state[g] = BURNED;
		}
	for (const NewFire& nf : newFire)
	{
		state[nf.cell] = BURNING;
		burnAge[nf.cell] = nf.lead;
		lead[nf.cell] = nf.lead;
		ResetProgress(nf.cell);
	}
}

std::vector<int> FireGrid::Spotting(double dtMin)
{
	const FireConfig& c = *cfg_;
	if (!c.spottingEnabled || windSpeedMps < c.spotWindThreshold || rng_ == nullptr) return {};
	const double strength = (windSpeedMps - c.spotWindThreshold) / (c.spotMaxWind - c.spotWindThreshold);
	const double p = std::min(strength, 1.0) * c.spotProbAtMax * dtMin;
	// Embers only from cells still in their flaming time (D17); crown cells throw more.
	std::vector<int> rows, cols;
	for (int r = 0; r < h; ++r)
		for (int col = 0; col < w; ++col)
		{
			const size_t i = static_cast<size_t>(r) * w + col;
			if (state[i] != BURNING || !spotSource[i] || !(burnAge[i] < burnMinutes[i])) continue;
			const double pCell = crown[i] ? p * c.crownSpotMultiplier : p;
			if (rng_->Random() < pCell)
			{
				rows.push_back(r);
				cols.push_back(col);
			}
		}
	if (rows.empty()) return {};
	double east = 0, north = 0;
	BearingToVector(windFromDeg + 180.0, east, north);  // downwind unit vector
	std::vector<int> tr, tc;
	for (size_t i = 0; i < rows.size(); ++i)
	{
		const double dist = static_cast<double>(rng_->Integers(c.spotMinCells, c.spotMaxCells + 1));
		const double lateral = rng_->Normal(0.0, c.spotLateralSigma);
		// Downwind displacement plus sideways scatter (perpendicular = (north, −east)).
		const int r = static_cast<int>(RoundHalfEven(rows[i] - dist * north - lateral * (-east)));
		const int col = static_cast<int>(RoundHalfEven(cols[i] + dist * east + lateral * north));
		if (r >= 0 && r < h && col >= 0 && col < w)
		{
			tr.push_back(r);
			tc.push_back(col);
		}
	}
	return Ignite(tr, tc);
}

void FireGrid::UpdateWet(double dtMin)
{
	const float dtF = static_cast<float>(dtMin);
	for (size_t i = 0; i < state.size(); ++i)
	{
		if (state[i] != WET) continue;
		wetLeft[i] -= dtF;
		if (wetLeft[i] <= 0)
		{
			state[i] = UNBURNED;
			wetLeft[i] = 0.0f;
		}
	}
}
}  // namespace wf
