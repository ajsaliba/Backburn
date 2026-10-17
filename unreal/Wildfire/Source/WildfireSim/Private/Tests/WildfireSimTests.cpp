// Simulator sanity tests (PROJECT.md §15) + Rothermel validation, as Unreal automation tests.
// Run: Session Frontend > Automation > "Wildfire", or headless:
//   UnrealEditor-Cmd.exe Wildfire.uproject -ExecCmds="Automation RunTests Wildfire; Quit" -unattended -nullrhi -nosplash
// They use the built-in default numbers (FWildfireConfig()), not Project Settings, so a tuning change
// in the editor cannot silently make a test pass or fail.

#include "Commanders/WildfireCommanders.h"
#include "Env/WildfireSimulation.h"
#include "Fire/FireGrid.h"
#include "Fire/Rothermel.h"
#include "Misc/AutomationTest.h"
#include "Units/WildfireUnits.h"

#if WITH_DEV_AUTOMATION_TESTS

namespace
{
	constexpr EAutomationTestFlags TestFlags = EAutomationTestFlags_ApplicationContextMask | EAutomationTestFlags::ProductFilter;
	constexpr int32 CoverTree = 10;
	constexpr int32 CoverShrub = 20;
	constexpr int32 CoverGrass = 30;
	constexpr int32 CoverBuilt = 50;
	constexpr int32 CoverBare = 60;
	constexpr int32 CoverWater = 80;

	/** A small fire world for physics tests: terrain + grid sharing one config. */
	struct FTestFire
	{
		FWildfireConfig Config;
		FWildfireTerrain Terrain;
		TSharedPtr<const FFireCoefficientTable> Table;
		FFireGrid Fire;
		float Now = 0.f;

		FTestFire(int32 Size, int32 Cover, float TanSlopeNorth = 0.f, bool bNoise = false)
		{
			if (!bNoise)
			{
				Config.Fire.RosNoiseSigma = 0.f;
			}
			Config.Fire.Spotting.bEnabled = false;
			Terrain = FWildfireTerrain::MakeUniform(Size, Size, Cover, TanSlopeNorth);
			Terrain.Derive(Config.Fire);
			Init();
		}

		void Init()
		{
			Table = MakeShared<FFireCoefficientTable>(Config.Fire);
			Fire.Init(Terrain, Config.Fire, Table, 1);
		}

		void Run(float Minutes)
		{
			for (int32 M = 0; M < Minutes; ++M)
			{
				Fire.Advance(Now, 1.f);
				Now += 1.f;
			}
		}

		bool Touched(int32 R, int32 C) const
		{
			const ECellState S = Fire.GetState(Terrain.Index(R, C));
			return S == ECellState::Burning || S == ECellState::Burned;
		}

		/** Cells reached from (R0, C0) along a straight line in direction (Dr, Dc). */
		int32 Reach(int32 R0, int32 C0, int32 Dr, int32 Dc) const
		{
			int32 K = 0;
			while (Terrain.InBounds(R0 + (K + 1) * Dr, C0 + (K + 1) * Dc) && Touched(R0 + (K + 1) * Dr, C0 + (K + 1) * Dc))
			{
				++K;
			}
			return K;
		}
	};
}

