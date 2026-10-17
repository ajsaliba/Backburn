#include "Commandlets/WildfireCommandlets.h"

#include "Bridge/WildfireBridge.h"
#include "Commanders/WildfireCommanders.h"
#include "Env/EpisodeRecorder.h"
#include "Env/WildfireSimulation.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformProcess.h"
#include "Misc/DateTime.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "WildfireLog.h"
#include "WildfireSimSettings.h"

namespace
{
	/** Two-sided 95% Student-t critical value for n-1 degrees of freedom (n episodes). */
	double TCritical95(int32 N)
	{
		static const double Table[] = {0, 12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262,
			2.228, 2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086, 2.080, 2.074, 2.069,
			2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042};
		const int32 Df = N - 1;
		return Df <= 0 ? 0.0 : Df <= 30 ? Table[Df] : 1.96;
	}

	void MeanCi(const TArray<double>& V, double& Mean, double& Half)
	{
		Mean = 0.0;
		Half = 0.0;
		if (V.Num() == 0)
		{
			return;
		}
		for (double X : V) Mean += X;
		Mean /= V.Num();
		if (V.Num() < 2)
		{
			return;
		}
		double Var = 0.0;
		for (double X : V) Var += (X - Mean) * (X - Mean);
		Var /= (V.Num() - 1);
		Half = TCritical95(V.Num()) * FMath::Sqrt(Var / V.Num());
	}

	FString GitCommit()
	{
		int32 Code = -1;
		FString Out, Err;
		const FString Dir = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir());
		FPlatformProcess::ExecProcess(TEXT("git"), *FString::Printf(TEXT("-C \"%s\" rev-parse --short HEAD"), *Dir), &Code, &Out, &Err);
		return Code == 0 ? Out.TrimStartAndEnd() : TEXT("unknown");
	}

	EWildfireCommander ParseCommander(const FString& Id)
	{
		for (int32 K = 0; K <= (int32)EWildfireCommander::ProtectAssets; ++K)
		{
			if (Wildfire::CommanderId((EWildfireCommander)K) == Id)
			{
				return (EWildfireCommander)K;
			}
		}
		return EWildfireCommander::External;
	}

	/** Speed budgets of PROJECT.md §15, on this machine. */
	void RunBenchmark(const FWildfireConfig& Config)
	{
		const FString Machine = FPlatformMisc::GetCPUBrand().TrimStartAndEnd();
		const FString Date = FDateTime::Now().ToString(TEXT("%Y-%m-%d"));

		// Fire only: a large fire on a 128 x 128 uniform shrub plane, strong wind.
		FWildfireTerrain Plane = FWildfireTerrain::MakeUniform(Wildfire::MapCells, Wildfire::MapCells, 20);
		Plane.Derive(Config.Fire);
		TSharedPtr<const FFireCoefficientTable> Table = MakeShared<FFireCoefficientTable>(Config.Fire);
		FFireGrid Fire;
		Fire.Init(Plane, Config.Fire, Table, 1);
		Fire.SetWeather(8.f, 270.f, 1);
		for (int32 R = 30; R < 98; R += 4)
		{
			Fire.Ignite(Plane.Index(R, 20), 0.f);
		}
		const int32 Steps = 300;
		const double T0 = FPlatformTime::Seconds();
		for (int32 S = 0; S < Steps; ++S)
		{
			Fire.Advance((float)S, 1.f);
		}
		const double FireRate = Steps / (FPlatformTime::Seconds() - T0);

		// Full environment, single thread, nearest-flames commander (budget >= 50 decisions/s).
		FWildfireSimulation Sim(Config);
		TUniquePtr<IWildfireCommander> Cmd = Wildfire::MakeCommander(EWildfireCommander::NearestFlames);
		int32 Decisions = 0;
		const double T1 = FPlatformTime::Seconds();
		for (int32 Ep = 0; Ep < 5; ++Ep)
		{
			FWildfireScenarioRequest Req;
			Req.Seed = 500 + Ep;
			Req.TileId = TEXT("synthetic");
			FString Error;
			if (!Sim.Reset(Req, Error))
			{
				UE_LOG(LogWildfireSim, Error, TEXT("Benchmark reset failed: %s"), *Error);
				return;
			}
			Cmd->Reset(Req.Seed);
			while (!Sim.IsEpisodeOver())
			{
				Sim.Step(Cmd->Act(Sim));
				++Decisions;
			}
		}
		const double EnvRate = Decisions / (FPlatformTime::Seconds() - T1);
		UE_LOG(LogWildfireSim, Display, TEXT("BENCHMARK %s on %s"), *Date, *Machine);
		UE_LOG(LogWildfireSim, Display, TEXT("  fire only (128x128, %d burning at end): %.0f physics steps/s  [budget >= 1000]"), Fire.NumBurning(), FireRate);
		UE_LOG(LogWildfireSim, Display, TEXT("  full env, 1 thread, nearest flames:    %.1f decisions/s     [budget >= 50]"), EnvRate);
	}
}

