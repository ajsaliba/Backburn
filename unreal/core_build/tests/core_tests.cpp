// C++ self-tests of the simulation core (the code Unreal compiles). Run:
//   wf_core_tests <config.json>        (config = src/config.py load_config() dumped as JSON)
// tests/test_ue_core.py writes that file and runs this program, so `pytest` covers it.
//
// Checks mirror PROJECT.md §15 / tests/test_rothermel.py / tests/test_fire_sanity.py on the C++ side:
// Anderson (1982) spread rates, moisture of extinction, daily moisture cycle, symmetric no-wind spread,
// downwind spread, firebreaks stop a fire, water delays it, deterministic RNG.
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "WfConfig.h"
#include "WfContract.h"
#include "WfFireGrid.h"
#include "WfFirePhysics.h"
#include "WfJson.h"
#include "WfMath.h"

namespace
{
int g_failures = 0;
int g_checks = 0;

void Expect(bool ok, const std::string& what)
{
	++g_checks;
	if (!ok)
	{
		++g_failures;
		std::printf("FAIL: %s\n", what.c_str());
	}
}

std::string ReadFile(const char* path)
{
	std::ifstream in(path, std::ios::binary);
	std::stringstream ss;
	ss << in.rdbuf();
	return ss.str();
}

// Uniform map of one fuel model, flat, for spread checks.
wf::FireGrid MakeGrid(const wf::SimConfig& cfg, const wf::RosTable& table, const std::string& fuelKey, int n, int moisture,
                      double windSpeed, double windFrom, wf::Rng* rng)
{
	const int f = cfg.FuelIndex(fuelKey);
	const size_t cells = static_cast<size_t>(n) * n;
	std::vector<uint8_t> burnable(cells, 1), spot(cells, 0);
	std::vector<float> burn(cells, table.burnMinutes[static_cast<size_t>(f)]), ext(cells, 700.0f), noNoise(cells, 1.0f);
	wf::FireGrid grid(n, n, burnable, burn, spot, ext, noNoise, cfg.fire, rng);
	std::vector<int8_t> fuel(cells, static_cast<int8_t>(f));
	std::vector<float> load(cells, 1.0f), tan(cells, 0.0f), up(cells, 0.0f), ros;
	std::vector<uint8_t> crown;
	wf::DirectionalRos(table, fuel, load, moisture, windSpeed, windFrom, tan, up, ros, crown);
	grid.SetConditions(ros, windSpeed, windFrom, crown);
	return grid;
}

void Extent(const wf::FireGrid& g, int& north, int& south, int& west, int& east, int centre)
{
	north = south = west = east = 0;
	for (int r = 0; r < g.h; ++r)
		for (int c = 0; c < g.w; ++c)
		{
			const uint8_t s = g.state[static_cast<size_t>(r) * g.w + c];
			if (s != wf::BURNING && s != wf::BURNED) continue;
			north = std::max(north, centre - r);
			south = std::max(south, r - centre);
			west = std::max(west, centre - c);
			east = std::max(east, c - centre);
		}
}
}  // namespace

