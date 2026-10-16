// WildfireEnv in C++ — port of the step loop of src/env/wildfire_env.py (+ observation.py, reward.py,
// recorder.py). One Step(action) = one decision = 5 physics minutes:
//
//   orders → for each minute: weather → units.Tick → fire.Step → crews caught? → metrics → frame
//          → threat map → forecast → reward → observation → masks
//
// What is NOT here: tile loading, scenario sampling and map variation. Python keeps doing those
// (src/env/scenario.py, frozen test/val sets) and sends the finished episode as an "episode setup"
// JSON (src/ue_bridge/setup.py): the 128×128 window layers, the scenario, the resolved bases / dip sites /
// water points and the per-cell ROS noise. So both simulators start every episode from identical inputs.
#pragma once

#include <memory>
#include <string>
#include <vector>

#include "WfConfig.h"
#include "WfContract.h"
#include "WfFireGrid.h"
#include "WfFirePhysics.h"
#include "WfJson.h"
#include "WfMath.h"
#include "WfRouting.h"
#include "WfUnits.h"

namespace wf
{
struct UnitSnapshot
{
	std::string uid;
	UnitType type;
	double x, y, water;
	UnitStatus status;
	int sector, mode;
	bool available;
};

// What happened in one physics minute — the Unreal viewer animates these.
struct MinuteFrame
{
	int t = 0;
	std::vector<uint8_t> state;
	std::vector<UnitSnapshot> units;
	std::vector<Event> events;
	double windSpeed = 0, windFrom = 0, hour = 0;
	double burnedHa = 0, valueLost = 0;
};

struct StepOutput
{
	double reward = 0;
	bool terminated = false, truncated = false;
	Json rewardTerms;
};

class WildfireEnv
{
public:
	WildfireEnv() = default;

	// Start an episode from a setup JSON (see src/ue_bridge/setup.py for the format).
	bool Reset(const Json& setup, std::string& error);
	StepOutput Step(const std::vector<int>& action);

	// Observation: grid float32[14 × 128 × 128] (channel-major) and vec float32[13 + 12·slots].
	void Observation(std::vector<float>& grid, std::vector<float>& vec) const;
	std::vector<std::vector<uint8_t>> ModeMasks() const;
	std::vector<uint8_t> ActionMask() const;  // flat, MaskablePPO format
	std::vector<int> ActionNvec() const;
	Json Info(const Json& rewardTerms) const;
	Json EpisodeJson() const;  // the §10.2 episode file (frames recorded if setup["record"])

	bool Ready() const { return fire_ != nullptr; }
	double Hour() const;
	bool IsNight() const;

	// ---- read-only state for viewers and tests
	SimConfig cfg;
	int h = kMapCells, w = kMapCells;
	std::string mapId, policyName;
	std::vector<float> elevation, value, loadMult, tanSlope, upslope, threat;
	std::vector<int8_t> fuel;
	std::vector<uint8_t> landcover;
	std::vector<std::string> fuelCategory;
	std::unique_ptr<FireGrid> fire_;
	std::vector<std::unique_ptr<Unit>> units;
	std::vector<UnitType> fleet;
	int t = 0;
	double windSpeed = 0, windFrom = 0;
	int moistureClass = -1;
	std::string moistureName;
	double startHour = 0;
	std::pair<double, double> staging, heliBase, station;
	std::vector<std::pair<double, double>> dipSites, waterPoints;
	double valueLost = 0, waterUsed = 0;
	int crewsCaught = 0;
	double burningAtCutoffHa = 0, valueAtRiskAtCutoff = 0;
	std::vector<MinuteFrame> lastFrames;  // minutes simulated by the last Reset/Step
	bool keepFrames = true;

private:
	bool UpdateConditions(bool force);
	void Forecast();
	bool PhysicsMinute();
	WorldContext Context();
	void UpdateBelief(const std::vector<uint8_t>& seenByDrones);
	const std::vector<uint8_t>& KnownState() const { return cfg.partialObservability ? belief_ : fire_->state; }
	double FlightMin() const;
	double BurnedHa() const;
	void PushFrame(const std::vector<Event>& events);
	Json UnitJson(const Unit& u, bool withExtra) const;

	std::unique_ptr<RosTable> table_;
	GroundRouter router_;
	Rng rng_;
	int baseMoisture_ = 0;
	bool hasShift_ = false;
	int shiftT_ = 0;
	double shiftFrom_ = 0, shiftSpeed_ = -1;
	std::vector<std::pair<int, int>> ignitions_;
	std::vector<int> ignitionTimes_;
	double forecastSpeed_ = 0, forecastFrom_ = 0;
	std::vector<uint8_t> belief_, seenNow_;
	bool terminalValueCounted_ = false;
	std::vector<float> staticElev_, staticSlope_, staticValue_, staticNonfuel_;

	// recorder
	bool record_ = false;
	Json header_;
	std::vector<Json> frames_;
	std::vector<uint8_t> prevRecorded_;
};
}  // namespace wf
