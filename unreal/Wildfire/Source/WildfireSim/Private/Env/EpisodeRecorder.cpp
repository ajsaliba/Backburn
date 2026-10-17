#include "Env/EpisodeRecorder.h"

#include "Env/WildfireSimulation.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "WildfireLog.h"

namespace
{
	FString Num(double V, int32 Decimals = 1)
	{
		switch (Decimals)
		{
		case 0: return FString::Printf(TEXT("%.0f"), V);
		case 2: return FString::Printf(TEXT("%.2f"), V);
		case 3: return FString::Printf(TEXT("%.3f"), V);
		case 4: return FString::Printf(TEXT("%.4f"), V);
		default: return FString::Printf(TEXT("%.1f"), V);
		}
	}

	FString Quote(const FString& S)
	{
		return TEXT("\"") + S.ReplaceCharWithEscapedChar() + TEXT("\"");
	}
}

FString FEpisodeRecorder::DefaultDirectory()
{
	return FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("Episodes"));
}

void FEpisodeRecorder::Begin(const FWildfireSimulation& Sim, const FString& InPolicy)
{
	Policy = InPolicy;
	Frames.Reset();
	const FWildfireScenario& S = Sim.GetScenario();

	HeaderJson = FString::Printf(
		TEXT("{\"map_id\":%s,\"policy\":%s,\"seed\":%d,\"start_hour\":%s,\"config\":{")
		TEXT("\"simulator\":\"unreal-wildfire\",\"config_hash\":%s,\"tile_name\":%s,\"split\":%s,")
		TEXT("\"wind_speed\":%s,\"wind_from_deg\":%s,\"moisture_class\":%d,\"hot_dry_wind\":%s,")
		TEXT("\"alarm_delay_min\":%s,\"rotation\":%d,\"flip\":%s,\"terrain_scale\":%s,")
		TEXT("\"window_origin\":[%d,%d],\"heli_base\":[%s,%s],\"crew_station\":[%s,%s],\"staging\":[%s,%s],")
		TEXT("\"dip_site_assumed\":%s,\"cell_m\":30,\"map_cells\":128}}"),
		*Quote(S.TileId), *Quote(Policy), S.Seed, *Num(S.StartHour, 3),
		*Quote(Sim.GetConfig().Hash()), *Quote(S.TileName), *Quote(S.Split),
		*Num(S.WindSpeedMps, 2), *Num(S.WindFromDeg, 1), S.MoistureClass, S.bHotDryWind ? TEXT("true") : TEXT("false"),
		*Num(S.AlarmDelayMin, 1), S.Rotation, S.bFlip ? TEXT("true") : TEXT("false"), *Num(S.TerrainScale, 3),
		S.WindowOrigin.X, S.WindowOrigin.Y, *Num(S.HeliBase.X), *Num(S.HeliBase.Y), *Num(S.CrewStation.X), *Num(S.CrewStation.Y),
		*Num(S.Staging.X), *Num(S.Staging.Y), S.bDipSiteAssumed ? TEXT("true") : TEXT("false"));
	FileStem = FString::Printf(TEXT("%s_%s_seed%d"), *S.TileId, *Policy, S.Seed);

	// Frame 0: every cell that is no longer in its initial state.
	TArray<int32> Initial;
	const TArray<uint8>& States = Sim.GetFire().States();
	for (int32 I = 0; I < States.Num(); ++I)
	{
		const ECellState St = (ECellState)States[I];
		if (St != ECellState::Unburned && St != ECellState::NonFuel)
		{
			Initial.Add(I);
		}
	}
	Frames.Add(FrameJson(Sim, Initial));
	bRecording = true;
}

void FEpisodeRecorder::RecordMinute(const FWildfireSimulation& Sim)
{
	if (bRecording)
	{
		Frames.Add(FrameJson(Sim, Sim.LastChangedCells()));
	}
}