// ------------------------------------------------------------------------------- Rothermel

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireRothermelAnderson, "Wildfire.Physics.Rothermel matches Anderson 1982", TestFlags)
bool FWildfireRothermelAnderson::RunTest(const FString& Parameters)
{
	// Anderson (1982) reference: 8% dead moisture, 100% live, 5 mi/h midflame wind, flat ground (chains/h).
	const TMap<FName, float> Reference = {
		{TEXT("FM1"), 78.f}, {TEXT("FM2"), 35.f}, {TEXT("FM4"), 75.f}, {TEXT("FM6"), 32.f},
		{TEXT("FM8"), 1.6f}, {TEXT("FM9"), 7.5f}, {TEXT("FM10"), 7.9f}};
	const FFireConfig Config;
	FMoistureClass Moisture;
	Moisture.Dead1hPct = Moisture.Dead10hPct = Moisture.Dead100hPct = 8.f;
	Moisture.LivePct = 100.f;
	for (const TPair<FName, float>& Ref : Reference)
	{
		const int32 F = Config.FindFuelModel(Ref.Key);
		TestTrue(FString::Printf(TEXT("%s exists"), *Ref.Key.ToString()), F != INDEX_NONE);
		if (F == INDEX_NONE)
		{
			continue;
		}
		using namespace Wildfire::Rothermel;
		const FCoefficients C = ComputeCoefficients(Config.FuelModels[F], Moisture, 1.f, Config);
		const FHeadSpread H = HeadSpread(C, 5.0 * 0.44704, 90.0, 0.0, 0.0, 8.0);
		const float ChainsPerHour = H.HeadRosMPerMin / ChainM * 60.f;
		const float Error = FMath::Abs(ChainsPerHour - Ref.Value) / Ref.Value;
		AddInfo(FString::Printf(TEXT("%s: %.2f ch/h (Anderson %.1f), error %.1f%%"), *Ref.Key.ToString(), ChainsPerHour, Ref.Value, Error * 100.f));
		TestTrue(FString::Printf(TEXT("%s within 15%% of Anderson (1982)"), *Ref.Key.ToString()), Error <= 0.15f);
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireRothermelExtinction, "Wildfire.Physics.Moisture of extinction stops grass", TestFlags)
bool FWildfireRothermelExtinction::RunTest(const FString& Parameters)
{
	const FFireConfig Config;
	FMoistureClass Wet;
	Wet.Dead1hPct = Wet.Dead10hPct = Wet.Dead100hPct = 12.f; // FM1 extinction = 12%
	const Wildfire::Rothermel::FCoefficients C = Wildfire::Rothermel::ComputeCoefficients(Config.FuelModels[Config.FindFuelModel(TEXT("FM1"))], Wet, 1.f, Config);
	TestTrue(TEXT("FM1 does not spread at 12% moisture"), C.R0FtMin < 1e-6);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireCrownProxy, "Wildfire.Physics.Crown proxy = 3.34 x FM10 at 0.4 U20", TestFlags)
bool FWildfireCrownProxy::RunTest(const FString& Parameters)
{
	// Rothermel (1991): crown head ~ 3.34 x FM10 at midflame 0.4 x U20; ~27.7 m/min at U10 = 10 m/s (PROJECT.md §5.3).
	FTestFire T(32, CoverTree);
	T.Fire.SetWeather(10.f, 270.f, 1); // very dry, 10 m/s
	const int32 Cell = T.Terrain.Index(16, 16);
	TestTrue(TEXT("crown active in very dry forest at 10 m/s"), T.Fire.IsCrown(Cell));
	AddInfo(FString::Printf(TEXT("crown head ROS %.1f m/min"), T.Fire.HeadRos(Cell)));
	TestTrue(TEXT("crown head ROS in [20, 35] m/min"), T.Fire.HeadRos(Cell) > 20.f && T.Fire.HeadRos(Cell) < 35.f);
	T.Fire.SetWeather(5.f, 270.f, 1);
	TestFalse(TEXT("no crown fire below 7 m/s"), T.Fire.IsCrown(Cell));
	return true;
}

// ----------------------------------------------------------------------------- spread (§15)

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireSymmetric, "Wildfire.Sanity.No wind flat uniform is roughly symmetric", TestFlags)
bool FWildfireSymmetric::RunTest(const FString& Parameters)
{
	FTestFire T(96, CoverShrub);
	T.Fire.SetWeather(0.f, 0.f, 2);
	T.Fire.Ignite(T.Terrain.Index(48, 48), 0.f);
	T.Run(60);
	const int32 E = T.Reach(48, 48, 0, 1), W = T.Reach(48, 48, 0, -1), N = T.Reach(48, 48, -1, 0), S = T.Reach(48, 48, 1, 0);
	AddInfo(FString::Printf(TEXT("reach E %d W %d N %d S %d cells"), E, W, N, S));
	TestTrue(TEXT("fire grew"), E >= 3);
	TestTrue(TEXT("E/W/N/S within one cell"), FMath::Max(FMath::Max(E, W), FMath::Max(N, S)) - FMath::Min(FMath::Min(E, W), FMath::Min(N, S)) <= 1);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireWindElongates, "Wildfire.Sanity.Wind elongates fire downwind", TestFlags)
