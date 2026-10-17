#include "Env/WildfireSimulation.h"

#include "Env/ThreatMap.h"
#include "WildfireLog.h"

namespace
{
	const FName EventIgnite(TEXT("ignite"));
	const FName EventSpot(TEXT("spot"));
	const FName EventWindShift(TEXT("wind_shift"));

	float Gaussian(FRandomStream& Rng)
	{
		const float U1 = FMath::Max(Rng.FRand(), 1e-7f);
		return FMath::Sqrt(-2.f * FMath::Loge(U1)) * FMath::Cos(2.f * PI * Rng.FRand());
	}

	float WrapDeg(float Deg)
	{
		Deg = FMath::Fmod(Deg, 360.f);
		return Deg < 0.f ? Deg + 360.f : Deg;
	}

	/** The "stand down" mode of each unit type: always legal, used when an order is illegal. */
	int32 SafeMode(EUnitType Type)
	{
		switch (Type)
		{
		case EUnitType::Heli: return (int32)EHeliMode::Hold;
		case EUnitType::Crew: return (int32)ECrewMode::Retreat;
		default: return (int32)EDroneMode::Return;
		}
	}
}

FWildfireSimulation::FWildfireSimulation(const FWildfireConfig& InConfig)
	: Config(InConfig)
{
	Table = MakeShared<FFireCoefficientTable>(Config.Fire);
	Fleet = Wildfire::V1Fleet();
	Nvec = Wildfire::ActionNvec(Fleet);
}

FWildfireSimulation::~FWildfireSimulation() = default;

// ------------------------------------------------------------------------------------------- reset

bool FWildfireSimulation::Reset(const FWildfireScenarioRequest& Request, FString& OutError)
{
	bReady = false;
	bEpisodeOver = false;
	if (!Wildfire::ScenarioBuilder::Build(Request, Config, Wildfire::DefaultTilesDirectory(), Scenario, Tile, Window, OutError))
	{
		return false;
	}

	const uint32 Seed = (uint32)Scenario.Seed;
	Fire.Init(Window, Config.Fire, Table, Seed ^ 0x5F3759DFu);
	UnitRng.Initialize((int32)(Seed + 1));
	WeatherRng.Initialize((int32)(Seed + 2));
	WindSpeed = Scenario.WindSpeedMps;
	WindFrom = Scenario.WindFromDeg;
	bWindShifted = false;
	Totals = FWildfireInfo();
	DecisionValueLost = 0.0;
	DecisionFlightMin = 0.0;
	DecisionCrewsCaught = 0;
	InjectedEvents.Reset();

	// The fire spreads unattended from ignition until the alarm (whole minutes).
	const int32 AlarmMinutes = FMath::Max(0, FMath::RoundToInt(Scenario.AlarmDelayMin));
	Now = -float(AlarmMinutes);
	PendingIgnitionAt.Reset();
	for (float Delay : Scenario.IgnitionDelaysMin)
	{
		PendingIgnitionAt.Add(Now + Delay);
	}
	while (Now < 0.f)
	{
		for (int32 F = 0; F < PendingIgnitionAt.Num(); ++F)
		{
			if (PendingIgnitionAt[F] <= Now)
			{
				const FIntPoint& P = Scenario.Ignitions[F];
				Fire.Ignite(Window.Index(P.X, P.Y), Now);
				PendingIgnitionAt[F] = TNumericLimits<float>::Max();
			}
		}
		UpdateWeather();
		Fire.Advance(Now, 1.f);
		for (int32 Cell : Fire.BurnedOutLastStep())
		{
			Totals.ValueLost += Window.Value[Cell]; // lost before anyone could act: metrics only, no reward
			Totals.BurnedHa += Wildfire::CellAreaHa;
		}
		Totals.SpotFires += Fire.SpotsLastStep().Num();
		Now += 1.f;
	}
	Now = 0.f;
	Decision = 0;
	MinutesIntoDecision = 0;
	UpdateWeather();

	BuildUnits();
	SeenTime.Init(-1.f, Window.Num());
	KnownState = Fire.States();
	LastChanged = Fire.ConsumeChanges();
	LastEventsList.Reset();
	for (int32 F = 0; F < Scenario.Ignitions.Num(); ++F)
	{
		if (PendingIgnitionAt[F] == TNumericLimits<float>::Max())
		{
			FSimEvent E;
			E.Type = EventIgnite;
			E.PosM = Wildfire::CellCenterM(Scenario.Ignitions[F].X, Scenario.Ignitions[F].Y);
			E.Cell = Window.Index(Scenario.Ignitions[F].X, Scenario.Ignitions[F].Y);
			LastEventsList.Add(E);
		}
	}
	Totals.BurningHa = Fire.NumBurning() * Wildfire::CellAreaHa;
	RefreshThreat();
	RefreshNearArrival();
	UpdateForecast();
	bReady = true;
	UE_LOG(LogWildfireSim, Log, TEXT("Episode %s seed %d: wind %.1f m/s from %.0f deg, moisture %d, start %.2f h, alarm after %d min, %d fire(s), %d burning"),
		*Scenario.TileId, Scenario.Seed, WindSpeed, WindFrom, Scenario.MoistureClass, Scenario.StartHour, AlarmMinutes,
		Scenario.Ignitions.Num(), Fire.NumBurning());
	return true;
}