FString FEpisodeRecorder::FrameJson(const FWildfireSimulation& Sim, const TArray<int32>& Cells) const
{
	const FFireGrid& Fire = Sim.GetFire();
	FString J = FString::Printf(TEXT("{\"t\":%d,\"fire\":["), FMath::RoundToInt(Sim.GetNow()));
	for (int32 K = 0; K < Cells.Num(); ++K)
	{
		J += FString::Printf(TEXT("%s[%d,\"%s\"]"), K ? TEXT(",") : TEXT(""), Cells[K], Wildfire::CellStateName(Fire.GetState(Cells[K])));
	}
	J += TEXT("],\"units\":[");
	const auto& Units = Sim.GetUnits();
	for (int32 K = 0; K < Units.Num(); ++K)
	{
		const FWildfireUnit& U = *Units[K];
		J += FString::Printf(TEXT("%s{\"id\":\"%s\",\"type\":\"%s\",\"x\":%s,\"y\":%s,\"status\":\"%s\",\"water\":%s,\"fuel\":%s,\"order\":[%d,\"%s\"]}"),
			K ? TEXT(",") : TEXT(""), *U.Id, Wildfire::UnitTypeName(U.Type), *Num(U.Pos.X), *Num(U.Pos.Y),
			Wildfire::UnitStatusName(U.Status), *Num(U.Water, 0), *Num(U.Energy, 3), U.OrderSector, Wildfire::ModeName(U.Type, U.OrderMode));
	}
	J += TEXT("],\"events\":[");
	const TArray<FSimEvent>& Events = Sim.LastEvents();
	for (int32 K = 0; K < Events.Num(); ++K)
	{
		const FSimEvent& E = Events[K];
		J += FString::Printf(TEXT("%s{\"type\":\"%s\",\"x\":%s,\"y\":%s"), K ? TEXT(",") : TEXT(""), *E.Type.ToString(), *Num(E.PosM.X), *Num(E.PosM.Y));
		if (E.Liters != 0.f)
		{
			J += FString::Printf(TEXT(",\"liters\":%s"), *Num(E.Liters, 0));
		}
		if (!E.UnitId.IsEmpty())
		{
			J += FString::Printf(TEXT(",\"unit\":\"%s\""), *E.UnitId);
		}
		J += TEXT("}");
	}
	const FWildfireInfo& M = Sim.GetInfo();
	J += FString::Printf(TEXT("],\"wind\":{\"speed\":%s,\"dir\":%s},\"metrics\":{\"burned_ha\":%s,\"value_lost\":%s,\"burning_ha\":%s,")
		TEXT("\"water_used_L\":%s,\"flight_min\":%s,\"crew_min\":%s,\"crews_caught\":%d,\"spot_fires\":%d,\"return\":%s}}"),
		*Num(Sim.WindMps(), 2), *Num(Sim.WindFromDeg(), 1), *Num(M.BurnedHa, 2), *Num(M.ValueLost, 1), *Num(M.BurningHa, 2),
		*Num(M.WaterUsedL, 0), *Num(M.FlightMin, 1), *Num(M.CrewMin, 1), M.CrewsCaught, M.SpotFires, *Num(M.EpisodeReturn, 4));
	return J;
}

FString FEpisodeRecorder::Save(const FString& Directory) const
{
	if (!bRecording)
	{
		return FString();
	}
	FString Text = FString::Printf(TEXT("{\"contract_version\":%d,\"header\":%s,\"frames\":[\n"), Wildfire::ContractVersion, *HeaderJson);
	Text += FString::Join(Frames, TEXT(",\n"));
	Text += TEXT("\n]}\n");
	IFileManager::Get().MakeDirectory(*Directory, true);
	const FString Path = FPaths::Combine(Directory, FileStem + TEXT(".json"));
	if (!FFileHelper::SaveStringToFile(Text, *Path, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM))
	{
		UE_LOG(LogWildfireSim, Error, TEXT("Could not write %s"), *Path);
		return FString();
	}
	UE_LOG(LogWildfireSim, Log, TEXT("Episode saved: %s (%d frames)"), *Path, Frames.Num());
	return FPaths::ConvertRelativePathToFull(Path);
}
