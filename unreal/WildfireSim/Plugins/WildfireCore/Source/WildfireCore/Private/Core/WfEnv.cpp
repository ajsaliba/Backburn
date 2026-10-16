#include "WfEnv.h"

#include <algorithm>
#include <cmath>

namespace wf
{
namespace
{
double RoundTo(double v, int decimals)
{
	const double scale = std::pow(10.0, decimals);
	return std::round(v * scale) / scale;
}

std::pair<double, double> XY(const Json& j) { return {j[0].AsDouble(), j[1].AsDouble()}; }

Json EventJson(const Event& e)
{
	Json j = Json::Object();
	j.Set("type", Json::Str(e.type));
	j.Set("x", Json::Number(e.x));
	j.Set("y", Json::Number(e.y));
	if (e.liters >= 0) j.Set("liters", Json::Number(e.liters));
	if (e.dir >= 0) j.Set("dir", Json::Number(e.dir));
	if (!e.unit.empty()) j.Set("unit", Json::Str(e.unit));
	return j;
}

template <typename T>
bool ReadLayer(const Json& layer, size_t n, std::vector<T>& out, const char* name, std::string& error)
{
	if (!layer.IsArray() || layer.size() != n)
	{
		error = std::string("map layer '") + name + "' missing or wrong size";
		return false;
	}
	out.resize(n);
	for (size_t i = 0; i < n; ++i) out[i] = static_cast<T>(layer[i].AsDouble());
	return true;
}
}  // namespace

// ================================================================ reset
bool WildfireEnv::Reset(const Json& setup, std::string& error)
{
	if (!cfg.FromJson(setup["config"], error)) return false;
	const Json& map = setup["map"];
	h = map["h"].AsInt(kMapCells);
	w = map["w"].AsInt(kMapCells);
	if (h != kMapCells || w != kMapCells)
	{
		error = "contract v1 needs a 128x128 window";
		return false;
	}
	const size_t n = static_cast<size_t>(h) * w;
	mapId = map["id"].AsString();
	if (!ReadLayer(map["elevation"], n, elevation, "elevation", error) || !ReadLayer(map["fuel"], n, fuel, "fuel", error) ||
	    !ReadLayer(map["landcover"], n, landcover, "landcover", error) || !ReadLayer(map["value"], n, value, "value", error) ||
	    !ReadLayer(map["load_mult"], n, loadMult, "load_mult", error))
		return false;

	fleet.clear();
	for (const std::string& name : cfg.fleet)
		fleet.push_back(name == "heli" ? UnitType::Heli : (name == "crew" ? UnitType::Crew : UnitType::Drone));

	rng_.Seed(static_cast<uint64_t>(setup["seed"].AsDouble(0)));
	table_ = std::make_unique<RosTable>(cfg.fire);
	for (int8_t f : fuel)
		if (f >= table_->NumFuels())
		{
			error = "fuel index outside configs/fire.yaml fuel_models";
			return false;
		}

	// Scenario
	const Json& sc = setup["scenario"];
	t = 0;
	windSpeed = sc["wind_speed_mps"].AsDouble();
	windFrom = sc["wind_from_deg"].AsDouble();
	moistureName = sc["moisture"].AsString();
	baseMoisture_ = cfg.MoistureIndex(moistureName);
	if (baseMoisture_ < 0)
	{
		error = "unknown moisture class " + moistureName;
		return false;
	}
	startHour = sc["start_hour"].AsDouble();
	hasShift_ = sc["wind_shift"].IsObject();
	if (hasShift_)
	{
		shiftT_ = sc["wind_shift"]["t_min"].AsInt();
		shiftFrom_ = sc["wind_shift"]["new_from_deg"].AsDouble();
		shiftSpeed_ = sc["wind_shift"].Has("new_speed_mps") ? sc["wind_shift"]["new_speed_mps"].AsDouble() : -1.0;
	}
	ignitions_.clear();
	ignitionTimes_.clear();
	for (const Json& ig : sc["ignitions"].items()) ignitions_.push_back({ig[0].AsInt(), ig[1].AsInt()});
	for (const Json& t0 : sc["ignition_times"].items()) ignitionTimes_.push_back(t0.AsInt());
	if (ignitionTimes_.size() != ignitions_.size()) ignitionTimes_.assign(ignitions_.size(), 0);
	if (ignitions_.empty())
	{
		error = "scenario has no ignition";
		return false;
	}

	// Static fire inputs per cell
	SlopeAndUpslope(elevation, h, w, kCellSizeM, tanSlope, upslope);
	fuelCategory.assign(n, "");
	std::vector<uint8_t> burnable(n), spotSource(n);
	std::vector<float> burnMinutes(n, 0.0f), extinguish(n, 0.0f);
	for (size_t i = 0; i < n; ++i)
	{
		burnable[i] = fuel[i] >= 0;
		if (fuel[i] < 0) continue;
		const std::string& cat = table_->categories[static_cast<size_t>(fuel[i])];
		fuelCategory[i] = cat;
		burnMinutes[i] = table_->burnMinutes[static_cast<size_t>(fuel[i])];
		spotSource[i] = std::find(cfg.fire.spotSourceCategories.begin(), cfg.fire.spotSourceCategories.end(), cat) !=
		                cfg.fire.spotSourceCategories.end();
		const auto it = cfg.fire.extinguishL.find(cat);
		if (it != cfg.fire.extinguishL.end()) extinguish[i] = static_cast<float>(it->second);
	}
	std::vector<float> rosFactor;
	if (setup["ros_factor"].IsArray() && !ReadLayer(setup["ros_factor"], n, rosFactor, "ros_factor", error)) return false;
	fire_ = std::make_unique<FireGrid>(h, w, burnable, burnMinutes, spotSource, extinguish, rosFactor, cfg.fire, &rng_);
	moistureClass = -1;
	UpdateConditions(true);
	for (size_t i = 0; i < ignitions_.size(); ++i)
		if (ignitionTimes_[i] <= 0) fire_->Ignite({ignitions_[i].first}, {ignitions_[i].second});

	// Logistics, resolved by Python (staging snapped to a drivable cell, helibase, station, dip sites, water points).
	const Json& lg = setup["logistics"];
	staging = XY(lg["staging"]);
	heliBase = XY(lg["heli_base"]);
	station = XY(lg["station"]);
	dipSites.clear();
	waterPoints.clear();
	for (const Json& p : lg["dip_sites"].items()) dipSites.push_back(XY(p));
	for (const Json& p : lg["water_points"].items()) waterPoints.push_back(XY(p));
	if (dipSites.empty() || waterPoints.empty())
	{
		error = "logistics needs at least one dip site and one water point";
		return false;
	}
	router_ = GroundRouter(elevation, landcover, h, w, cfg.crew.routing);

	// Units wait at their base until alarm + their own turnout (arrive_min per slot, from the scenario).
	units.clear();
	const Json& arrive = setup["units"]["arrive_min"];
	int counts[3] = {0, 0, 0};
	for (size_t slot = 0; slot < fleet.size(); ++slot)
	{
		const int typeIdx = static_cast<int>(fleet[slot]);
		const int index = ++counts[typeIdx];
		const double leave = arrive[slot].AsDouble(0);
		if (fleet[slot] == UnitType::Heli) units.push_back(std::make_unique<Helicopter>(static_cast<int>(slot), index, cfg.heli, leave, heliBase));
		else if (fleet[slot] == UnitType::Crew) units.push_back(std::make_unique<Crew>(static_cast<int>(slot), index, cfg.crew, leave, station));
		else units.push_back(std::make_unique<Drone>(static_cast<int>(slot), index, cfg.drone, leave, station));
	}

	// Bookkeeping
	valueLost = waterUsed = 0.0;
	crewsCaught = 0;
	terminalValueCounted_ = false;
	burningAtCutoffHa = valueAtRiskAtCutoff = 0.0;
	threat = ThreatMap(fire_->state, fire_->ros, fire_->wetLeft, h, w);
	// Static channels (observation.py static_channels).
	float eMin = elevation[0], eMax = elevation[0];
	for (float e : elevation)
	{
		eMin = std::min(eMin, e);
		eMax = std::max(eMax, e);
	}
	const float denom = static_cast<float>(std::max(static_cast<double>(eMax - eMin), 1.0));
	staticElev_.resize(n);
	staticSlope_.resize(n);
	staticValue_.resize(n);
	staticNonfuel_.resize(n);
	for (size_t i = 0; i < n; ++i)
	{
		staticElev_[i] = (elevation[i] - eMin) / denom;
		staticSlope_[i] = std::min(std::max(tanSlope[i], 0.0f), 1.0f);
		staticValue_[i] = static_cast<float>(static_cast<double>(std::log1p(value[i])) / std::log1p(100.0));
		staticNonfuel_[i] = fuel[i] < 0 ? 1.0f : 0.0f;
	}
	seenNow_.assign(n, 1);
	belief_ = fire_->state;
	Forecast();

	record_ = setup["record"].AsBool(false);
	policyName = setup["policy"].IsString() ? setup["policy"].AsString() : std::string("unknown");
	frames_.clear();
	lastFrames.clear();
	header_ = Json::Object();
	header_.Set("map_id", Json::Str(mapId));
	header_.Set("policy", Json::Str(policyName));
	header_.Set("seed", Json::Number(setup["seed"].AsDouble(0)));
	Json headerConfig = setup["header_config"].IsObject() ? setup["header_config"] : Json::Object();
	headerConfig.Set("simulator", Json::Str("unreal-core"));
	header_.Set("config", headerConfig);
	header_.Set("start_hour", Json::Number(startHour));
	prevRecorded_.resize(n);
	for (size_t i = 0; i < n; ++i) prevRecorded_[i] = fire_->state[i] == NONFUEL ? NONFUEL : UNBURNED;
	PushFrame({});
	return true;
}

// ================================================================ time & weather
double WildfireEnv::Hour() const { return PyMod(startHour + t / 60.0, 24.0); }

bool WildfireEnv::IsNight() const { return InHours(Hour(), cfg.heli.nightHours); }

bool WildfireEnv::UpdateConditions(bool force)
{
	// Recompute the ROS field when the moisture class (daily cycle) or the wind changed.
	bool windChanged = false;
	if (hasShift_ && t == shiftT_)
	{
		windFrom = shiftFrom_;
		if (shiftSpeed_ >= 0) windSpeed = shiftSpeed_;
		windChanged = true;
	}
	const int mClass = MoistureClassAt(baseMoisture_, Hour(), cfg.fire);
	if (force || windChanged || mClass != moistureClass)
	{
		moistureClass = mClass;
		std::vector<float> ros;
		std::vector<uint8_t> crown;
		DirectionalRos(*table_, fuel, loadMult, mClass, windSpeed, windFrom, tanSlope, upslope, ros, crown);
		fire_->SetConditions(ros, windSpeed, windFrom, crown);
	}
	return windChanged;
}

void WildfireEnv::Forecast()
{
	// Noisy 1-hour-ahead wind forecast (includes a scheduled shift).
	double from = windFrom, speed = windSpeed;
	if (hasShift_ && t < shiftT_ && shiftT_ <= t + 60)
	{
		from = shiftFrom_;
		if (shiftSpeed_ >= 0) speed = shiftSpeed_;
	}
	forecastSpeed_ = std::max(speed + rng_.Normal(0, cfg.forecastSpeedSigma), 0.0);
	forecastFrom_ = PyMod(from + rng_.Normal(0, cfg.forecastDirSigma), 360.0);
}

// ================================================================ step
StepOutput WildfireEnv::Step(const std::vector<int>& action)
{
	lastFrames.clear();
	const auto masks = ModeMasks();
	for (auto& unit : units)
	{
		const size_t s = static_cast<size_t>(unit->slot);
		const int sector = 2 * s < action.size() ? action[2 * s] : 0;
		int mode = 2 * s + 1 < action.size() ? action[2 * s + 1] : unit->DefaultMode();
		if (mode < 0 || mode >= NumModes(unit->type) || !masks[s][static_cast<size_t>(mode)])
			mode = unit->DefaultMode();  // baselines may send masked actions; fall back safely
		unit->SetOrder(((sector % kNumSectors) + kNumSectors) % kNumSectors, mode);
	}

	const double flightBefore = FlightMin();
	const double valueBefore = valueLost;
	const int caughtBefore = crewsCaught;
	StepOutput out;
	for (int i = 0; i < kDecisionEveryMin; ++i)
	{
		out.terminated = PhysicsMinute();
		if (out.terminated) break;
	}
	out.truncated = !out.terminated && t >= kEpisodeMaxMin;
	if (out.truncated)
	{
		// D10: still-burning cells at the cutoff are an evaluation metric, not part of the training reward.
		double cells = 0, risk = 0;
		for (size_t i = 0; i < fire_->state.size(); ++i)
			if (fire_->state[i] == BURNING)
			{
				cells += 1;
				risk += value[i];
			}
		burningAtCutoffHa = cells * kCellAreaHa;
		valueAtRiskAtCutoff = risk;
		if (cfg.reward.countBurningAtTruncation && !terminalValueCounted_)
		{
			valueLost += valueAtRiskAtCutoff;
			terminalValueCounted_ = true;
		}
	}
	threat = ThreatMap(KnownState(), fire_->ros, fire_->wetLeft, h, w);
	Forecast();

	// Reward (reward.py): outcomes only, everything in value units, one divisor.
	const RewardConfig& rc = cfg.reward;
	const double vNorm = rc.valueNorm;
	const double tValue = -(valueLost - valueBefore) / vNorm;
	const double tFlight = -rc.heliFlightMinCost * (FlightMin() - flightBefore) / vNorm;
	const double tCrew = -rc.crewCaughtPenalty * (crewsCaught - caughtBefore) / vNorm;
	const double tOut = out.terminated ? rc.fireOutBonus / vNorm : 0.0;
	out.reward = tValue + tFlight + tCrew + tOut;
	out.rewardTerms = Json::Object();
	out.rewardTerms.Set("value_lost", Json::Number(tValue));
	out.rewardTerms.Set("heli_flight_min", Json::Number(tFlight));
	out.rewardTerms.Set("crew_caught", Json::Number(tCrew));
	out.rewardTerms.Set("fire_out_bonus", Json::Number(tOut));
	return out;
}

WorldContext WildfireEnv::Context()
{
	WorldContext ctx;
	ctx.fire = fire_.get();
	ctx.tanSlope = &tanSlope;
	ctx.upslopeDeg = &upslope;
	ctx.fuelCategory = &fuelCategory;
	ctx.value = &value;
	ctx.threat = &threat;
	ctx.windSpeedMps = windSpeed;
	ctx.windFromDeg = windFrom;
	ctx.hour = Hour();
	ctx.tMin = t;
	ctx.staging = staging;
	ctx.heliBase = heliBase;
	ctx.dipSites = &dipSites;
	ctx.waterPoints = &waterPoints;
	ctx.rng = &rng_;
	ctx.router = &router_;
	return ctx;
}

bool WildfireEnv::PhysicsMinute()
{
	// One sim-minute: weather update → units act → fire spreads → crews safe? → frame.
	const bool windShifted = UpdateConditions(false);
	WorldContext ctx = Context();
	if (windShifted)
	{
		Event e;
		e.type = "wind_shift";
		e.x = e.y = kMapSizeM / 2;
		e.dir = windFrom;
		ctx.events.push_back(e);
	}
	const size_t n = fire_->state.size();
	std::vector<uint8_t> seen(n, 0);
	for (auto& unit : units)
	{
		unit->Tick(ctx, 1.0);
		if (unit->type == UnitType::Drone && unit->revealed.size() == n)
			for (size_t i = 0; i < n; ++i) seen[i] = seen[i] | unit->revealed[i];
	}
	const FireStepResult result = fire_->Step(1.0);
	for (int spot : result.spotCells)
	{
		Event e;
		e.type = "spot";
		e.x = (spot % w + 0.5) * kCellSizeM;
		e.y = (spot / w + 0.5) * kCellSizeM;
		ctx.events.push_back(e);
	}
	for (auto& unit : units)
		if (unit->type == UnitType::Crew && static_cast<Crew*>(unit.get())->CheckCaught(ctx)) ++crewsCaught;
	float lost = 0.0f;  // NumPy sums the float32 value layer in float32
	for (int i : result.newlyBurned) lost += value[static_cast<size_t>(i)];
	valueLost += static_cast<double>(lost);
	waterUsed += ctx.waterUsedL;
	t += 1;
	// A delayed ignition (second fire of a test scenario) is lit once t0 minutes have passed.
	for (size_t i = 0; i < ignitions_.size(); ++i)
	{
		if (ignitionTimes_[i] > 0 && t == ignitionTimes_[i])
		{
			fire_->Ignite({ignitions_[i].first}, {ignitions_[i].second});
			Event e;
			e.type = "ignite";
			e.x = (ignitions_[i].second + 0.5) * kCellSizeM;
			e.y = (ignitions_[i].first + 0.5) * kCellSizeM;
			ctx.events.push_back(e);
		}
	}
	UpdateBelief(seen);
	PushFrame(ctx.events);
	bool pending = false;
	for (int t0 : ignitionTimes_) pending = pending || t0 > t;
	return fire_->IsOut() && !pending;
}

void WildfireEnv::UpdateBelief(const std::vector<uint8_t>& seenByDrones)
{
	// v1: everything is seen. v2: only drone footprints + 3 cells around crews are seen this minute.
	const size_t n = fire_->state.size();
	if (!cfg.partialObservability)
	{
		seenNow_.assign(n, 1);
		return;
	}
	std::vector<uint8_t> seen = seenByDrones;
	for (const auto& unit : units)
	{
		if (unit->type != UnitType::Crew || !unit->Available(t)) continue;
		const int r = static_cast<int>(Clamp(FloorDiv(unit->y, kCellSizeM), 0, kMapCells - 1));
		const int c = static_cast<int>(Clamp(FloorDiv(unit->x, kCellSizeM), 0, kMapCells - 1));
		for (int rr = std::max(r - 3, 0); rr <= std::min(r + 3, h - 1); ++rr)
			for (int cc = std::max(c - 3, 0); cc <= std::min(c + 3, w - 1); ++cc) seen[static_cast<size_t>(rr) * w + cc] = 1;
	}
	for (size_t i = 0; i < n; ++i)
	{
		const uint8_t s = fire_->state[i];
		if (seen[i] || s == WET || s == FIREBREAK) belief_[i] = s;  // our own actions are always known
	}
	seenNow_ = seen;
}

// ================================================================ observation, masks, info
void WildfireEnv::Observation(std::vector<float>& grid, std::vector<float>& vec) const
{
	const size_t n = static_cast<size_t>(h) * w;
	grid.assign(static_cast<size_t>(kNumChannels) * n, 0.0f);
	auto ch = [&](int c, size_t i) -> float& { return grid[static_cast<size_t>(c) * n + i]; };
	const std::vector<uint8_t>& state = KnownState();
	const float wetDuration = static_cast<float>(cfg.fire.wetDurationMin);
	const float rosNorm = static_cast<float>(cfg.fire.rosNormMMin);
	for (size_t i = 0; i < n; ++i)
	{
		const uint8_t s = state[i];
		ch(CH_BURNING, i) = s == BURNING;
		ch(CH_BURNED, i) = s == BURNED;
		ch(CH_WET, i) = s == WET ? std::min(std::max(fire_->wetLeft[i] / wetDuration, 0.0f), 1.0f) : 0.0f;
		ch(CH_FIREBREAK, i) = s == FIREBREAK;
		if (s == UNBURNED || s == WET)
		{
			float maxRos = 0.0f;
			for (int k = 0; k < 8; ++k) maxRos = std::max(maxRos, fire_->ros[static_cast<size_t>(k) * n + i]);
			ch(CH_SPREAD_POTENTIAL, i) = std::min(std::max(maxRos / rosNorm, 0.0f), 1.0f);
		}
		ch(CH_NONFUEL, i) = staticNonfuel_[i];
		ch(CH_ELEVATION, i) = staticElev_[i];
		ch(CH_SLOPE, i) = staticSlope_[i];
		ch(CH_VALUE, i) = staticValue_[i];
		ch(CH_THREAT, i) = threat[i];
		ch(CH_SEEN, i) = seenNow_[i] ? 1.0f : 0.0f;
	}
	for (const auto& unit : units)
	{
		if (unit->type == UnitType::Drone && !static_cast<const Drone*>(unit.get())->Enabled()) continue;  // v1: masked, never drawn
		if (!OnMap(unit->x, unit->y) || unit->injured) continue;
		const int c = unit->type == UnitType::Heli ? CH_HELI_POS : (unit->type == UnitType::Crew ? CH_CREW_POS : CH_DRONE_POS);
		const auto rc = CellOf(unit->x, unit->y);
		ch(c, static_cast<size_t>(rc.first) * w + rc.second) = 1.0f;
	}

	// Status vector (contract VEC_GLOBAL_FIELDS + VEC_UNIT_FIELDS per slot).
	vec.clear();
	const double hour = Hour();
	const bool night = IsNight();
	const double angle = 2 * kPi * hour / 24.0;
	const double minToDark = night ? 0.0 : PyMod(cfg.heli.nightHours[0] - hour, 24.0) * 60.0;
	auto push = [&](double v) { vec.push_back(static_cast<float>(Clamp(v, -5.0, 5.0))); };
	push(std::sin(angle));
	push(std::cos(angle));
	push(night ? 1.0 : 0.0);
	push(std::min(minToDark / 720.0, 1.0));
	push(windSpeed / 15.0);
	push(std::sin(windFrom * kDegToRad));
	push(std::cos(windFrom * kDegToRad));
	push(forecastSpeed_ / 15.0);
	push(std::sin(forecastFrom_ * kDegToRad));
	push(std::cos(forecastFrom_ * kDegToRad));
	for (const char* m : kMoistureScenarios) push(moistureName == m ? 1.0 : 0.0);
	for (const auto& unit : units)
	{
		push(unit->Available(t) ? 1.0 : 0.0);
		push(Clamp(unit->x / kMapSizeM, -2.0, 3.0));
		push(Clamp(unit->y / kMapSizeM, -2.0, 3.0));
		for (int s = 0; s < kNumStatuses; ++s) push(static_cast<int>(unit->status) == s ? 1.0 : 0.0);
		push(unit->WaterFraction());
		push(unit->FuelFraction());
		push(unit->orderSector / static_cast<double>(kNumSectors - 1));
		push(unit->orderMode / static_cast<double>(NumModes(unit->type) - 1));
	}
}

std::vector<std::vector<uint8_t>> WildfireEnv::ModeMasks() const
{
	// Impossible actions are masked (§5.6): no helicopter work at night, caught crews only RETREAT,
	// disabled drones only RETURN.
	std::vector<std::vector<uint8_t>> masks;
	const bool night = IsNight();
	for (const auto& unit : units)
	{
		std::vector<uint8_t> m(static_cast<size_t>(NumModes(unit->type)), 1);
		if (unit->type == UnitType::Heli && night)
		{
			std::fill(m.begin(), m.end(), 0);
			m[HELI_HOLD] = 1;
		}
		else if (unit->type == UnitType::Crew && unit->injured)
		{
			std::fill(m.begin(), m.end(), 0);
			m[CREW_RETREAT] = 1;
		}
		else if (unit->type == UnitType::Drone && !cfg.drone.enabled)
		{
			std::fill(m.begin(), m.end(), 0);
			m[DRONE_RETURN] = 1;
		}
		masks.push_back(m);
	}
	return masks;
}

std::vector<uint8_t> WildfireEnv::ActionMask() const
{
	std::vector<uint8_t> flat;
	for (const auto& m : ModeMasks())
	{
		flat.insert(flat.end(), kNumSectors, 1);
		flat.insert(flat.end(), m.begin(), m.end());
	}
	return flat;
}

std::vector<int> WildfireEnv::ActionNvec() const
{
	std::vector<int> nvec;
	for (UnitType type : fleet)
	{
		nvec.push_back(kNumSectors);
		nvec.push_back(NumModes(type));
	}
	return nvec;
}

double WildfireEnv::FlightMin() const
{
	double total = 0;
	for (const auto& u : units)
		if (u->type == UnitType::Heli) total += u->airborneMin;
	return total;
}

double WildfireEnv::BurnedHa() const
{
	int affected = 0;
	for (uint8_t s : fire_->state) affected += (s == BURNING || s == BURNED);
	return affected * kCellAreaHa;
}

Json WildfireEnv::UnitJson(const Unit& u, bool withExtra) const
{
	Json j = Json::Object();
	j.Set("id", Json::Str(u.uid));
	j.Set("type", Json::Str(kUnitTypeNames[static_cast<size_t>(u.type)]));
	j.Set("x", Json::Number(RoundTo(u.x, 1)));
	j.Set("y", Json::Number(RoundTo(u.y, 1)));
	j.Set("status", Json::Str(kUnitStatusNames[static_cast<size_t>(u.status)]));
	j.Set("water", Json::Number(RoundTo(u.waterL, 1)));
	Json order = Json::Array();
	order.push_back(Json::Number(u.orderSector));
	order.push_back(Json::Str(ModeName(u.type, u.orderMode)));
	j.Set("order", order);
	if (withExtra)
	{
		j.Set("fuel", Json::Number(RoundTo(u.FuelFraction(), 3)));
		j.Set("available", Json::Bool(u.Available(t)));
	}
	return j;
}

Json WildfireEnv::Info(const Json& rewardTerms) const
{
	Json info = Json::Object();
	double crewMin = 0;
	for (const auto& u : units)
		if (u->type == UnitType::Crew) crewMin += u->busyMin;
	int crownCells = 0;
	for (uint8_t c : fire_->crown) crownCells += c;
	info.Set("burned_ha", Json::Number(BurnedHa()));
	info.Set("value_lost", Json::Number(valueLost));
	info.Set("water_used_L", Json::Number(waterUsed));
	info.Set("flight_min", Json::Number(FlightMin()));
	info.Set("crew_min", Json::Number(crewMin));
	info.Set("fire_out", Json::Bool(fire_->IsOut()));
	Json unitList = Json::Array();
	for (const auto& u : units) unitList.push_back(UnitJson(*u, true));
	info.Set("units", unitList);
	info.Set("crews_caught", Json::Number(crewsCaught));
	info.Set("burning_at_cutoff_ha", Json::Number(burningAtCutoffHa));
	info.Set("value_at_risk_at_cutoff", Json::Number(valueAtRiskAtCutoff));
	info.Set("crown_cells", Json::Number(crownCells));
	info.Set("sim_version", Json::Number(cfg.simVersion));
	info.Set("t_min", Json::Number(t));
	info.Set("reward_terms", rewardTerms.IsObject() ? rewardTerms : Json::Object());
	return info;
}

// ================================================================ frames & recording
void WildfireEnv::PushFrame(const std::vector<Event>& events)
{
	if (keepFrames)
	{
		MinuteFrame f;
		f.t = t;
		f.state = fire_->state;
		f.events = events;
		f.windSpeed = windSpeed;
		f.windFrom = windFrom;
		f.hour = Hour();
		f.burnedHa = BurnedHa();
		f.valueLost = valueLost;
		for (const auto& u : units)
			f.units.push_back({u->uid, u->type, u->x, u->y, u->waterL, u->status, u->orderSector, u->orderMode, u->Available(t)});
		lastFrames.push_back(std::move(f));
	}
	if (!record_) return;
	// §10.2 frame: only the cells that changed since the previous frame.
	Json fireDiff = Json::Array();
	for (size_t i = 0; i < fire_->state.size(); ++i)
	{
		if (fire_->state[i] == prevRecorded_[i]) continue;
		Json cell = Json::Array();
		cell.push_back(Json::Number(static_cast<double>(i)));
		cell.push_back(Json::Str(kCellStateNames[fire_->state[i]]));
		fireDiff.push_back(cell);
	}
	prevRecorded_ = fire_->state;
	Json unitList = Json::Array();
	for (const auto& u : units) unitList.push_back(UnitJson(*u, false));
	Json eventList = Json::Array();
	for (const Event& e : events) eventList.push_back(EventJson(e));
	Json wind = Json::Object();
	wind.Set("speed", Json::Number(RoundTo(windSpeed, 2)));
	wind.Set("dir", Json::Number(RoundTo(windFrom, 1)));
	Json metrics = Json::Object();
	metrics.Set("burned_ha", Json::Number(RoundTo(BurnedHa(), 2)));
	metrics.Set("value_lost", Json::Number(RoundTo(valueLost, 2)));
	metrics.Set("water_used_L", Json::Number(RoundTo(waterUsed, 1)));
	metrics.Set("flight_min", Json::Number(RoundTo(FlightMin(), 1)));
	metrics.Set("hour", Json::Number(RoundTo(Hour(), 3)));
	Json frame = Json::Object();
	frame.Set("t", Json::Number(t));
	frame.Set("fire", fireDiff);
	frame.Set("units", unitList);
	frame.Set("events", eventList);
	frame.Set("wind", wind);
	frame.Set("metrics", metrics);
	frames_.push_back(std::move(frame));
}

Json WildfireEnv::EpisodeJson() const
{
	Json ep = Json::Object();
	ep.Set("contract_version", Json::Number(kContractVersion));
	ep.Set("header", header_);
	Json frames = Json::Array();
	for (const Json& f : frames_) frames.push_back(f);
	ep.Set("frames", frames);
	return ep;
}
}  // namespace wf