void FWildfireSimulation::BuildUnits()
{
	Units.Reset();
	int32 Counts[3] = {0, 0, 0};
	for (int32 Slot = 0; Slot < Fleet.Num(); ++Slot)
	{
		const EUnitType Type = Fleet[Slot];
		TUniquePtr<FWildfireUnit> Unit;
		switch (Type)
		{
		case EUnitType::Heli:
		{
			Unit = MakeUnique<FHelicopter>();
			Unit->Pos = Scenario.HeliBase;
			Unit->WaterCapacity = Config.Heli.BucketL;
			Unit->Water = 0.f; // the bucket is filled at the dip site
			break;
		}
		case EUnitType::Crew:
			Unit = MakeUnique<FEngineCrew>();
			Unit->Pos = Scenario.CrewStation;
			Unit->WaterCapacity = Config.Crew.TankL;
			Unit->Water = Config.Crew.TankL;
			break;
		case EUnitType::Drone:
			Unit = MakeUnique<FScoutDrone>();
			Unit->Pos = Scenario.Staging;
			break;
		}
		Unit->Type = Type;
		Unit->Slot = Slot;
		Unit->Id = FString::Printf(TEXT("%s_%d"), Wildfire::UnitTypeName(Type), ++Counts[(int32)Type]);
		Unit->Energy = 1.f;
		Unit->TurnoutLeft = Scenario.TurnoutMin.IsValidIndex(Slot) ? Scenario.TurnoutMin[Slot] : 0.f;
		Unit->OrderMode = SafeMode(Type);
		Units.Add(MoveTemp(Unit));
	}
}

// ------------------------------------------------------------------------------------------ clock

float FWildfireSimulation::HourOfDay() const
{
	const float H = FMath::Fmod(Scenario.StartHour + Now / 60.f, 24.f);
	return H < 0.f ? H + 24.f : H;
}

bool FWildfireSimulation::IsHeliNight() const
{
	const float H = HourOfDay();
	return H >= Config.Heli.NightStartHour || H < Config.Heli.NightEndHour;
}

int32 FWildfireSimulation::CurrentMoistureClass() const
{
	// Daily cycle (§5.3): one class drier in the afternoon, one class wetter at night.
	const FFireConfig& F = Config.Fire;
	const float H = HourOfDay();
	int32 Class = Scenario.MoistureClass;
	if (H >= F.AfternoonStartHour && H < F.AfternoonEndHour)
	{
		--Class;
	}
	else if (H >= F.NightStartHour || H < F.NightEndHour)
	{
		++Class;
	}
	return FMath::Clamp(Class, 0, F.MoistureClasses.Num() - 1);
}

void FWildfireSimulation::UpdateWeather()
{
	if (Scenario.WindShiftAtMin >= 0.f && !bWindShifted && Now >= Scenario.WindShiftAtMin)
	{
		bWindShifted = true;
		WindFrom = WrapDeg(WindFrom + Scenario.WindShiftDeltaDeg);
		FSimEvent E;
		E.Type = EventWindShift;
		E.Liters = Scenario.WindShiftDeltaDeg;
		InjectedEvents.Add(E);
	}
	Fire.SetWeather(WindSpeed, WindFrom, CurrentMoistureClass());
}

