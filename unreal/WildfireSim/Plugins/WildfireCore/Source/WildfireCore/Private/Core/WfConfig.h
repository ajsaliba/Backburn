// SimConfig: typed view of configs/{fire,units,reward,scenario}.yaml.
//
// The C++ simulator never reads YAML and never hard-codes a tunable number: Python loads the YAML with
// src/config.py and sends the resulting dictionary as JSON (in every episode setup). That keeps
// configs/*.yaml the single source of truth for both simulators.
#pragma once

#include <array>
#include <map>
#include <string>
#include <vector>

#include "WfJson.h"

namespace wf
{
struct FuelModelSpec
{
	std::string key;  // "FM10"
	std::string category;  // grass | shrub | forest | village
	double load1h = 0, load10h = 0, load100h = 0, loadLive = 0;  // US tons / acre
	double sav1h = 0, savLive = 0;  // 1/ft
	double depthFt = 0;
	double mxDead = 0;  // percent
};

struct MoistureClass
{
	std::string name;
	std::array<double, 3> dead{};  // 1h, 10h, 100h percent
	double live = 0;  // percent
};

struct FireConfig
{
	std::vector<FuelModelSpec> fuelModels;  // order = fuel index used by the maps
	// Rothermel constants
	double particleDensity = 32.0, heatContent = 8000.0, totalMineral = 0.0555, effectiveMineral = 0.010;
	double sav10h = 109, sav100h = 30, maxLengthToBreadth = 8.0;
	std::vector<double> loadMultipliers;
	std::map<std::string, double> windAdjustment;  // by fuel key
	std::map<std::string, double> burnMinutes;  // by category
	std::vector<MoistureClass> moistureClasses;
	std::array<double, 2> afternoonHours{12, 18}, nightHours{20, 6};
	// spread
	double maxCourant = 1.0;
	int maxSubsteps = 4;
	int activeRadiusCells = 2;
	double maxEdgeBurnMin = 360;
	double rosNormMMin = 30;
	double rosNoiseSigma = 0.15;
	// caps
	double maxTanSlope = 1.0, maxRosMMin = 120.0;
	// crown proxy
	bool crownEnabled = true;
	std::vector<std::string> crownCategories;
	std::string crownMaxMoistureClass = "very_dry";
	double crownMinWindMps = 7.0;
	std::string crownReferenceFuel = "FM10";
	double crownRosFactor = 3.34, crownMidflameFactor = 0.4, crownWind10mTo20ft = 1.15, crownSpotMultiplier = 2.0;
	// wet
	double wetDurationMin = 30;
	bool extinguishBurning = true;
	std::map<std::string, double> extinguishL;  // by category
	// spotting
	bool spottingEnabled = true;
	double spotWindThreshold = 6.0, spotProbAtMax = 0.004, spotMaxWind = 12.0;
	int spotMinCells = 2, spotMaxCells = 5;
	double spotLateralSigma = 0.7;
	std::vector<std::string> spotSourceCategories;
};

struct HeliConfig
{
	double bucketL = 700, fillMin = 1.5, speedKmPerMin = 2.0, dropMin = 0.5, coverageLPerM2 = 1.0;
	double aimErrorSigmaM = 12.0, driftMPerMps = 3.0, enduranceMin = 120, refuelMin = 20, fuelReserveMin = 10;
	std::array<double, 2> nightHours{18, 6};
	double deliveryEfficiency = 0.5;
};

struct RoutingConfig
{
	double maxGrade = 0.35;
	int villageCoreNeighbours = 8;
	std::map<std::string, double> speedFactor;  // by WorldCover name
};

struct CrewConfig
{
	double tankL = 1500, waterPerCellL = 200;
	int sprayCellsPerMin = 1;
	double deliveryEfficiency = 1.0;
	int hoseReachCells = 3;
	double fillMin = 10, walkSpeedKmh = 3.0, driveSpeedKmh = 15.0;
	int safetyRadiusCells = 2, retreatClearanceCells = 5, escapeDirections = 16;
	std::map<std::string, double> lineRateMPerMin;  // by category
	int maxWalkCells = 6;
	RoutingConfig routing;
};

struct DroneConfig
{
	double speedMps = 10.0;
	int footprintCells = 7;
	double enduranceMin = 30, swapMin = 10;
	bool enabled = false;
};

struct RewardConfig
{
	double valueNorm = 1000.0, heliFlightMinCost = 1.0, crewCaughtPenalty = 5000.0, fireOutBonus = 500.0;
	bool countBurningAtTruncation = false;
};

struct SimConfig
{
	FireConfig fire;
	HeliConfig heli;
	CrewConfig crew;
	DroneConfig drone;
	RewardConfig reward;
	std::vector<std::string> fleet;  // "heli" | "crew" | "drone" per slot
	double forecastSpeedSigma = 1.0, forecastDirSigma = 15.0;
	bool partialObservability = false;
	int simVersion = 1;

	// Build from the JSON of src/config.py load_config(). Returns false + error if a section is missing.
	bool FromJson(const Json& cfg, std::string& error);

	int FuelIndex(const std::string& key) const;
	int MoistureIndex(const std::string& name) const;
};
}  // namespace wf