// --------------------------------------------------------------------------------------- server

UWildfireServerCommandlet::UWildfireServerCommandlet()
{
	IsClient = false;
	IsEditor = true; // runs in the editor binary: editor modules expect GEditor
	IsServer = true;
	LogToConsole = true;
}

int32 UWildfireServerCommandlet::Main(const FString& Params)
{
	int32 Port = UWildfireSimSettings::Get()->BridgePort;
	FParse::Value(*Params, TEXT("port="), Port);
	const FWildfireConfig Config = UWildfireSimSettings::Get()->Model;

	FWildfireBridgeServer Server(Port, [Config]() -> TSharedPtr<IWildfireBridgeHandler>
	{
		return MakeShared<FWildfireHeadlessSession>(Config);
	});
	if (!Server.Start())
	{
		return 1;
	}
	UE_LOG(LogWildfireSim, Display, TEXT("Wildfire training server ready on 127.0.0.1:%d (config %s). Ctrl+C to stop."), Port, *Config.Hash());
	while (!IsEngineExitRequested())
	{
		FPlatformProcess::Sleep(0.2f);
	}
	Server.Stop();
	return 0;
}

// ----------------------------------------------------------------------------------------- eval

UWildfireEvalCommandlet::UWildfireEvalCommandlet()
{
	IsClient = false;
	IsEditor = true; // runs in the editor binary: editor modules expect GEditor
	IsServer = false;
	LogToConsole = true;
}