void FWildfireSimulation::UpdateForecast()
{
	float From = WindFrom;
	if (Scenario.WindShiftAtMin >= 0.f && !bWindShifted && Scenario.WindShiftAtMin <= Now + 60.f)
	{
		From += Scenario.WindShiftDeltaDeg; // the shift is coming within the hour
	}
	ForecastFrom = WrapDeg(From + Config.Scenario.ForecastDirSigmaDeg * Gaussian(WeatherRng));
	ForecastSpeed = FMath::Max(0.f, WindSpeed + Config.Scenario.ForecastSpeedSigmaMps * Gaussian(WeatherRng));
}

void FWildfireSimulation::RefreshNearArrival()
{
	// Bounded Dijkstra (3 x the crews' safety margin): cheap, and exact along the path's own fuels.
	Wildfire::ComputeThreat(Window, Fire, Now, Config.Fire.Water.WetDurationMin, 3.f * Config.Crew.SafetyArrivalMin,
		NearArrival, NearThreatScratch);
	NearArrivalAt = Now;
}

void FWildfireSimulation::RefreshThreat()
{
	Wildfire::ComputeThreat(Window, Fire, Now, Config.Fire.Water.WetDurationMin, Config.Fire.ThreatHorizonMin, ArrivalMin, Threat);
	ThreatComputedAt = Now;
}

FUnitWorld FWildfireSimulation::MakeWorld()
{
	FUnitWorld W;
	W.Terrain = &Window;
	W.Fire = &Fire;
	W.Config = &Config;
	W.Threat = &Threat;
	W.ArrivalMin = &NearArrival;
	W.ArrivalComputedAt = NearArrivalAt;
	W.Rng = &UnitRng;
	W.Now = Now;
	W.HourOfDay = HourOfDay();
	W.bHeliNight = IsHeliNight();
	W.WindMps = WindSpeed;
	W.WindFromDeg = WindFrom;
	W.HeliBase = Scenario.HeliBase;
	W.CrewStation = Scenario.CrewStation;
	W.Staging = Scenario.Staging;
	W.DipSites = Scenario.DipSites;
	W.WaterPoints = Scenario.WaterPoints;
	W.SeenTime = &SeenTime;
	return W;
}

// ------------------------------------------------------------------------------------------ actions

bool FWildfireSimulation::IsModeLegal(int32 Slot, int32 Mode) const
{
	if (!Units.IsValidIndex(Slot) || Mode < 0 || Mode >= Wildfire::NumModes(Fleet[Slot]))
	{
		return false;
	}
	FUnitWorld W;
	W.Config = &Config;
	W.bHeliNight = IsHeliNight();
	return Units[Slot]->IsModeAllowed(Mode, W);
}

void FWildfireSimulation::ActionMask(TArray<uint8>& Out) const
{
	Out.Reset();
	for (int32 Slot = 0; Slot < Fleet.Num(); ++Slot)
	{
		for (int32 S = 0; S < Wildfire::NumSectors; ++S)
		{
			Out.Add(1);
		}
		for (int32 M = 0; M < Wildfire::NumModes(Fleet[Slot]); ++M)
		{
			Out.Add(IsModeLegal(Slot, M) ? 1 : 0);
		}
	}
}

void FWildfireSimulation::ApplyAction(const TArray<int32>& Action)
{
	if (Action.Num() != Nvec.Num())
	{
		UE_LOG(LogWildfireSim, Warning, TEXT("Action has %d entries, expected %d: ignored"), Action.Num(), Nvec.Num());
		return;
	}
	FUnitWorld World = MakeWorld();
	for (int32 Slot = 0; Slot < Units.Num(); ++Slot)
	{
		const int32 Sector = FMath::Clamp(Action[2 * Slot], 0, Wildfire::NumSectors - 1);
		int32 Mode = Action[2 * Slot + 1];
		if (!IsModeLegal(Slot, Mode))
		{
			Mode = SafeMode(Fleet[Slot]); // masked action: fall back to standing down
		}
		Units[Slot]->GiveOrder(Sector, Mode, World);
	}
}

// --------------------------------------------------------------------------------------------- step