bool FWildfireWindElongates::RunTest(const FString& Parameters)
{
	FTestFire T(128, CoverGrass);
	T.Fire.SetWeather(6.f, 270.f, 2); // from the west: spreads east
	T.Fire.Ignite(T.Terrain.Index(64, 20), 0.f);
	T.Run(20);
	const int32 Down = T.Reach(64, 20, 0, 1), Up = T.Reach(64, 20, 0, -1);
	AddInfo(FString::Printf(TEXT("downwind %d cells, upwind %d cells"), Down, Up));
	TestTrue(TEXT("downwind reach > 3 x upwind"), Down > 3 * FMath::Max(1, Up));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireUpslope, "Wildfire.Sanity.Upslope faster than downslope", TestFlags)
bool FWildfireUpslope::RunTest(const FString& Parameters)
{
	FTestFire T(96, CoverShrub, 0.4f); // ground rises toward the north
	T.Fire.SetWeather(0.f, 0.f, 2);
	T.Fire.Ignite(T.Terrain.Index(48, 48), 0.f);
	T.Run(45);
	const int32 Up = T.Reach(48, 48, -1, 0), Down = T.Reach(48, 48, 1, 0);
	AddInfo(FString::Printf(TEXT("upslope %d cells, downslope %d cells"), Up, Down));
	TestTrue(TEXT("upslope reach > downslope"), Up > Down);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireFirebreak, "Wildfire.Sanity.Firebreak stops spread at low wind without spotting", TestFlags)
bool FWildfireFirebreak::RunTest(const FString& Parameters)
{
	FTestFire T(64, CoverGrass);
	T.Fire.SetWeather(2.f, 270.f, 2);
	for (int32 R = 0; R < 64; ++R)
	{
		T.Fire.CutFirebreak(T.Terrain.Index(R, 32));
	}
	T.Fire.Ignite(T.Terrain.Index(32, 10), 0.f);
	T.Run(240);
	int32 Beyond = 0;
	for (int32 R = 0; R < 64; ++R)
	{
		for (int32 C = 33; C < 64; ++C)
		{
			Beyond += T.Touched(R, C) ? 1 : 0;
		}
	}
	TestTrue(TEXT("fire reached the break"), T.Touched(32, 31));
	TestEqual(TEXT("no cell burned beyond the firebreak"), Beyond, 0);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireWet, "Wildfire.Sanity.Wet cells do not ignite for k minutes then can", TestFlags)
bool FWildfireWet::RunTest(const FString& Parameters)
{
	FTestFire T(16, CoverTree);
	T.Fire.SetWeather(3.f, 270.f, 2);
	const int32 Src = T.Terrain.Index(8, 7);
	const int32 Wet = T.Terrain.Index(8, 8);
	// Only the source and the wet cell are fuel: a 1-D test of the wet timer.
	for (int32 I = 0; I < T.Terrain.Num(); ++I)
	{
		if (I != Src && I != Wet)
		{
			T.Terrain.LandCover[I] = CoverBare;
		}
	}
	T.Terrain.Derive(T.Config.Fire);
	T.Init();
	T.Fire.SetWeather(3.f, 270.f, 2);
	T.Fire.ApplyWater(Wet, 700.f, 0.f);
	T.Fire.Ignite(Src, 0.f);
	T.Run(T.Config.Fire.Water.WetDurationMin - 2.f);
	TestEqual(TEXT("still wet before k"), T.Fire.GetState(Wet), ECellState::Wet);
	T.Run(90);
	TestTrue(TEXT("burns after k (the source kept smouldering)"), T.Touched(8, 8));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireNonfuel, "Wildfire.Sanity.NONFUEL never burns", TestFlags)