int32 UWildfireEvalCommandlet::Main(const FString& Params)
{
	const FWildfireConfig Config = UWildfireSimSettings::Get()->Model;
	if (FParse::Param(*Params, TEXT("benchmark")))
	{
		RunBenchmark(Config);
		return 0;
	}

	int32 Episodes = 10;
	int32 Seed0 = 1000;
	FString Split = TEXT("val");
	FString Tile;
	FString CommanderList = TEXT("do_nothing,random,nearest_flames,head_fire_first,protect_assets");
	FParse::Value(*Params, TEXT("episodes="), Episodes);
	FParse::Value(*Params, TEXT("seed="), Seed0);
	FParse::Value(*Params, TEXT("split="), Split);
	FParse::Value(*Params, TEXT("tile="), Tile);
	FParse::Value(*Params, TEXT("commanders="), CommanderList, false);
	const bool bRecord = FParse::Param(*Params, TEXT("record"));
	const bool bAllowTest = FParse::Param(*Params, TEXT("allowtest"));
	if (Split == TEXT("test") && !bAllowTest)
	{
		UE_LOG(LogWildfireSim, Error, TEXT("split=test is the frozen held-out set: pass -allowtest only for the final report"));
		return 1;
	}

	TArray<FString> Ids;
	CommanderList.ParseIntoArray(Ids, TEXT(","), true);
	const FString RunId = FDateTime::Now().ToString(TEXT("%Y%m%d-%H%M%S")) + TEXT("_eval_") + Split;
	const FString OutDir = FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("Eval"), RunId);
	IFileManager::Get().MakeDirectory(*OutDir, true);

	FString Csv = TEXT("commander,seed,tile,burned_ha,value_lost,return,fire_out,minutes,water_used_L,flight_min,crews_caught,burning_at_cutoff_ha\n");
	FString Summary = TEXT("commander,n,burned_ha_mean,burned_ha_ci95,value_lost_mean,value_lost_ci95,return_mean,return_ci95,fire_out_rate,crews_caught\n");
	FWildfireSimulation Sim(Config);
	for (const FString& Id : Ids)
	{
		const EWildfireCommander Kind = ParseCommander(Id.TrimStartAndEnd());
		TUniquePtr<IWildfireCommander> Cmd = Wildfire::MakeCommander(Kind);
		if (!Cmd)
		{
			UE_LOG(LogWildfireSim, Warning, TEXT("Unknown commander '%s' skipped"), *Id);
			continue;
		}
		TArray<double> Burned, Lost, Return;
		int32 Out = 0;
		int32 Caught = 0;
		for (int32 E = 0; E < Episodes; ++E)
		{
			FWildfireScenarioRequest Req;
			Req.Seed = Seed0 + E; // the same seeds for every commander: paired comparison
			Req.Split = Split;
			Req.TileId = Tile;
			Req.Variation = 0;    // evaluation: real maps as they are
			Req.bAllowTestTiles = bAllowTest;
			FString Error;
			if (!Sim.Reset(Req, Error))
			{
				UE_LOG(LogWildfireSim, Error, TEXT("Reset failed: %s"), *Error);
				return 1;
			}
			Cmd->Reset(Req.Seed);
			FEpisodeRecorder Rec;
			if (bRecord)
			{
				Rec.Begin(Sim, Cmd->Name());
			}
			while (!Sim.IsEpisodeOver())
			{
				Sim.ApplyAction(Cmd->Act(Sim));
				do
				{
					Sim.AdvanceMinute();
					Rec.RecordMinute(Sim);
				} while (!Sim.IsDecisionComplete());
				Sim.FinishDecision();
			}
			if (bRecord)
			{
				Rec.Save(FPaths::Combine(OutDir, TEXT("episodes")));
			}
			const FWildfireInfo& I = Sim.GetInfo();
			Burned.Add(I.BurnedHa);
			Lost.Add(I.ValueLost);
			Return.Add(I.EpisodeReturn);
			Out += I.bFireOut ? 1 : 0;
			Caught += I.CrewsCaught;
			Csv += FString::Printf(TEXT("%s,%d,%s,%.2f,%.1f,%.4f,%d,%.0f,%.0f,%.1f,%d,%.2f\n"), *Cmd->Name(), Req.Seed,
				*Sim.GetScenario().TileId, I.BurnedHa, I.ValueLost, I.EpisodeReturn, I.bFireOut ? 1 : 0, Sim.GetNow(),
				I.WaterUsedL, I.FlightMin, I.CrewsCaught, I.BurningAtCutoffHa);
		}
		double BM, BH, LM, LH, RM, RH;
		MeanCi(Burned, BM, BH);
		MeanCi(Lost, LM, LH);
		MeanCi(Return, RM, RH);
		UE_LOG(LogWildfireSim, Display, TEXT("%-16s n=%d  burned %.1f +- %.1f ha  value lost %.0f +- %.0f  return %.3f +- %.3f  fire out %d/%d  crews caught %d"),
			*Cmd->Name(), Episodes, BM, BH, LM, LH, RM, RH, Out, Episodes, Caught);
		Summary += FString::Printf(TEXT("%s,%d,%.2f,%.2f,%.1f,%.1f,%.4f,%.4f,%.3f,%d\n"), *Cmd->Name(), Episodes, BM, BH, LM, LH, RM, RH,
			Episodes ? float(Out) / Episodes : 0.f, Caught);
	}

	const FString RunJson = FString::Printf(TEXT("{\"run_id\":\"%s\",\"git_commit\":\"%s\",\"config_hash\":\"%s\",\"split\":\"%s\",\"tile\":\"%s\",")
		TEXT("\"seeds\":[%d,%d],\"episodes\":%d,\"commanders\":\"%s\",\"machine\":\"%s\",\"date\":\"%s\"}\n"),
		*RunId, *GitCommit(), *Config.Hash(), *Split, *Tile, Seed0, Seed0 + Episodes - 1, Episodes, *CommanderList,
		*FPlatformMisc::GetCPUBrand().TrimStartAndEnd(), *FDateTime::Now().ToIso8601());
	FFileHelper::SaveStringToFile(Csv, *FPaths::Combine(OutDir, TEXT("episodes.csv")));
	FFileHelper::SaveStringToFile(Summary, *FPaths::Combine(OutDir, TEXT("summary.csv")));
	FFileHelper::SaveStringToFile(RunJson, *FPaths::Combine(OutDir, TEXT("run.json")));
	UE_LOG(LogWildfireSim, Display, TEXT("Results in %s"), *FPaths::ConvertRelativePathToFull(OutDir));
	return 0;
}