void FWildfireSimulation::AdvanceMinute()
{
	if (!bReady || bEpisodeOver)
	{
		return;
	}
	TArray<FSimEvent> Events = MoveTemp(InjectedEvents);
	InjectedEvents.Reset();

	// Scheduled fires (2nd / 3rd ignition).
	for (int32 F = 0; F < PendingIgnitionAt.Num(); ++F)
	{
		if (PendingIgnitionAt[F] <= Now)
		{
			const FIntPoint& P = Scenario.Ignitions[F];
			const int32 Cell = Window.Index(P.X, P.Y);
			if (Fire.Ignite(Cell, Now))
			{
				FSimEvent E;
				E.Type = EventIgnite;
				E.PosM = Wildfire::CellCenterM(P.X, P.Y);
				E.Cell = Cell;
				Events.Add(E);
			}
			PendingIgnitionAt[F] = TNumericLimits<float>::Max();
		}
	}

	UpdateWeather();
	Events.Append(InjectedEvents); // a wind shift raised by UpdateWeather
	InjectedEvents.Reset();

	// Units act on the fire as it is at the start of the minute, then the fire moves.
	RefreshNearArrival();
	FUnitWorld World = MakeWorld();
	World.Events = &Events;
	for (TUniquePtr<FWildfireUnit>& Unit : Units)
	{
		Unit->Tick(World, 1.f);
	}
	Fire.Advance(Now, 1.f);

	// Safety outcome: a crew standing in a burning cell is caught (the C_crew term).
	for (TUniquePtr<FWildfireUnit>& Unit : Units)
	{
		if (Unit->Type == EUnitType::Crew && static_cast<FEngineCrew*>(Unit.Get())->CheckCaught(World))
		{
			++DecisionCrewsCaught;
			++Totals.CrewsCaught;
		}
	}

	CollectMinute(Events, World);
	Now += 1.f;
	++MinutesIntoDecision;
	LastChanged = Fire.ConsumeChanges();
	LastEventsList = MoveTemp(Events);
}

void FWildfireSimulation::CollectMinute(TArray<FSimEvent>& Events, const FUnitWorld& World)
{
	for (const FSpotFire& Spot : Fire.SpotsLastStep())
	{
		FSimEvent E;
		E.Type = EventSpot;
		E.PosM = FVector2D((Spot.ToCell % Window.Width + 0.5f) * Window.CellM, (Spot.ToCell / Window.Width + 0.5f) * Window.CellM);
		E.Cell = Spot.ToCell;
		Events.Add(E);
	}
	Totals.SpotFires += Fire.SpotsLastStep().Num();

	for (int32 Cell : Fire.BurnedOutLastStep())
	{
		DecisionValueLost += Window.Value[Cell];
		Totals.ValueLost += Window.Value[Cell];
		Totals.BurnedHa += Wildfire::CellAreaHa;
	}
	Totals.WaterUsedL += World.WaterUsedL;
	Totals.FlightMin += World.FlightMin;
	Totals.CrewMin += World.CrewMin;
	Totals.BurningHa = Fire.NumBurning() * Wildfire::CellAreaHa;
	DecisionFlightMin += World.FlightMin;

	// Partial observability (v2): the commander only learns the state of cells a drone sees.
	if (Config.Scenario.bPartialObservability)
	{
		for (int32 I = 0; I < SeenTime.Num(); ++I)
		{
			if (SeenTime[I] >= Now)
			{
				KnownState[I] = Fire.States()[I];
			}
		}
	}
}

bool FWildfireSimulation::IsFireOut() const
{
	if (Fire.NumBurning() > 0)
	{
		return false;
	}
	for (float At : PendingIgnitionAt)
	{
		if (At != TNumericLimits<float>::Max())
		{
			return false; // a scheduled fire has not started yet
		}
	}
	return true;
}

