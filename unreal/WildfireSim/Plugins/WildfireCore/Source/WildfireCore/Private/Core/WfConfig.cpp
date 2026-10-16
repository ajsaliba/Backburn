#include "WfConfig.h"

namespace wf
{
namespace
{
std::array<double, 2> Pair(const Json& j, std::array<double, 2> fallback)
{
	if (!j.IsArray() || j.size() < 2) return fallback;
	return {j[0].AsDouble(), j[1].AsDouble()};
}

std::vector<std::string> Strings(const Json& j)
{
	std::vector<std::string> out;
	for (const Json& v : j.items()) out.push_back(v.AsString());
	return out;
}

std::map<std::string, double> NumberMap(const Json& j)
{
	std::map<std::string, double> out;
	for (const auto& kv : j.members()) out[kv.first] = kv.second.AsDouble();
	return out;
}

double Num(const Json& obj, const char* key, double fallback) { return obj[key].AsDouble(fallback); }
}  // namespace

bool SimConfig::FromJson(const Json& cfg, std::string& error)
{
	for (const char* section : {"fire", "units", "reward", "scenario"})
	{
		if (!cfg[section].IsObject())
		{
			error = std::string("config section missing: ") + section;
			return false;
		}
	}
	const Json& f = cfg["fire"];
	fire.fuelModels.clear();
	for (const auto& kv : f["fuel_models"].members())
	{
		const Json& s = kv.second;
		FuelModelSpec m;
		m.key = kv.first;
		m.category = s["category"].AsString();
		m.load1h = Num(s, "load_1h", 0);
		m.load10h = Num(s, "load_10h", 0);
		m.load100h = Num(s, "load_100h", 0);
		m.loadLive = Num(s, "load_live", 0);
		m.sav1h = Num(s, "sav_1h", 0);
		m.savLive = Num(s, "sav_live", 1500);
		m.depthFt = Num(s, "depth_ft", 1);
		m.mxDead = Num(s, "mx_dead", 25);
		fire.fuelModels.push_back(m);
	}
	const Json& r = f["rothermel"];
	fire.particleDensity = Num(r, "particle_density_lb_ft3", 32.0);
	fire.heatContent = Num(r, "heat_content_btu_lb", 8000.0);
	fire.totalMineral = Num(r, "total_mineral", 0.0555);
	fire.effectiveMineral = Num(r, "effective_mineral", 0.010);
	fire.sav10h = Num(r, "sav_10h", 109);
	fire.sav100h = Num(r, "sav_100h", 30);
	fire.maxLengthToBreadth = Num(r, "max_length_to_breadth", 8.0);
	fire.loadMultipliers = f["load_multipliers"].AsDoubles();
	fire.windAdjustment = NumberMap(f["wind_adjustment"]);
	fire.burnMinutes = NumberMap(f["burn_minutes"]);
	fire.moistureClasses.clear();
	for (const Json& c : f["moisture_classes"].items())
	{
		MoistureClass mc;
		mc.name = c["name"].AsString();
		for (size_t i = 0; i < 3; ++i) mc.dead[i] = c["dead"][i].AsDouble();
		mc.live = c["live"].AsDouble();
		fire.moistureClasses.push_back(mc);
	}
	fire.afternoonHours = Pair(f["daily_cycle"]["afternoon_hours"], {12, 18});
	fire.nightHours = Pair(f["daily_cycle"]["night_hours"], {20, 6});
	const Json& sp = f["spread"];
	fire.maxCourant = Num(sp, "max_courant", 1.0);
	fire.maxSubsteps = sp["max_substeps"].AsInt(4);
	fire.activeRadiusCells = sp["active_radius_cells"].AsInt(2);
	fire.maxEdgeBurnMin = Num(sp, "max_edge_burn_min", 360);
	fire.rosNormMMin = Num(sp, "ros_norm_m_min", 30);
	fire.rosNoiseSigma = Num(sp, "ros_noise_sigma", 0.0);
	fire.maxTanSlope = Num(f["caps"], "max_tan_slope", 1.0);
	fire.maxRosMMin = Num(f["caps"], "max_ros_m_min", 120.0);
	const Json& cr = f["crown"];
	fire.crownEnabled = cr["enabled"].AsBool(true);
	fire.crownCategories = Strings(cr["categories"]);
	fire.crownMaxMoistureClass = cr["max_moisture_class"].AsString();
	fire.crownMinWindMps = Num(cr, "min_wind_mps", 7.0);
	fire.crownReferenceFuel = cr["reference_fuel"].AsString();
	fire.crownRosFactor = Num(cr, "ros_factor", 3.34);
	fire.crownMidflameFactor = Num(cr, "midflame_factor", 0.4);
	fire.crownWind10mTo20ft = Num(cr, "wind_10m_to_20ft", 1.15);
	fire.crownSpotMultiplier = Num(cr, "spot_multiplier", 2.0);
	const Json& wet = f["wet"];
	fire.wetDurationMin = Num(wet, "duration_min", 30);
	fire.extinguishBurning = wet["extinguish_burning"].AsBool(true);
	fire.extinguishL = NumberMap(wet["extinguish_L"]);
	const Json& spot = f["spotting"];
	fire.spottingEnabled = spot["enabled"].AsBool(true);
	fire.spotWindThreshold = Num(spot, "wind_threshold_mps", 6.0);
	fire.spotProbAtMax = Num(spot, "prob_per_min_at_max", 0.004);
	fire.spotMaxWind = Num(spot, "max_wind_mps", 12.0);
	fire.spotMinCells = spot["min_cells"].AsInt(2);
	fire.spotMaxCells = spot["max_cells"].AsInt(5);
	fire.spotLateralSigma = Num(spot, "lateral_sigma_cells", 0.7);
	fire.spotSourceCategories = Strings(spot["source_categories"]);

	const Json& u = cfg["units"];
	fleet = Strings(u["fleet"]);
	const Json& h = u["helicopter"];
	heli.bucketL = Num(h, "bucket_L", 700);
	heli.fillMin = Num(h, "fill_min", 1.5);
	heli.speedKmPerMin = Num(h, "speed_km_per_min", 2.0);
	heli.dropMin = Num(h, "drop_min", 0.5);
	heli.coverageLPerM2 = Num(h, "coverage_L_per_m2", 1.0);
	heli.aimErrorSigmaM = Num(h, "aim_error_sigma_m", 12.0);
	heli.driftMPerMps = Num(h, "drift_m_per_mps", 3.0);
	heli.enduranceMin = Num(h, "endurance_min", 120);
	heli.refuelMin = Num(h, "refuel_min", 20);
	heli.fuelReserveMin = Num(h, "fuel_reserve_min", 10);
	heli.nightHours = Pair(h["night_hours"], {18, 6});
	heli.deliveryEfficiency = Num(h, "delivery_efficiency", 0.5);
	const Json& c = u["crew"];
	crew.tankL = Num(c, "tank_L", 1500);
	crew.waterPerCellL = Num(c, "water_per_cell_L", 200);
	crew.sprayCellsPerMin = c["spray_cells_per_min"].AsInt(1);
	crew.deliveryEfficiency = Num(c, "delivery_efficiency", 1.0);
	crew.hoseReachCells = c["hose_reach_cells"].AsInt(3);
	crew.fillMin = Num(c, "fill_min", 10);
	crew.walkSpeedKmh = Num(c, "walk_speed_kmh", 3.0);
	crew.driveSpeedKmh = Num(c, "drive_speed_kmh", 15.0);
	crew.safetyRadiusCells = c["safety_radius_cells"].AsInt(2);
	crew.retreatClearanceCells = c["retreat_clearance_cells"].AsInt(5);
	crew.escapeDirections = c["escape_directions"].AsInt(16);
	crew.lineRateMPerMin = NumberMap(c["line_rate_m_per_min"]);
	crew.maxWalkCells = c["max_walk_cells"].AsInt(6);
	crew.routing.maxGrade = Num(c["routing"], "max_grade", 0.35);
	crew.routing.villageCoreNeighbours = c["routing"]["village_core_neighbours"].AsInt(8);
	crew.routing.speedFactor = NumberMap(c["routing"]["speed_factor"]);
	const Json& d = u["drone"];
	drone.speedMps = Num(d, "speed_mps", 10.0);
	drone.footprintCells = d["footprint_cells"].AsInt(7);
	drone.enduranceMin = Num(d, "endurance_min", 30);
	drone.swapMin = Num(d, "swap_min", 10);
	drone.enabled = d["enabled"].AsBool(false);

	const Json& rw = cfg["reward"];
	reward.valueNorm = Num(rw, "value_norm", 1000.0);
	reward.heliFlightMinCost = Num(rw, "heli_flight_min_cost", 1.0);
	reward.crewCaughtPenalty = Num(rw, "crew_caught_penalty", 5000.0);
	reward.fireOutBonus = Num(rw, "fire_out_bonus", 500.0);
	reward.countBurningAtTruncation = rw["count_burning_at_truncation"].AsBool(false);

	const Json& sc = cfg["scenario"];
	forecastSpeedSigma = Num(sc["wind"]["forecast_noise"], "speed_sigma_mps", 1.0);
	forecastDirSigma = Num(sc["wind"]["forecast_noise"], "dir_sigma_deg", 15.0);
	partialObservability = sc["partial_observability"].AsBool(false);
	simVersion = cfg["sim"]["sim_version"].AsInt(1);

	if (fire.fuelModels.empty() || fire.moistureClasses.empty() || fire.loadMultipliers.size() < 2)
	{
		error = "fire config incomplete (fuel_models, moisture_classes, load_multipliers)";
		return false;
	}
	if (FuelIndex(fire.crownReferenceFuel) < 0)
	{
		error = "crown.reference_fuel not in fuel_models";
		return false;
	}
	return true;
}

int SimConfig::FuelIndex(const std::string& key) const
{
	for (size_t i = 0; i < fire.fuelModels.size(); ++i)
		if (fire.fuelModels[i].key == key) return static_cast<int>(i);
	return -1;
}

int SimConfig::MoistureIndex(const std::string& name) const
{
	for (size_t i = 0; i < fire.moistureClasses.size(); ++i)
		if (fire.moistureClasses[i].name == name) return static_cast<int>(i);
	return -1;
}
}  // namespace wf
