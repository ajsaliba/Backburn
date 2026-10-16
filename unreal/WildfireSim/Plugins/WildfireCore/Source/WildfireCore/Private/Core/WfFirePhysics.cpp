#include "WfFirePhysics.h"

#include <algorithm>
#include <cmath>

#include "WfContract.h"
#include "WfMath.h"

namespace wf
{
// ================================================================ Rothermel (1972)
// Imperial units exactly as published (lb, ft, BTU, min); converted to m/min only at the end.
RothermelResult Rothermel(const FuelModelSpec& fuel, const std::array<double, 4>& moisture, const FireConfig& cfg,
                          double loadMultiplier)
{
	const double rhoP = cfg.particleDensity;  // oven-dry particle density, lb/ft³
	const double heat = cfg.heatContent;  // h, BTU/lb
	const double sT = cfg.totalMineral;
	const double sE = cfg.effectiveMineral;

	// Size classes: 0 = 1-h, 1 = 10-h, 2 = 100-h (dead), 3 = live.
	const std::array<double, 4> w0 = {fuel.load1h * kTonsPerAcreToLbPerFt2 * loadMultiplier,
	                                  fuel.load10h * kTonsPerAcreToLbPerFt2 * loadMultiplier,
	                                  fuel.load100h * kTonsPerAcreToLbPerFt2 * loadMultiplier,
	                                  fuel.loadLive * kTonsPerAcreToLbPerFt2 * loadMultiplier};
	const std::array<double, 4> sav = {fuel.sav1h, cfg.sav10h, cfg.sav100h, fuel.savLive};
	const std::array<bool, 4> isDead = {true, true, true, false};

	// Surface area per class and weighting factors (eqs. 53-57)
	std::array<double, 4> area{};
	double areaDead = 0, areaLive = 0;
	for (int i = 0; i < 4; ++i)
	{
		area[i] = w0[i] > 0 ? sav[i] * w0[i] / rhoP : 0.0;
		(isDead[i] ? areaDead : areaLive) += area[i];
	}
	const double areaTotal = areaDead + areaLive;
	std::array<double, 4> fij{};
	for (int i = 0; i < 4; ++i) fij[i] = isDead[i] ? area[i] / std::max(areaDead, 1e-12) : area[i] / std::max(areaLive, 1e-12);
	const double fDead = areaDead / areaTotal;
	const double fLive = areaLive / areaTotal;

	// Characteristic SAV (eq. 72)
	double sigmaDead = 0, sigmaLive = 0;
	for (int i = 0; i < 4; ++i) (isDead[i] ? sigmaDead : sigmaLive) += fij[i] * sav[i];
	const double sigma = fDead * sigmaDead + fLive * sigmaLive;

	// Packing ratio and optimum packing ratio (eqs. 40, 69, 37)
	const double rhoB = (w0[0] + w0[1] + w0[2] + w0[3]) / fuel.depthFt;
	const double beta = rhoB / rhoP;
	const double betaOp = 3.348 * std::pow(sigma, -0.8189);
	const double betaRatio = beta / betaOp;

	// Optimum reaction velocity (eqs. 68, 70, 38)
	const double sigma15 = std::pow(sigma, 1.5);
	const double gammaMax = sigma15 / (495.0 + 0.0594 * sigma15);
	const double aExp = 133.0 * std::pow(sigma, -0.7913);
	const double gamma = gammaMax * std::pow(betaRatio, aExp) * std::exp(aExp * (1.0 - betaRatio));

	// Net fuel load per category (eq. 24)
	double wnDead = 0, wnLive = 0;
	for (int i = 0; i < 4; ++i) (isDead[i] ? wnDead : wnLive) += fij[i] * w0[i] * (1.0 - sT);

	// Live moisture of extinction (Albini 1976 eqs. 88-89)
	const double mxDead = fuel.mxDead / 100.0;
	double mxLive = mxDead;
	if (areaLive > 0)
	{
		double deadFine = 0, liveFine = 0, deadFineMoist = 0;
		for (int i = 0; i < 4; ++i)
		{
			if (isDead[i])
			{
				const double df = w0[i] * std::exp(-138.0 / sav[i]);
				deadFine += df;
				deadFineMoist += df * moisture[i];
			}
			else
			{
				liveFine += w0[i] * std::exp(-500.0 / sav[i]);
			}
		}
		const double wRatio = deadFine / std::max(liveFine, 1e-12);
		const double mDeadFine = deadFineMoist / std::max(deadFine, 1e-12);
		mxLive = std::max(2.9 * wRatio * (1.0 - mDeadFine / mxDead) - 0.226, mxDead);
	}

	// Moisture damping (eq. 29)
	auto damping = [](double m, double mx) {
		const double r = std::min(m / mx, 1.0);
		return 1.0 - 2.59 * r + 5.11 * r * r - 3.52 * r * r * r;
	};
	double mDead = 0, mLive = 0;
	for (int i = 0; i < 4; ++i) (isDead[i] ? mDead : mLive) += fij[i] * moisture[i];
	const double etaMDead = damping(mDead, mxDead);
	const double etaMLive = areaLive > 0 ? damping(mLive, mxLive) : 0.0;

	// Mineral damping (eq. 30) and reaction intensity (eq. 27)
	const double etaS = std::min(0.174 * std::pow(sE, -0.19), 1.0);
	const double iR = gamma * heat * etaS * (wnDead * etaMDead + wnLive * etaMLive);

	// Propagating flux ratio (eq. 42)
	const double xi = std::exp((0.792 + 0.681 * std::sqrt(sigma)) * (beta + 0.1)) / (192.0 + 0.2595 * sigma);

	// Heat sink (eqs. 14, 12)
	double sinkDead = 0, sinkLive = 0;
	for (int i = 0; i < 4; ++i)
	{
		const double qIg = 250.0 + 1116.0 * moisture[i];
		const double eps = w0[i] > 0 ? std::exp(-138.0 / sav[i]) : 0.0;
		(isDead[i] ? sinkDead : sinkLive) += fij[i] * eps * qIg;
	}
	const double heatSink = rhoB * (fDead * sinkDead + fLive * sinkLive);
	const double r0 = iR * xi / heatSink;

	RothermelResult out;
	out.r0FtMin = std::max(r0, 0.0);
	out.reactionIntensity = iR;
	out.beta = beta;
	out.betaRatio = betaRatio;
	out.windC = 7.47 * std::exp(-0.133 * std::pow(sigma, 0.55));  // eqs. 47-51
	out.windB = 0.02526 * std::pow(sigma, 0.54);
	out.windE = 0.715 * std::exp(-3.59e-4 * sigma);
	out.slopeK = 5.275 * std::pow(beta, -0.3);
	return out;
}

double RosMPerMin(const RothermelResult& r, double midflameMps, double tanSlope)
{
	const double phiW =
	    midflameMps > 0 ? r.windC * std::pow(midflameMps * kMpsToFtPerMin, r.windB) * std::pow(r.betaRatio, -r.windE) : 0.0;
	const double phiS = r.slopeK * tanSlope * tanSlope;
	return r.r0FtMin * (1.0 + phiW + phiS) * kFtToM;
}

// ================================================================ moisture
bool InHours(double hour, const std::array<double, 2>& window)
{
	const double start = window[0], end = window[1];
	const double h = PyMod(hour, 24.0);
	return start < end ? (start <= h && h < end) : (h >= start || h < end);
}

int MoistureClassAt(int baseClass, double hour, const FireConfig& cfg)
{
	int shift = 0;
	if (InHours(hour, cfg.afternoonHours)) shift = -1;  // drier
	else if (InHours(hour, cfg.nightHours)) shift = +1;  // wetter
	const int last = static_cast<int>(cfg.moistureClasses.size()) - 1;
	return std::min(std::max(baseClass + shift, 0), last);
}

std::array<double, 4> MoistureFractions(int classIdx, const FireConfig& cfg)
{
	const MoistureClass& mc = cfg.moistureClasses[static_cast<size_t>(classIdx)];
	return {mc.dead[0] / 100.0, mc.dead[1] / 100.0, mc.dead[2] / 100.0, mc.live / 100.0};
}

// ================================================================ terrain
void SlopeAndUpslope(const std::vector<float>& elevation, int h, int w, double cellM, std::vector<float>& tanSlope,
                     std::vector<float>& upslopeDeg)
{
	tanSlope.assign(static_cast<size_t>(h) * w, 0.0f);
	upslopeDeg.assign(static_cast<size_t>(h) * w, 0.0f);
	auto z = [&](int r, int c) { return static_cast<double>(elevation[static_cast<size_t>(r) * w + c]); };
	for (int r = 0; r < h; ++r)
	{
		for (int c = 0; c < w; ++c)
		{
			// np.gradient: central differences inside, one-sided at the edges.
			double dzDrow, dzDcol;
			if (h < 2) dzDrow = 0;
			else if (r == 0) dzDrow = (z(1, c) - z(0, c)) / cellM;
			else if (r == h - 1) dzDrow = (z(h - 1, c) - z(h - 2, c)) / cellM;
			else dzDrow = (z(r + 1, c) - z(r - 1, c)) / (2.0 * cellM);
			if (w < 2) dzDcol = 0;
			else if (c == 0) dzDcol = (z(r, 1) - z(r, 0)) / cellM;
			else if (c == w - 1) dzDcol = (z(r, w - 1) - z(r, w - 2)) / cellM;
			else dzDcol = (z(r, c + 1) - z(r, c - 1)) / (2.0 * cellM);
			const double dzEast = dzDcol;
			const double dzNorth = -dzDrow;  // rows grow southward
			const size_t i = static_cast<size_t>(r) * w + c;
			tanSlope[i] = static_cast<float>(std::hypot(dzEast, dzNorth));
			upslopeDeg[i] = static_cast<float>(PyMod(std::atan2(dzEast, dzNorth) / kDegToRad, 360.0));
		}
	}
}

// ================================================================ ROS table
RosTable::RosTable(const FireConfig& fireCfg) : cfg(&fireCfg)
{
	const size_t nFuel = fireCfg.fuelModels.size();
	nMoist = static_cast<int>(fireCfg.moistureClasses.size());
	loadBins = fireCfg.loadMultipliers;
	nLoad = static_cast<int>(loadBins.size());
	r0.assign(nFuel * nMoist * nLoad, 0.0);
	for (size_t f = 0; f < nFuel; ++f)
	{
		const FuelModelSpec& fuel = fireCfg.fuelModels[f];
		fuelKeys.push_back(fuel.key);
		categories.push_back(fuel.category);
		for (int m = 0; m < nMoist; ++m)
		{
			const std::array<double, 4> moisture = MoistureFractions(m, fireCfg);
			for (int li = 0; li < nLoad; ++li)
				r0[(f * nMoist + m) * nLoad + li] = Rothermel(fuel, moisture, fireCfg, loadBins[li]).r0FtMin * kFtToM;
		}
		const RothermelResult base = Rothermel(fuel, MoistureFractions(0, fireCfg), fireCfg, 1.0);
		windC.push_back(base.windC);
		windB.push_back(base.windB);
		windE.push_back(base.windE);
		betaRatio.push_back(base.betaRatio);
		slopeK.push_back(base.slopeK);
		const auto wafIt = fireCfg.windAdjustment.find(fuel.key);
		waf.push_back(wafIt == fireCfg.windAdjustment.end() ? 0.4 : wafIt->second);
		const auto burnIt = fireCfg.burnMinutes.find(fuel.category);
		burnMinutes.push_back(static_cast<float>(burnIt == fireCfg.burnMinutes.end() ? 10.0 : burnIt->second));
		const bool eligible = std::find(fireCfg.crownCategories.begin(), fireCfg.crownCategories.end(), fuel.category) !=
		                      fireCfg.crownCategories.end();
		crownEligible.push_back(eligible ? 1 : 0);
	}
}

double RosTable::CrownRos(int moistureClass, double windSpeedMps) const
{
	int f = 0;
	for (size_t i = 0; i < fuelKeys.size(); ++i)
		if (fuelKeys[i] == cfg->crownReferenceFuel) f = static_cast<int>(i);
	int load1 = 0;  // argmin |bin − 1|
	for (int i = 1; i < nLoad; ++i)
		if (std::fabs(loadBins[i] - 1.0) < std::fabs(loadBins[load1] - 1.0)) load1 = i;
	const double wind20ft = windSpeedMps / cfg->crownWind10mTo20ft;
	const double midflame = cfg->crownMidflameFactor * wind20ft * kMpsToFtPerMin;
	const double phiW = windC[f] * std::pow(midflame, windB[f]) * std::pow(betaRatio[f], -windE[f]);
	return cfg->crownRosFactor * R0(f, moistureClass, load1) * (1.0 + phiW);
}

bool RosTable::CrownConditions(int moistureClass, double windSpeedMps) const
{
	int maxClass = 0;
	for (int i = 0; i < nMoist; ++i)
		if (cfg->moistureClasses[static_cast<size_t>(i)].name == cfg->crownMaxMoistureClass) maxClass = i;
	return cfg->crownEnabled && moistureClass <= maxClass && windSpeedMps >= cfg->crownMinWindMps;
}

// ================================================================ directional ROS
void DirectionalRos(const RosTable& table, const std::vector<int8_t>& fuel, const std::vector<float>& loadMult,
                    int moistureClass, double windSpeedMps, double windFromDeg, const std::vector<float>& tanSlope,
                    const std::vector<float>& upslopeDeg, std::vector<float>& ros, std::vector<uint8_t>& crown)
{
	const size_t n = fuel.size();
	const FireConfig& cfg = *table.cfg;
	ros.assign(8 * n, 0.0f);
	crown.assign(n, 0);
	const bool crownNow = table.CrownConditions(moistureClass, windSpeedMps);
	const double crownRos = crownNow ? table.CrownRos(moistureClass, windSpeedMps) : 0.0;
	// Wind blows TOWARDS wind_from + 180°.
	double windE = 0, windN = 0;
	BearingToVector(windFromDeg + 180.0, windE, windN);
	const double lbLo = table.loadBins.front(), lbHi = table.loadBins.back();
	const double cap = cfg.maxRosMMin;

	for (size_t i = 0; i < n; ++i)
	{
		if (fuel[i] < 0) continue;  // non-fuel: ROS 0 in every direction
		const int f = fuel[i];

		// R0: interpolate the table along the load-multiplier axis (np.searchsorted, side="left").
		const double lm = Clamp(static_cast<double>(loadMult[i]), lbLo, lbHi);
		int idx = static_cast<int>(std::lower_bound(table.loadBins.begin(), table.loadBins.end(), lm) - table.loadBins.begin()) - 1;
		idx = std::min(std::max(idx, 0), table.nLoad - 2);
		const double lo = table.loadBins[static_cast<size_t>(idx)], hi = table.loadBins[static_cast<size_t>(idx) + 1];
		const double wgt = (lm - lo) / (hi - lo);
		const double r0 = table.R0(f, moistureClass, idx) * (1 - wgt) + table.R0(f, moistureClass, idx + 1) * wgt;

		// Wind factor (eq. 47) — packing ratio scales with the load multiplier.
		const double betaRatio = table.betaRatio[f] * lm;
		const double midflame = windSpeedMps * table.waf[f] * kMpsToFtPerMin;
		const double phiW = table.windC[f] * std::pow(midflame, table.windB[f]) * std::pow(betaRatio, -table.windE[f]);
		// Slope factor (eq. 51), tan θ capped.
		const double tanCapped = std::min(static_cast<double>(tanSlope[i]), cfg.maxTanSlope);
		const double phiS = table.slopeK[f] * std::pow(lm, -0.3) * tanCapped * tanCapped;

		// Wind + slope as vectors (Python computes the slope vector in float32).
		const float upRad = upslopeDeg[i] * static_cast<float>(kDegToRad);
		const double slopeE = static_cast<double>(std::sin(upRad));
		const double slopeN = static_cast<double>(std::cos(upRad));
		const double vecE = phiW * windE + phiS * slopeE;
		const double vecN = phiW * windN + phiS * slopeN;
		const double phiEff = std::hypot(vecE, vecN);
		const double headBearing = std::atan2(vecE, vecN) / kDegToRad;
		double rHead = r0 * (1.0 + phiEff);

		// Effective wind speed → Anderson (1983) length-to-breadth → eccentricity.
		const double cTerm = table.windC[f] * std::pow(betaRatio, -table.windE[f]);
		const double uEffMph = std::pow(phiEff / cTerm, 1.0 / table.windB[f]) * kFtPerMinToMph;
		double lb = 0.936 * std::exp(0.2566 * uEffMph) + 0.461 * std::exp(-0.1548 * uEffMph) - 0.397;
		lb = Clamp(lb, 1.0, cfg.maxLengthToBreadth);
		const double ecc = std::sqrt(lb * lb - 1.0) / lb;

		// Crown-fire proxy: the head runs at least at the crown rate. Then cap the head before the ellipse.
		if (crownNow && table.crownEligible[static_cast<size_t>(f)])
		{
			crown[i] = 1;
			rHead = std::max(rHead, crownRos);
		}
		rHead = std::min(rHead, cap);

		for (int k = 0; k < 8; ++k)
		{
			const double theta = (kNbrBearing[k] - headBearing) * kDegToRad;
			double r = rHead * (1.0 - ecc) / (1.0 - ecc * std::cos(theta));
			r = std::min(r, cap);
			ros[static_cast<size_t>(k) * n + i] = static_cast<float>(r);
		}
	}
}
}  // namespace wf