bool FWildfireNonfuel::RunTest(const FString& Parameters)
{
	FTestFire T(48, CoverGrass);
	for (int32 R = 0; R < 48; ++R)
	{
		for (int32 C = 24; C < 30; ++C)
		{
			T.Terrain.LandCover[T.Terrain.Index(R, C)] = CoverWater;
		}
	}
	T.Terrain.Derive(T.Config.Fire);
	T.Init();
	T.Fire.SetWeather(5.f, 270.f, 1);
	T.Fire.Ignite(T.Terrain.Index(24, 5), 0.f);
	T.Run(120);
	bool bAnyWaterBurned = false;
	for (int32 R = 0; R < 48; ++R)
	{
		for (int32 C = 24; C < 30; ++C)
		{
			bAnyWaterBurned |= T.Fire.GetState(T.Terrain.Index(R, C)) != ECellState::NonFuel;
		}
	}
	TestFalse(TEXT("water cells stayed NONFUEL"), bAnyWaterBurned);
	TestFalse(TEXT("an ignition on water fails"), T.Fire.Ignite(T.Terrain.Index(10, 26), 0.f));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireDryAfternoon, "Wildfire.Sanity.Dry afternoon spreads faster than humid night", TestFlags)
bool FWildfireDryAfternoon::RunTest(const FString& Parameters)
{
	auto Burned = [](int32 MoistureClass)
	{
		FTestFire T(96, CoverShrub);
		T.Fire.SetWeather(4.f, 270.f, MoistureClass);
		T.Fire.Ignite(T.Terrain.Index(48, 30), 0.f);
		T.Run(60);
		int32 N = 0;
		for (int32 I = 0; I < T.Terrain.Num(); ++I)
		{
			N += (T.Fire.GetState(I) == ECellState::Burning || T.Fire.GetState(I) == ECellState::Burned) ? 1 : 0;
		}
		return N;
	};
	const int32 Afternoon = Burned(0); // extreme = very dry one class drier
	const int32 Night = Burned(4);     // humid = moderate one class wetter
	AddInfo(FString::Printf(TEXT("afternoon %d cells, night %d cells"), Afternoon, Night));
	TestTrue(TEXT("afternoon > 2 x night"), Afternoon > 2 * FMath::Max(1, Night));
	return true;
}

