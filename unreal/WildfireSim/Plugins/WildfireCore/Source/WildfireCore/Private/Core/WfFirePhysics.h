// Fire physics: Rothermel (1972) rate of spread, the precomputed ROS table, directional (elliptical)
// spread towards the 8 neighbours with the crown-fire proxy, the moisture daily cycle and terrain.
//
// Line-for-line port of src/fire/rothermel.py, ros_field.py, moisture.py and terrain.py — same equations,
// same order, same caps. Read docs/how-fire-works.md for the physics; docs/how-unreal-works.md for the port.
#pragma once

#include <array>
#include <cstdint>
#include <string>
#include <vector>

#include "WfConfig.h"

namespace wf
{
constexpr double kFtToM = 0.3048;
constexpr double kTonsPerAcreToLbPerFt2 = 2000.0 / 43560.0;
constexpr double kMpsToFtPerMin = 196.850394;
constexpr double kFtPerMinToMph = 1.0 / 88.0;

// ---------------------------------------------------------------- Rothermel (1972)
struct RothermelResult
{
	double r0FtMin = 0;  // no-wind, no-slope ROS
	double reactionIntensity = 0;  // BTU/ft²/min
	double beta = 0, betaRatio = 0;
	double windC = 0, windB = 0, windE = 0;  // phi_w = C · U^B · (beta/beta_op)^-E
	double slopeK = 0;  // phi_s = slope_k · tan²
};

// One fuel model + moisture fractions (1h, 10h, 100h, live) + load multiplier → R0 and coefficients.
RothermelResult Rothermel(const FuelModelSpec& fuel, const std::array<double, 4>& moisture, const FireConfig& cfg,
                          double loadMultiplier);

// Head-fire ROS (m/min) with wind and slope in the same direction — for tests (FM10 ≈ 7.9 ch/h check).
double RosMPerMin(const RothermelResult& r, double midflameMps, double tanSlope);

// ---------------------------------------------------------------- moisture (daily cycle)
bool InHours(double hour, const std::array<double, 2>& window);
int MoistureClassAt(int baseClass, double hour, const FireConfig& cfg);
std::array<double, 4> MoistureFractions(int classIdx, const FireConfig& cfg);

// ---------------------------------------------------------------- terrain
// tan(steepest slope) and compass bearing pointing uphill per cell (np.gradient convention).
void SlopeAndUpslope(const std::vector<float>& elevation, int h, int w, double cellM, std::vector<float>& tanSlope,
                     std::vector<float>& upslopeDeg);

// ---------------------------------------------------------------- ROS table
class RosTable
{
public:
	explicit RosTable(const FireConfig& cfg);

	int NumFuels() const { return static_cast<int>(categories.size()); }
	double R0(int fuel, int moist, int load) const { return r0[(static_cast<size_t>(fuel) * nMoist + moist) * nLoad + load]; }
	double CrownRos(int moistureClass, double windSpeedMps) const;
	bool CrownConditions(int moistureClass, double windSpeedMps) const;

	std::vector<std::string> fuelKeys, categories;
	std::vector<double> loadBins;
	std::vector<double> r0;  // [fuel][moisture][load] m/min
	std::vector<double> windC, windB, windE, betaRatio, slopeK, waf;
	std::vector<float> burnMinutes;  // by fuel
	std::vector<uint8_t> crownEligible;  // by fuel
	int nMoist = 0, nLoad = 0;
	const FireConfig* cfg = nullptr;
};

// ROS (m/min) towards each of the 8 neighbour directions: ros[k * H*W + cell] (float32 like Python).
// `fuel` = fuel index per cell (−1 = non-fuel). Also fills the crown-proxy mask per cell.
void DirectionalRos(const RosTable& table, const std::vector<int8_t>& fuel, const std::vector<float>& loadMult,
                    int moistureClass, double windSpeedMps, double windFromDeg, const std::vector<float>& tanSlope,
                    const std::vector<float>& upslopeDeg, std::vector<float>& ros, std::vector<uint8_t>& crown);
}  // namespace wf