FWildfireStepResult FWildfireSimulation::FinishDecision()
{
	FWildfireStepResult R;
	const FRewardConfig& Rw = Config.Reward;
	R.bTerminated = IsFireOut();
	++Decision;
	R.bTruncated = !R.bTerminated && Decision >= Wildfire::EpisodeMaxDecisions;

	// Reward = -(value lost + C_crew x caught + c_fly x flight min - B_out x [fire out]) / V_norm. Outcomes only.
	R.ValueLostTerm = DecisionValueLost;
	R.CrewTerm = Rw.CrewCaughtPenalty * DecisionCrewsCaught;
	R.FlightTerm = Rw.HeliFlightMinCost * DecisionFlightMin;
	R.FireOutTerm = R.bTerminated ? Rw.FireOutBonus : 0.0;
	R.Reward = -(R.ValueLostTerm + R.CrewTerm + R.FlightTerm - R.FireOutTerm) / Rw.ValueNorm;

	Totals.EpisodeReturn += R.Reward;
	Totals.bFireOut = R.bTerminated;
	if (R.bTruncated)
	{
		// D10: still-burning cells are reported, not added to the reward (PPO bootstraps them).
		Totals.BurningAtCutoffHa = Fire.NumBurning() * Wildfire::CellAreaHa;
		Totals.ValueAtRiskAtCutoff = 0.f;
		for (int32 Cell : Fire.BurningCells())
		{
			Totals.ValueAtRiskAtCutoff += Window.Value[Cell];
		}
	}
	bEpisodeOver = R.bTerminated || R.bTruncated;

	DecisionValueLost = 0.0;
	DecisionFlightMin = 0.0;
	DecisionCrewsCaught = 0;
	MinutesIntoDecision = 0;
	RefreshThreat();
	UpdateForecast();
	R.Info = Totals;
	return R;
}

FWildfireStepResult FWildfireSimulation::Step(const TArray<int32>& Action)
{
	if (!bReady || bEpisodeOver)
	{
		UE_LOG(LogWildfireSim, Warning, TEXT("Step called on a finished episode; call Reset first"));
		FWildfireStepResult R;
		R.bTerminated = Totals.bFireOut;
		R.bTruncated = !Totals.bFireOut;
		R.Info = Totals;
		return R;
	}
	ApplyAction(Action);
	for (int32 M = 0; M < Wildfire::DecisionEveryMin; ++M)
	{
		AdvanceMinute();
		if (IsFireOut())
		{
			break;
		}
	}
	return FinishDecision();
}

// --------------------------------------------------------------------------------------- observation