// -------------------------------------------------------------------------------- units (§15)

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireHeliCycle, "Wildfire.Sanity.Helicopter refill cycle time", TestFlags)
bool FWildfireHeliCycle::RunTest(const FString& Parameters)
{
	// One burning village cell (two drops to put out), no wind; dip site 2 km away.
	FTestFire T(128, CoverBare);
	T.Terrain.LandCover[T.Terrain.Index(56, 56)] = CoverBuilt;
	T.Terrain.Derive(T.Config.Fire);
	T.Init();
	T.Fire.SetWeather(0.f, 0.f, 2);
	T.Fire.Ignite(T.Terrain.Index(56, 56), 0.f);

	TArray<float> Threat;
	Threat.Init(0.f, T.Terrain.Num());
	TArray<FSimEvent> Events;
	FRandomStream Rng(3);
	FUnitWorld W;
	W.Terrain = &T.Terrain;
	W.Fire = &T.Fire;
	W.Config = &T.Config;
	W.Threat = &Threat;
	W.Rng = &Rng;
	W.Events = &Events;
	T.Config.Heli.AimErrorSigmaM = 0.f;

	FVector2D Intended;
	FHelicopter::PickDropTarget(W, Wildfire::SectorOfCell(56, 56), Intended);
	const float DistanceM = 2000.f;
	W.DipSites.Add(Intended + FVector2D(DistanceM, 0.f));
	W.HeliBase = W.DipSites[0];

	FHelicopter Heli;
	Heli.Type = EUnitType::Heli;
	Heli.Pos = W.HeliBase;
	Heli.WaterCapacity = T.Config.Heli.BucketL;
	Heli.Water = Heli.WaterCapacity;
	Heli.GiveOrder(Wildfire::SectorOfCell(56, 56), (int32)EHeliMode::Drop, W);

	TArray<float> DropTimes;
	const float Dt = 0.01f;
	for (float Time = 0.f; Time < 12.f && DropTimes.Num() < 2; Time += Dt)
	{
		W.Now = Time;
		const int32 Before = Events.Num();
		Heli.Tick(W, Dt);
		if (Events.Num() > Before)
		{
			DropTimes.Add(Time + Dt);
		}
	}
	TestEqual(TEXT("two drops"), DropTimes.Num(), 2);
	if (DropTimes.Num() == 2)
	{
		const FHeliConfig& H = T.Config.Heli;
		const float Expected = 2.f * DistanceM / (H.SpeedKmPerMin * 1000.f) + H.FillMin + H.DropMin;
		AddInfo(FString::Printf(TEXT("cycle %.2f min, expected %.2f min"), DropTimes[1] - DropTimes[0], Expected));
		TestTrue(TEXT("cycle = 2 x distance / speed + fill + drop"), FMath::IsNearlyEqual(DropTimes[1] - DropTimes[0], Expected, 0.03f));
		TestEqual(TEXT("two effective drops put the village cell out"), T.Fire.GetState(T.Terrain.Index(56, 56)), ECellState::Wet);
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireCrewSafety, "Wildfire.Units.Crews keep clear of a wind-driven fire", TestFlags)
bool FWildfireCrewSafety::RunTest(const FString& Parameters)
{
	// The situation that caught both crews before the LCES rule: 8 m/s, very dry, aggressive commanders.
	int32 Caught = 0;
	int32 Episodes = 0;
	for (EWildfireCommander Kind : {EWildfireCommander::NearestFlames, EWildfireCommander::ProtectAssets})
	{
		for (int32 Seed = 7; Seed < 10; ++Seed)
		{
			FWildfireSimulation Sim{FWildfireConfig()};
			FWildfireScenarioRequest Req;
			Req.TileId = TEXT("chouf_01");
			Req.Seed = Seed;
			Req.WindSpeedMps = 8.f;
			Req.WindFromDeg = 250.f;
			Req.MoistureClass = 1;
			Req.StartHour = 14.f;
			Req.Variation = 0;
			FString Error;
			if (!Sim.Reset(Req, Error))
			{
				Req.TileId = TEXT("synthetic"); // tiles not exported on this machine
				Sim.Reset(Req, Error);
			}
			TUniquePtr<IWildfireCommander> Cmd = Wildfire::MakeCommander(Kind);
			Cmd->Reset(Seed);
			for (int32 D = 0; D < 40 && !Sim.IsEpisodeOver(); ++D)
			{
				Sim.Step(Cmd->Act(Sim));
			}
			Caught += Sim.GetInfo().CrewsCaught;
			++Episodes;
		}
	}
	AddInfo(FString::Printf(TEXT("%d crews caught in %d episodes (%d crew-episodes)"), Caught, Episodes, 2 * Episodes));
	TestEqual(TEXT("no crew caught"), Caught, 0);
	return true;
}

// ------------------------------------------------------------------------------- environment

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireDeterminism, "Wildfire.Sanity.Same seed gives identical episode", TestFlags)
bool FWildfireDeterminism::RunTest(const FString& Parameters)
{
	auto Play = [](TArray<uint8>& OutStates, double& OutReturn)
	{
		FWildfireSimulation Sim{FWildfireConfig()};
		FWildfireScenarioRequest Req;
		Req.TileId = TEXT("synthetic");
		Req.Seed = 11;
		Req.WindSpeedMps = 9.f; // spotting on: the random streams must also repeat
		FString Error;
		Sim.Reset(Req, Error);
		TUniquePtr<IWildfireCommander> Cmd = Wildfire::MakeCommander(EWildfireCommander::NearestFlames);
		for (int32 D = 0; D < 24 && !Sim.IsEpisodeOver(); ++D)
		{
			Sim.Step(Cmd->Act(Sim));
		}
		OutStates = Sim.GetFire().States();
		OutReturn = Sim.GetInfo().EpisodeReturn;
	};
	TArray<uint8> A, B;
	double Ra = 0.0, Rb = 0.0;
	Play(A, Ra);
	Play(B, Rb);
	TestTrue(TEXT("identical cell states"), A == B);
	TestEqual(TEXT("identical return"), Ra, Rb);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireContractShapes, "Wildfire.Contract.Observation and action shapes", TestFlags)