int main(int argc, char** argv)
{
	if (argc < 2)
	{
		std::printf("usage: wf_core_tests <config.json>\n");
		return 2;
	}
	wf::Json cfgJson;
	std::string error;
	if (!wf::Json::Parse(ReadFile(argv[1]), cfgJson, error))
	{
		std::printf("bad config JSON: %s\n", error.c_str());
		return 2;
	}
	wf::SimConfig cfg;
	if (!cfg.FromJson(cfgJson, error))
	{
		std::printf("config error: %s\n", error.c_str());
		return 2;
	}

	// ---- JSON round trip
	{
		wf::Json j;
		Expect(wf::Json::Parse(R"({"a":[1,2.5,-3e-2],"b":"x\"y","c":null,"d":true})", j, error), "json parse");
		Expect(j.Dump() == R"({"a":[1,2.5,-0.03],"b":"x\"y","c":null,"d":true})", "json dump round trip: " + j.Dump());
	}

	// ---- Rothermel vs Anderson (1982) at 8 % dead / 100 % live moisture, 5 mi/h midflame, flat (±15 %)
	const struct
	{
		const char* key;
		double chPerH;
	} anderson[] = {{"FM1", 78}, {"FM2", 35}, {"FM4", 75}, {"FM6", 32}, {"FM8", 1.6}, {"FM9", 7.5}, {"FM10", 7.9}};
	for (const auto& ref : anderson)
	{
		const int f = cfg.FuelIndex(ref.key);
		if (f < 0) continue;
		const wf::RothermelResult r = wf::Rothermel(cfg.fire.fuelModels[static_cast<size_t>(f)], {0.08, 0.08, 0.08, 1.0}, cfg.fire, 1.0);
		const double chPerH = wf::RosMPerMin(r, 5 * 0.44704, 0.0) / 20.1168 * 60.0;
		char msg[128];
		std::snprintf(msg, sizeof(msg), "%s ROS %.2f ch/h vs Anderson %.1f", ref.key, chPerH, ref.chPerH);
		Expect(std::fabs(chPerH / ref.chPerH - 1.0) <= 0.15, msg);
	}
	{
		const int f = cfg.FuelIndex("FM1");
		const auto& fm1 = cfg.fire.fuelModels[static_cast<size_t>(f)];
		double prev = 1e9;
		for (double m : {0.03, 0.06, 0.09})
		{
			const double r0 = wf::Rothermel(fm1, {m, m, m, 1.0}, cfg.fire, 1.0).r0FtMin;
			Expect(r0 < prev && r0 > 0, "FM1 R0 decreases with moisture");
			prev = r0;
		}
		Expect(wf::Rothermel(fm1, {0.12, 0.12, 0.12, 1.0}, cfg.fire, 1.0).r0FtMin < 1e-9, "FM1 extinct at 12 %");
	}

	// ---- moisture daily cycle
	const int dry = cfg.MoistureIndex("dry");
	Expect(wf::MoistureClassAt(dry, 15.0, cfg.fire) == dry - 1, "afternoon one class drier");
	Expect(wf::MoistureClassAt(dry, 2.0, cfg.fire) == dry + 1, "night one class wetter");
	Expect(wf::MoistureClassAt(dry, 9.0, cfg.fire) == dry, "morning unchanged");

	wf::RosTable table(cfg.fire);
	// ---- table monotonic: drier classes never spread slower
	for (int f = 0; f < table.NumFuels(); ++f)
		for (int m = 0; m + 1 < table.nMoist; ++m)
			Expect(table.R0(f, m + 1, 2) <= table.R0(f, m, 2) + 1e-9, "R0 non-increasing dry → wet");

	// ---- no wind, flat: symmetric spread (octagon), deterministic accumulator
	{
		const int n = 61, c = 30;
		wf::FireGrid g = MakeGrid(cfg, table, "FM1", n, dry, 0.0, 0.0, nullptr);
		g.Ignite({c}, {c});
		for (int t = 0; t < 30; ++t) g.Step(1.0);
		int north, south, west, east;
		Extent(g, north, south, west, east, c);
		Expect(north == south && west == east && north == west && north > 0, "no-wind fire symmetric");
	}
	// ---- west wind (from 270°) → spreads east much faster than west
	{
		const int n = 81, c = 40;
		wf::FireGrid g = MakeGrid(cfg, table, "FM1", n, dry, 6.0, 270.0, nullptr);
		g.Ignite({c}, {c});
		for (int t = 0; t < 20; ++t) g.Step(1.0);
		int north, south, west, east;
		Extent(g, north, south, west, east, c);
		Expect(east > 3 * std::max(west, 1), "west wind drives the head east");
		Expect(std::abs(north - south) <= 1, "flanks symmetric under a west wind");
	}
	// ---- a firebreak line stops the fire (spotting off: rng = nullptr)
	{
		const int n = 41, c = 20;
		wf::FireGrid g = MakeGrid(cfg, table, "FM1", n, dry, 6.0, 270.0, nullptr);
		for (int r = 0; r < n; ++r) g.MakeFirebreak(r, c + 5);
		g.Ignite({c}, {c});
		for (int t = 0; t < 120; ++t) g.Step(1.0);
		bool beyond = false;
		for (int r = 0; r < n; ++r)
			for (int col = c + 6; col < n; ++col) beyond = beyond || g.state[static_cast<size_t>(r) * n + col] != wf::UNBURNED;
		Expect(!beyond, "firebreak line holds without spotting");
		const uint8_t atLine = g.state[static_cast<size_t>(c) * n + c + 4];
		Expect(atLine == wf::BURNING || atLine == wf::BURNED, "the head reached the line");
	}
	// ---- water delays (does not stop) a fire: a wet cell ahead ignites later than without water
	{
		const int n = 41, c = 20;
		auto arrival = [&](bool wet) {
			wf::FireGrid g = MakeGrid(cfg, table, "FM1", n, dry, 6.0, 270.0, nullptr);
			g.Ignite({c}, {c});
			if (wet) g.ApplyWater(c, c + 3, 1e9);
			for (int t = 1; t <= 200; ++t)
			{
				g.Step(1.0);
				if (g.state[static_cast<size_t>(c) * n + c + 3] == wf::BURNING || g.state[static_cast<size_t>(c) * n + c + 3] == wf::BURNED) return t;
			}
			return 999;
		};
		const int dryT = arrival(false), wetT = arrival(true);
		Expect(wetT > dryT && wetT < 999, "water delays the front (" + std::to_string(dryT) + " → " + std::to_string(wetT) + " min)");
	}
	// ---- RNG: same seed → same numbers; normal ≈ N(0, 1)
	{
		wf::Rng a(42), b(42);
		bool same = true;
		double sum = 0, sum2 = 0;
		for (int i = 0; i < 20000; ++i)
		{
			const double x = a.StandardNormal();
			same = same && x == b.StandardNormal();
			sum += x;
			sum2 += x * x;
		}
		Expect(same, "rng deterministic");
		Expect(std::fabs(sum / 20000) < 0.03 && std::fabs(sum2 / 20000 - 1.0) < 0.05, "normal mean 0, variance 1");
		int hits[4] = {0, 0, 0, 0};
		for (int i = 0; i < 40000; ++i) ++hits[a.Integers(2, 6) - 2];
		for (int k : hits) Expect(k > 9000 && k < 11000, "integers uniform over [2, 6)");
	}

	std::printf("%d checks, %d failures\n", g_checks, g_failures);
	return g_failures == 0 ? 0 : 1;
}