void FWildfireSimulation::BuildObservation(FWildfireObservation& Out) const
{
	using namespace Wildfire;
	const int32 N = Window.Num();
	Out.Grid.SetNumZeroed(NumChannels * N);
	float* G = Out.Grid.GetData();
	auto Ch = [G, N](EObsChannel C) { return G + (int32)C * N; };

	const bool bPartial = Config.Scenario.bPartialObservability;
	const TArray<uint8>& States = bPartial ? KnownState : Fire.States();
	float ElevMin = TNumericLimits<float>::Max();
	float ElevMax = -TNumericLimits<float>::Max();
	for (float E : Window.Elevation)
	{
		ElevMin = FMath::Min(ElevMin, E);
		ElevMax = FMath::Max(ElevMax, E);
	}
	const float ElevRange = FMath::Max(1.f, ElevMax - ElevMin);
	const float LogValueMax = FMath::Loge(1.f + 100.f);

	for (int32 I = 0; I < N; ++I)
	{
		const ECellState S = (ECellState)States[I];
		Ch(EObsChannel::Burning)[I] = S == ECellState::Burning ? 1.f : 0.f;
		Ch(EObsChannel::Burned)[I] = S == ECellState::Burned ? 1.f : 0.f;
		Ch(EObsChannel::Wet)[I] = Fire.WetFraction(I, Now);
		Ch(EObsChannel::Firebreak)[I] = Fire.GetState(I) == ECellState::Firebreak ? 1.f : 0.f;
		Ch(EObsChannel::NonFuel)[I] = Fire.GetState(I) == ECellState::NonFuel ? 1.f : 0.f;
		Ch(EObsChannel::SpreadPotential)[I] = FMath::Min(1.f, Fire.HeadRos(I) / Config.Fire.RosNormMPerMin);
		Ch(EObsChannel::Elevation)[I] = (Window.Elevation[I] - ElevMin) / ElevRange;
		Ch(EObsChannel::Slope)[I] = FMath::Min(1.f, Window.TanSlope[I]);
		Ch(EObsChannel::Value)[I] = FMath::Loge(1.f + FMath::Max(0.f, Window.Value[I])) / LogValueMax;
		Ch(EObsChannel::Threat)[I] = Threat.IsValidIndex(I) ? Threat[I] : 0.f;
		Ch(EObsChannel::Seen)[I] = bPartial ? (SeenTime[I] >= 0.f ? 1.f : 0.f) : 1.f;
	}
	for (const TUniquePtr<FWildfireUnit>& U : Units)
	{
		int32 R, C;
		if (U->bAvailable && Window.CellAt(U->Pos, R, C))
		{
			const EObsChannel Channel = U->Type == EUnitType::Heli ? EObsChannel::HeliPos
				: U->Type == EUnitType::Crew ? EObsChannel::CrewPos : EObsChannel::DronePos;
			Ch(Channel)[Window.Index(R, C)] = 1.f;
		}
	}

	// Status vector, in the contract's field order.
	Out.Vec.Reset(VecSize(Units.Num()));
	const float Hour = HourOfDay();
	const float Angle = 2.f * PI * Hour / 24.f;
	const bool bNight = IsHeliNight();
	const float MinToDark = bNight ? 0.f : FMath::Fmod(Config.Heli.NightStartHour - Hour + 24.f, 24.f) * 60.f;
	const float WindNorm = FMath::Max(1.f, Config.Scenario.WindSpeedMps.Y);
	const float WindRad = FMath::DegreesToRadians(WindFrom);
	const float ForecastRad = FMath::DegreesToRadians(ForecastFrom);
	Out.Vec.Add(FMath::Sin(Angle));
	Out.Vec.Add(FMath::Cos(Angle));
	Out.Vec.Add(bNight ? 1.f : 0.f);
	Out.Vec.Add(FMath::Clamp(MinToDark / 720.f, 0.f, 1.f));
	Out.Vec.Add(WindSpeed / WindNorm);
	Out.Vec.Add(FMath::Sin(WindRad));
	Out.Vec.Add(FMath::Cos(WindRad));
	Out.Vec.Add(ForecastSpeed / WindNorm);
	Out.Vec.Add(FMath::Sin(ForecastRad));
	Out.Vec.Add(FMath::Cos(ForecastRad));
	for (int32 M = 1; M <= NumMoistureScenarios; ++M)
	{
		Out.Vec.Add(Scenario.MoistureClass == M ? 1.f : 0.f);
	}
	for (const TUniquePtr<FWildfireUnit>& U : Units)
	{
		Out.Vec.Add(U->bAvailable ? 1.f : 0.f);
		Out.Vec.Add(FMath::Clamp(U->Pos.X / WindowSizeM, 0.f, 1.f));
		Out.Vec.Add(FMath::Clamp(U->Pos.Y / WindowSizeM, 0.f, 1.f));
		for (int32 S = 0; S < 5; ++S)
		{
			Out.Vec.Add((int32)U->Status == S ? 1.f : 0.f);
		}
		Out.Vec.Add(U->WaterCapacity > 0.f ? U->Water / U->WaterCapacity : 0.f);
		Out.Vec.Add(U->Type == EUnitType::Crew ? 1.f : U->Energy);
		Out.Vec.Add(U->OrderSector / float(NumSectors - 1));
		Out.Vec.Add(U->OrderMode / float(FMath::Max(1, NumModes(U->Type) - 1)));
	}
	ActionMask(Out.Mask);
}

// ------------------------------------------------------------------------------------- live control

bool FWildfireSimulation::IgniteCell(int32 Row, int32 Col)
{
	if (!bReady || !Window.InBounds(Row, Col))
	{
		return false;
	}
	const int32 Cell = Window.Index(Row, Col);
	if (!Fire.Ignite(Cell, Now))
	{
		return false;
	}
	FSimEvent E;
	E.Type = EventIgnite;
	E.PosM = Wildfire::CellCenterM(Row, Col);
	E.Cell = Cell;
	InjectedEvents.Add(E);
	if (bEpisodeOver && Decision < Wildfire::EpisodeMaxDecisions)
	{
		bEpisodeOver = false; // a new fire re-opens an episode that ended early
	}
	return true;
}

void FWildfireSimulation::SetWind(float SpeedMps, float FromDeg)
{
	WindSpeed = FMath::Max(0.f, SpeedMps);
	WindFrom = WrapDeg(FromDeg);
	FSimEvent E;
	E.Type = EventWindShift;
	InjectedEvents.Add(E);
	Fire.SetWeather(WindSpeed, WindFrom, CurrentMoistureClass());
	UpdateForecast();
}

void FWildfireSimulation::ShiftWind(float DeltaDeg)
{
	SetWind(WindSpeed, WindFrom + DeltaDeg);
}