bool FWildfireContractShapes::RunTest(const FString& Parameters)
{
	FWildfireSimulation Sim{FWildfireConfig()};
	FWildfireScenarioRequest Req;
	Req.TileId = TEXT("synthetic");
	FString Error;
	TestTrue(TEXT("reset"), Sim.Reset(Req, Error));
	FWildfireObservation Obs;
	Sim.BuildObservation(Obs);
	TestEqual(TEXT("grid = 14 x 128 x 128"), Obs.Grid.Num(), Wildfire::NumChannels * Wildfire::MapCells * Wildfire::MapCells);
	TestEqual(TEXT("vec = 13 + 6 x 12"), Obs.Vec.Num(), 85);
	const TArray<int32> Expected = {64, 3, 64, 3, 64, 4, 64, 4, 64, 3, 64, 3};
	TestTrue(TEXT("nvec v1"), Sim.ActionNvec() == Expected);
	TestEqual(TEXT("mask = sum(nvec)"), Obs.Mask.Num(), 64 * 6 + 3 + 3 + 4 + 4 + 3 + 3);
	TestTrue(TEXT("a fire is burning at the first decision"), Sim.GetFire().NumBurning() > 0);
	// Drones are masked to RETURN in v1.
	TestFalse(TEXT("drone SCAN masked in v1"), Sim.IsModeLegal(4, (int32)EDroneMode::Scan));
	TestTrue(TEXT("drone RETURN legal"), Sim.IsModeLegal(4, (int32)EDroneMode::Return));
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireTruncation, "Wildfire.Contract.Time limit truncates, fire out terminates", TestFlags)
bool FWildfireTruncation::RunTest(const FString& Parameters)
{
	FWildfireSimulation Sim{FWildfireConfig()};
	FWildfireScenarioRequest Req;
	Req.TileId = TEXT("synthetic");
	Req.Seed = 5;
	Req.MoistureClass = 1;
	Req.WindSpeedMps = 6.f;
	Req.StartHour = 9.f;
	FString Error;
	TestTrue(TEXT("reset"), Sim.Reset(Req, Error));
	TUniquePtr<IWildfireCommander> Cmd = Wildfire::MakeCommander(EWildfireCommander::DoNothing);
	FWildfireStepResult R;
	int32 Decisions = 0;
	while (!Sim.IsEpisodeOver())
	{
		R = Sim.Step(Cmd->Act(Sim));
		++Decisions;
		TestFalse(TEXT("never terminated and truncated together"), R.bTerminated && R.bTruncated);
		TestTrue(TEXT("reward <= 0 unless the fire is out"), R.Reward <= 0.0 || R.bTerminated);
	}
	AddInfo(FString::Printf(TEXT("%d decisions, %.1f ha, return %.3f"), Decisions, R.Info.BurnedHa, R.Info.EpisodeReturn));
	if (R.bTruncated)
	{
		TestEqual(TEXT("truncated exactly at decision 72"), Decisions, Wildfire::EpisodeMaxDecisions);
		TestTrue(TEXT("still burning when truncated"), Sim.GetFire().NumBurning() > 0);
	}
	else
	{
		TestTrue(TEXT("terminated means no cell burning"), Sim.GetFire().NumBurning() == 0);
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FWildfireTestTileGuard, "Wildfire.Contract.Frozen test tiles are refused without permission", TestFlags)
bool FWildfireTestTileGuard::RunTest(const FString& Parameters)
{
	const TArray<FWildfireTileInfo> Tiles = Wildfire::ListTiles(Wildfire::DefaultTilesDirectory());
	const FWildfireTileInfo* TestTile = Tiles.FindByPredicate([](const FWildfireTileInfo& T) { return T.Split == TEXT("test"); });
	if (!TestTile)
	{
		AddInfo(TEXT("no test tile exported: nothing to check"));
		return true;
	}
	FWildfireSimulation Sim{FWildfireConfig()};
	FWildfireScenarioRequest Req;
	Req.TileId = TestTile->TileId;
	FString Error;
	TestFalse(TEXT("test tile refused by default"), Sim.Reset(Req, Error));
	Req.bAllowTestTiles = true;
	TestTrue(TEXT("test tile allowed for evaluation"), Sim.Reset(Req, Error));
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS
