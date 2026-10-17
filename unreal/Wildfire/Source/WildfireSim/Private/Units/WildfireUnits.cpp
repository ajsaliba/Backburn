#include "Units/WildfireUnits.h"

#include "Fire/FireGrid.h"
#include "Map/WildfireTerrain.h"
#include "WildfireLog.h"

namespace
{
	constexpr int32 MaxActionsPerTick = 32; // guard against zero-time loops
	constexpr float Epsilon = 1e-5f;
	const FName EventDrop(TEXT("drop"));
	const FName EventSpray(TEXT("spray"));
	const FName EventFirebreak(TEXT("firebreak"));
	const FName EventCaught(TEXT("caught"));

	float GaussianDraw(FRandomStream& Rng)
	{
		const float U1 = FMath::Max(Rng.FRand(), 1e-7f);
		return FMath::Sqrt(-2.f * FMath::Loge(U1)) * FMath::Cos(2.f * PI * Rng.FRand());
	}

	FVector2D CellCenter(const FWildfireTerrain& T, int32 Cell)
	{
		return FVector2D((Cell % T.Width + 0.5f) * T.CellM, (Cell / T.Width + 0.5f) * T.CellM);
	}

	void AddEvent(FUnitWorld& World, FName Type, const FVector2D& Pos, float Liters, const FString& Unit, int32 Cell)
	{
		if (World.Events)
		{
			FSimEvent E;
			E.Type = Type;
			E.PosM = Pos;
			E.Liters = Liters;
			E.UnitId = Unit;
			E.Cell = Cell;
			World.Events->Add(E);
		}
	}
}

// ------------------------------------------------------------------------------------------- world

FVector2D FUnitWorld::NearestOf(const TArray<FVector2D>& Points, const FVector2D& From) const
{
	FVector2D Best = From;
	float BestD = TNumericLimits<float>::Max();
	for (const FVector2D& P : Points)
	{
		const float D = FVector2D::DistSquared(P, From);
		if (D < BestD)
		{
			BestD = D;
			Best = P;
		}
	}
	return Best;
}

float FUnitWorld::ArrivalFromNow(int32 Cell) const
{
	if (!ArrivalMin || !ArrivalMin->IsValidIndex(Cell) || (*ArrivalMin)[Cell] > 1.0e6f)
	{
		return TNumericLimits<float>::Max();
	}
	return (*ArrivalMin)[Cell] - (Now - ArrivalComputedAt);
}

FVector2D FUnitWorld::WindDownM() const
{
	const float To = FMath::DegreesToRadians(WindFromDeg + 180.f);
	return FVector2D(FMath::Sin(To), -FMath::Cos(To));
}

// -------------------------------------------------------------------------------------------- base

void FWildfireUnit::GiveOrder(int32 Sector, int32 Mode, FUnitWorld& World)
{
	if (bHasOrder && Sector == OrderSector && Mode == OrderMode)
	{
		return; // same order = keep doing it
	}
	OrderSector = FMath::Clamp(Sector, 0, Wildfire::NumSectors - 1);
	OrderMode = FMath::Clamp(Mode, 0, Wildfire::NumModes(Type) - 1);
	bHasOrder = true;
	if (bAvailable)
	{
		OnNewOrder(World);
	}
}

bool FWildfireUnit::MoveStraight(const FVector2D& Target, float SpeedMPerMin, float& Budget)
{
	const FVector2D Delta = Target - Pos;
	const float Dist = Delta.Size();
	if (Dist < 0.01f)
	{
		Pos = Target;
		return true;
	}
	HeadingDeg = FMath::RadiansToDegrees(FMath::Atan2(Delta.X, -Delta.Y));
	const float Speed = FMath::Max(SpeedMPerMin, 1e-3f);
	const float Needed = Dist / Speed;
	if (Needed <= Budget)
	{
		Pos = Target;
		Budget -= Needed;
		return true;
	}
	Pos += Delta / Dist * Speed * Budget;
	Budget = 0.f;
	return false;
}

bool FWildfireUnit::FollowRoute(float& Budget)
{
	while (Route.Num() > 0 && Budget > Epsilon)
	{
		if (!MoveStraight(Route[0].To, Route[0].SpeedMPerMin, Budget))
		{
			return false;
		}
		Route.RemoveAt(0);
	}
	return Route.Num() == 0;
}

// -------------------------------------------------------------------------------------- helicopter

bool FHelicopter::IsModeAllowed(int32 Mode, const FUnitWorld& World) const
{
	// Helicopters cannot fly after dark: only HOLD (stand down at the base) is possible.
	return !World.bHeliNight || Mode == (int32)EHeliMode::Hold;
}

float FHelicopter::MinutesToBase(const FUnitWorld& World) const
{
	return FVector2D::Distance(Pos, World.HeliBase) / (World.Config->Heli.SpeedKmPerMin * 1000.f);
}

bool FHelicopter::PickDropTarget(const FUnitWorld& World, int32 Sector, FVector2D& OutIntended)
{
	const FWildfireTerrain& T = *World.Terrain;
	const FFireGrid& Fire = *World.Fire;
	int32 R0, R1, C0, C1;
	Wildfire::SectorBounds(Sector, R0, R1, C0, C1);

	TArray<int32> Candidates;
	for (int32 Cell : Fire.BurningCells())
	{
		const int32 R = Cell / T.Width;
		const int32 C = Cell % T.Width;
		if (R >= R0 && R < R1 && C >= C0 && C < C1 && Fire.GetState(Cell) == ECellState::Burning)
		{
			Candidates.Add(Cell);
		}
	}
	if (Candidates.Num() == 0)
	{
		return false;
	}

	// The most-threatened asset: highest value x threat among valuable cells not yet burning.
	int32 Asset = INDEX_NONE;
	float BestScore = 0.f;
	if (World.Threat)
	{
		for (int32 I = 0; I < T.Num(); ++I)
		{
			const ECellState S = Fire.GetState(I);
			if (T.Value[I] >= 20.f && (S == ECellState::Unburned || S == ECellState::Wet))
			{
				const float Score = T.Value[I] * (*World.Threat)[I];
				if (Score > BestScore)
				{
					BestScore = Score;
					Asset = I;
				}
			}
		}
	}

	int32 Target = Candidates[0];
	FVector2D Ahead = World.WindDownM();
	if (Asset != INDEX_NONE)
	{
		// Burning cell closest to that asset; aim toward it ("slightly ahead of the front").
		const FVector2D AssetPos = CellCenter(T, Asset);
		float BestD = TNumericLimits<float>::Max();
		for (int32 Cell : Candidates)
		{
			const float D = FVector2D::DistSquared(CellCenter(T, Cell), AssetPos);
			if (D < BestD)
			{
				BestD = D;
				Target = Cell;
			}
		}
		const FVector2D ToAsset = AssetPos - CellCenter(T, Target);
		Ahead = ToAsset.Size() > 1.f ? ToAsset.GetSafeNormal() : Ahead;
	}
	else
	{
		// No asset threatened: hit the head of the fire (fastest burning cell), aiming downwind of it.
		float BestRos = -1.f;
		for (int32 Cell : Candidates)
		{
			if (Fire.HeadRos(Cell) > BestRos)
			{
				BestRos = Fire.HeadRos(Cell);
				Target = Cell;
			}
		}
	}
	// 0.4 cell: the leading edge of the burning cell, so the aim error spreads water over it and the cell ahead.
	OutIntended = CellCenter(T, Target) + Ahead * (0.4f * T.CellM);
	return true;
}

void FHelicopter::OnNewOrder(FUnitWorld& World)
{
	switch ((EHeliMode)OrderMode)
	{
	case EHeliMode::Drop:
		if (Phase == EPhase::Standby || Phase == EPhase::ToStandby || Phase == EPhase::Searching || Phase == EPhase::ToBase)
		{
			if (Phase != EPhase::ToBase || (!World.bHeliNight && Energy > 0.5f))
			{
				Phase = Water > 0.f ? EPhase::ToSector : EPhase::ToDip;
			}
		}
		break;
	case EHeliMode::Refill:
		if (Phase == EPhase::ToSector || Phase == EPhase::Searching || Phase == EPhase::Standby || Phase == EPhase::ToStandby)
		{
			Phase = Water < WaterCapacity ? EPhase::ToDip : EPhase::ToStandby;
		}
		break;
	case EHeliMode::Hold:
		if (Phase == EPhase::ToSector || Phase == EPhase::Searching || Phase == EPhase::ToDip || Phase == EPhase::Standby || Phase == EPhase::ToStandby)
		{
			Phase = EPhase::ToBase;
		}
		break;
	}
}

void FHelicopter::StartAfterBase(FUnitWorld& World)
{
	if (OrderMode == (int32)EHeliMode::Drop)
	{
		Phase = Water > 0.f ? EPhase::ToSector : EPhase::ToDip;
	}
	else if (OrderMode == (int32)EHeliMode::Refill)
	{
		Phase = EPhase::ToDip;
	}
}

void FHelicopter::ReleaseWater(FUnitWorld& World)
{
	const FHeliConfig& Cfg = World.Config->Heli;
	const FVector2D Landing = IntendedPoint + FVector2D(GaussianDraw(*World.Rng), GaussianDraw(*World.Rng)) * Cfg.AimErrorSigmaM;
	int32 R, C;
	int32 Cell = INDEX_NONE;
	if (World.Terrain->CellAt(Landing, R, C))
	{
		Cell = World.Terrain->Index(R, C);
		World.Fire->ApplyWater(Cell, Water * Cfg.DeliveryEfficiency, World.Now);
	}
	AddEvent(World, EventDrop, Landing, Water, Id, Cell);
	World.WaterUsedL += Water;
	Water = 0.f;
	++DropsMade;
}

void FHelicopter::Tick(FUnitWorld& World, float Dt)
{
	const FHeliConfig& Cfg = World.Config->Heli;
	const float Speed = Cfg.SpeedKmPerMin * 1000.f;
	float Budget = Dt;

	for (int32 Step = 0; Step < MaxActionsPerTick && Budget > Epsilon; ++Step)
	{
		bAirborne = Phase != EPhase::AtBase && Phase != EPhase::Refueling && Phase != EPhase::Standby;

		// Overrides: dusk sends everyone home; low fuel too.
		if (Phase != EPhase::ToBase && Phase != EPhase::AtBase && Phase != EPhase::Refueling)
		{
			const bool bLowFuel = bAirborne && Energy * Cfg.EnduranceMin < MinutesToBase(World) + Cfg.FuelReserveMin;
			if (World.bHeliNight || bLowFuel)
			{
				Phase = EPhase::ToBase;
			}
		}

		const float Before = Budget;
		switch (Phase)
		{
		case EPhase::AtBase:
			WorkSector = INDEX_NONE;
			if (TurnoutLeft > 0.f)
			{
				const float Use = FMath::Min(Budget, TurnoutLeft);
				TurnoutLeft -= Use;
				Budget -= Use;
				Status = EUnitStatus::Idle;
			}
			else if (World.bHeliNight)
			{
				Status = EUnitStatus::Grounded;
				Budget = 0.f;
			}
			else if (bHasOrder && OrderMode != (int32)EHeliMode::Hold)
			{
				StartAfterBase(World);
			}
			else
			{
				Status = EUnitStatus::Idle;
				Budget = 0.f;
			}
			break;

		case EPhase::ToSector:
			Status = EUnitStatus::Traveling;
			WorkSector = OrderSector;
			if (PickDropTarget(World, OrderSector, IntendedPoint))
			{
				// Release upwind so the drift carries the water onto the intended point.
				ReleasePoint = IntendedPoint - World.WindDownM() * (Cfg.DriftMPerMps * World.WindMps);
				WorkTarget = IntendedPoint;
				if (MoveStraight(ReleasePoint, Speed, Budget))
				{
					Phase = EPhase::Dropping;
					PhaseLeft = Cfg.DropMin;
				}
			}
			else
			{
				WorkTarget = Wildfire::SectorCenterM(OrderSector);
				if (MoveStraight(WorkTarget, Speed, Budget))
				{
					Phase = EPhase::Searching;
				}
			}
			break;

		case EPhase::Searching:
			Status = EUnitStatus::Working;
			if (PickDropTarget(World, OrderSector, IntendedPoint))
			{
				Phase = EPhase::ToSector;
			}
			else
			{
				Budget = 0.f; // hover over the sector, waiting for flames
			}
			break;

		case EPhase::Dropping:
		{
			Status = EUnitStatus::Working;
			const float Use = FMath::Min(Budget, PhaseLeft);
			PhaseLeft -= Use;
			Budget -= Use;
			if (PhaseLeft <= Epsilon)
			{
				ReleaseWater(World);
				Phase = OrderMode == (int32)EHeliMode::Hold ? EPhase::ToBase : EPhase::ToDip;
			}
			break;
		}

		case EPhase::ToDip:
		{
			Status = EUnitStatus::Traveling;
			WorkTarget = World.NearestOf(World.DipSites, Pos);
			if (MoveStraight(WorkTarget, Speed, Budget))
			{
				Phase = EPhase::Filling;
				PhaseLeft = Cfg.FillMin;
			}
			break;
		}

		case EPhase::Filling:
		{
			Status = EUnitStatus::Refilling;
			const float Use = FMath::Min(Budget, PhaseLeft);
			PhaseLeft -= Use;
			Budget -= Use;
			if (PhaseLeft <= Epsilon)
			{
				Water = WaterCapacity;
				Phase = OrderMode == (int32)EHeliMode::Drop ? EPhase::ToSector
					: OrderMode == (int32)EHeliMode::Refill ? EPhase::ToStandby
					: EPhase::ToBase;
			}
			break;
		}

		case EPhase::ToStandby:
			// REFILL (D11): with a full bucket, fly to the ordered sector and land there, ready.
			Status = EUnitStatus::Traveling;
			WorkSector = OrderSector;
			WorkTarget = Wildfire::SectorCenterM(OrderSector);
			if (MoveStraight(WorkTarget, Speed, Budget))
			{
				Phase = EPhase::Standby;
			}
			break;

		case EPhase::Standby:
			Status = EUnitStatus::Idle;
			if (OrderMode == (int32)EHeliMode::Drop)
			{
				Phase = Water > 0.f ? EPhase::ToSector : EPhase::ToDip;
			}
			else if (OrderMode == (int32)EHeliMode::Hold)
			{
				Phase = EPhase::ToBase;
			}
			else
			{
				Budget = 0.f; // landed in the sector, bucket full, no flight cost
			}
			break;

		case EPhase::ToBase:
			Status = EUnitStatus::Traveling;
			WorkTarget = World.HeliBase;
			if (MoveStraight(World.HeliBase, Speed, Budget))
			{
				// Top up the tank when it is below half; otherwise ready again at once.
				if (Energy < 0.5f)
				{
					Phase = EPhase::Refueling;
					PhaseLeft = Cfg.RefuelMin;
				}
				else
				{
					Phase = EPhase::AtBase;
				}
			}
			break;

		case EPhase::Refueling:
		{
			Status = EUnitStatus::Refilling;
			const float Use = FMath::Min(Budget, PhaseLeft);
			PhaseLeft -= Use;
			Budget -= Use;
			if (PhaseLeft <= Epsilon)
			{
				Energy = 1.f;
				Phase = EPhase::AtBase;
			}
			break;
		}
		}

		// Flight time costs fuel and is counted for the reward (c_fly).
		if (bAirborne)
		{
			const float Used = Before - Budget;
			World.FlightMin += Used;
			Energy = FMath::Max(0.f, Energy - Used / Cfg.EnduranceMin);
		}
	}
	bAirborne = Phase != EPhase::AtBase && Phase != EPhase::Refueling && Phase != EPhase::Standby;
}

FString FHelicopter::TaskLabel() const
{
	switch (Phase)
	{
	case EPhase::AtBase: return TurnoutLeft > 0.f ? TEXT("turnout at helibase") : TEXT("at helibase");
	case EPhase::ToSector: return FString::Printf(TEXT("flying to sector %d"), OrderSector);
	case EPhase::Searching: return FString::Printf(TEXT("over sector %d, no flames"), OrderSector);
	case EPhase::Dropping: return TEXT("dropping water");
	case EPhase::ToDip: return TEXT("to dip site");
	case EPhase::Filling: return TEXT("filling bucket");
	case EPhase::ToStandby: return FString::Printf(TEXT("to standby in sector %d"), OrderSector);
	case EPhase::Standby: return FString::Printf(TEXT("standby (landed) in sector %d"), OrderSector);
	case EPhase::ToBase: return TEXT("returning to base");
	case EPhase::Refueling: return TEXT("refueling");
	default: return TEXT("");
	}
}

// ----------------------------------------------------------------------------------------- crew

bool FEngineCrew::IsModeAllowed(int32 Mode, const FUnitWorld& World) const
{
	return !bCaught || Mode == (int32)ECrewMode::Retreat;
}

int32 FEngineCrew::DistanceToFire(const FUnitWorld& World, const FVector2D& PosM, int32 MaxCells) const
{
	const FWildfireTerrain& T = *World.Terrain;
	const int32 Col = FMath::FloorToInt(PosM.X / T.CellM);
	const int32 Row = FMath::FloorToInt(PosM.Y / T.CellM);
	int32 Best = MaxCells + 1;
	for (int32 Dr = -MaxCells; Dr <= MaxCells; ++Dr)
	{
		for (int32 Dc = -MaxCells; Dc <= MaxCells; ++Dc)
		{
			const int32 D = FMath::Max(FMath::Abs(Dr), FMath::Abs(Dc));
			if (D < Best && T.InBounds(Row + Dr, Col + Dc)
				&& World.Fire->GetState(T.Index(Row + Dr, Col + Dc)) == ECellState::Burning)
			{
				Best = D;
			}
		}
	}
	return Best;
}

bool FEngineCrew::FireWithin(const FUnitWorld& World, int32 Cells) const
{
	return DistanceToFire(World, Pos, Cells) <= Cells;
}

bool FEngineCrew::RouteAheadSafe(const FUnitWorld& World) const
{
	// The next ~2 minutes of the route: at every point we must arrive before the flames do
	// (with the full safety margin on normal trips, half a minute when escaping).
	const FWildfireTerrain& T = *World.Terrain;
	const float Margin = Goal == EGoal::Escape ? 0.5f : World.Config->Crew.SafetyArrivalMin;
	FVector2D From = Pos;
	float Eta = 0.f;
	for (int32 K = 0; K < Route.Num() && Eta < 2.f; ++K)
	{
		Eta += FVector2D::Distance(From, Route[K].To) / FMath::Max(Route[K].SpeedMPerMin, 1.f);
		From = Route[K].To;
		int32 R, C;
		if (T.CellAt(Route[K].To, R, C) && World.ArrivalFromNow(T.Index(R, C)) < Eta + Margin)
		{
			return false;
		}
	}
	return true;
}

bool FEngineCrew::InDanger(const FUnitWorld& World) const
{
	// LCES: get out when the fire is close OR is predicted to arrive soon (fast heads cover 2 cells in < 1 min).
	// The arrival field is recomputed every minute, so it follows spot fires and moisture changes.
	const FCrewConfig& Cfg = World.Config->Crew;
	int32 R, C;
	if (!World.Terrain->CellAt(Pos, R, C))
	{
		return false; // off the window: the fire is not simulated there (D16)
	}
	return FireWithin(World, Cfg.SafetyRadiusCells) || World.ArrivalFromNow(World.Terrain->Index(R, C)) < Cfg.SafetyArrivalMin;
}

bool FEngineCrew::CheckCaught(FUnitWorld& World)
{
	int32 R, C;
	if (bCaught || !World.Terrain->CellAt(Pos, R, C))
	{
		return false;
	}
	const int32 Cell = World.Terrain->Index(R, C);
	if (World.Fire->GetState(Cell) != ECellState::Burning)
	{
		return false;
	}
	const bool bBySpot = World.Fire->SpotsLastStep().ContainsByPredicate([Cell](const FSpotFire& S) { return S.ToCell == Cell; });
	UE_LOG(LogWildfireSim, Warning, TEXT("%s caught at minute %.0f: %s, cell %d,%d ignited at %.2f%s, predicted arrival was %.1f min, route legs left %d"),
		*Id, World.Now, *TaskLabel(), R, C, World.Fire->IgniteTime(Cell), bBySpot ? TEXT(" by a SPOT FIRE") : TEXT(""),
		World.ArrivalFromNow(Cell), Route.Num());
	bCaught = true;
	bAvailable = false;
	Phase = EPhase::Caught;
	Status = EUnitStatus::Grounded;
	Route.Reset();
	AddEvent(World, EventCaught, Pos, 0.f, Id, World.Terrain->Index(R, C));
	return true;
}

void FEngineCrew::OnNewOrder(FUnitWorld& World)
{
	if (Phase == EPhase::Escaping)
	{
		return; // finish getting safe first; the order is picked up on arrival
	}
	if (Phase == EPhase::Filling)
	{
		bResumeAfterRefill = true;
		return;
	}
	bNeedsPlan = true;
}

void FEngineCrew::DriveTo(FUnitWorld& World, const FVector2D& Target, EGoal NewGoal)
{
	// Time-aware route: normal trips keep the full safety margin from the fire's predicted path;
	// an escape only has to get through before the fire (1 min margin).
	const float Margin = NewGoal == EGoal::Escape ? 1.f : World.Config->Crew.SafetyArrivalMin;
	const FUnitWorld* W = &World;
	Route = Wildfire::GroundRouter::FindRoute(*World.Terrain, *World.Fire, World.Config->Crew, Pos, Target,
		[W](int32 Cell) { return W->ArrivalFromNow(Cell); }, Margin);
	if (NewGoal == EGoal::Escape && Route.Num() == 0 && FVector2D::Distance(Pos, Target) > 1.f)
	{
		// No route beats the predicted fire: take any route around burning cells, or else run for it on foot.
		Route = Wildfire::GroundRouter::FindRoute(*World.Terrain, *World.Fire, World.Config->Crew, Pos, Target);
		if (Route.Num() == 0)
		{
			Route.Add({Target, World.Config->Crew.WalkSpeedKmh * 1000.f / 60.f});
		}
	}
	Goal = NewGoal;
	WorkTarget = Target;
	Phase = NewGoal == EGoal::Escape ? EPhase::Escaping : NewGoal == EGoal::Water ? EPhase::ToWater : EPhase::Driving;
}

void FEngineCrew::Plan(FUnitWorld& World)
{
	bNeedsPlan = false;
	switch ((ECrewMode)OrderMode)
	{
	case ECrewMode::Line:
		if (!PlanLine(World))
		{
			Phase = EPhase::Standby;
		}
		break;
	case ECrewMode::Attack:
		if (Water <= 0.f)
		{
			bResumeAfterRefill = true;
			PlanRefill(World);
		}
		else if (!PlanAttack(World))
		{
			Phase = EPhase::Standby;
		}
		break;
	case ECrewMode::Refill:
		bResumeAfterRefill = false;
		PlanRefill(World);
		break;
	case ECrewMode::Retreat:
		DriveTo(World, World.Staging, EGoal::Staging);
		break;
	}
}

bool FEngineCrew::PlanLine(FUnitWorld& World)
{
	const FWildfireTerrain& T = *World.Terrain;
	const FFireGrid& Fire = *World.Fire;
	const FVector2D Center = Wildfire::SectorCenterM(OrderSector);

	// The fire point the line must face: the burning cell nearest the sector centre.
	FVector2D FirePos;
	float BestD = TNumericLimits<float>::Max();
	for (int32 Cell : Fire.BurningCells())
	{
		const float D = FVector2D::DistSquared(CellCenter(T, Cell), Center);
		if (D < BestD)
		{
			BestD = D;
			FirePos = CellCenter(T, Cell);
		}
	}
	if (BestD == TNumericLimits<float>::Max())
	{
		return false;
	}

	// Edge of the sector facing the fire (outward normals in (east, south) coordinates).
	int32 R0, R1, C0, C1;
	Wildfire::SectorBounds(OrderSector, R0, R1, C0, C1);
	const FVector2D ToFire = FirePos - Center;
	const FVector2D Normals[4] = {FVector2D(0, -1), FVector2D(0, 1), FVector2D(1, 0), FVector2D(-1, 0)};
	int32 Side = 0;
	for (int32 S = 1; S < 4; ++S)
	{
		if (FVector2D::DotProduct(ToFire, Normals[S]) > FVector2D::DotProduct(ToFire, Normals[Side]))
		{
			Side = S;
		}
	}
	TArray<int32> Cells;
	for (int32 K = 0; K < Wildfire::SectorCells; ++K)
	{
		const int32 R = Side == 0 ? R0 : Side == 1 ? R1 - 1 : R0 + K;
		const int32 C = Side == 2 ? C1 - 1 : Side == 3 ? C0 : C0 + K;
		const int32 Cell = T.Index(R, C);
		const ECellState S = Fire.GetState(Cell);
		if (T.IsBurnable(Cell) && (S == ECellState::Unburned || S == ECellState::Wet))
		{
			Cells.Add(Cell);
		}
	}
	if (Cells.Num() == 0)
	{
		return false;
	}
	// Anchor nearest the fire, then work along the edge.
	Cells.Sort([&](int32 A, int32 B)
	{
		return FVector2D::DistSquared(CellCenter(T, A), FirePos) < FVector2D::DistSquared(CellCenter(T, B), FirePos);
	});
	LineCells = Cells;
	CutLeft = -1.f;
	WorkSector = OrderSector;
	DriveTo(World, CellCenter(T, LineCells[0]), EGoal::LineStart);
	return true;
}

bool FEngineCrew::PlanAttack(FUnitWorld& World)
{
	const FWildfireTerrain& T = *World.Terrain;
	const FFireGrid& Fire = *World.Fire;
	const FCrewConfig& Cfg = World.Config->Crew;
	const int32 Reach = Cfg.HoseReachCells;
	int32 R0, R1, C0, C1;
	Wildfire::SectorBounds(OrderSector, R0, R1, C0, C1);

	// Burning cells of the sector (plus hose reach around it), nearest to the crew first.
	TArray<int32> Targets;
	for (int32 Cell : Fire.BurningCells())
	{
		const int32 R = Cell / T.Width;
		const int32 C = Cell % T.Width;
		if (R >= R0 - Reach && R < R1 + Reach && C >= C0 - Reach && C < C1 + Reach)
		{
			Targets.Add(Cell);
		}
	}
	if (Targets.Num() == 0)
	{
		return false;
	}
	Targets.Sort([&](int32 A, int32 B)
	{
		return FVector2D::DistSquared(CellCenter(T, A), Pos) < FVector2D::DistSquared(CellCenter(T, B), Pos);
	});
	WorkSector = OrderSector;

	int32 MyR, MyC;
	const bool bInWindow = T.CellAt(Pos, MyR, MyC);
	for (int32 K = 0; K < FMath::Min(Targets.Num(), 8); ++K)
	{
		const int32 Target = Targets[K];
		const int32 Tr = Target / T.Width;
		const int32 Tc = Target % T.Width;

		// Already within hose reach and outside the safety radius? Spray from here.
		const float Margin = 2.f * Cfg.SafetyArrivalMin; // work only where the fire arrives late: flanks and rear
		if (bInWindow && FMath::Max(FMath::Abs(MyR - Tr), FMath::Abs(MyC - Tc)) <= Reach && !FireWithin(World, Cfg.SafetyRadiusCells)
			&& World.ArrivalFromNow(T.Index(MyR, MyC)) >= Margin)
		{
			SprayTarget = Target;
			Phase = EPhase::Spraying;
			WorkTarget = CellCenter(T, Target);
			return true;
		}

		// Otherwise a drivable cell on the ring at hose reach, clear of fire within the safety radius.
		FVector2D BestPos;
		float BestD = TNumericLimits<float>::Max();
		for (int32 Dr = -Reach; Dr <= Reach; ++Dr)
		{
			for (int32 Dc = -Reach; Dc <= Reach; ++Dc)
			{
				if (FMath::Max(FMath::Abs(Dr), FMath::Abs(Dc)) != Reach || !T.InBounds(Tr + Dr, Tc + Dc))
				{
					continue;
				}
				const int32 Cell = T.Index(Tr + Dr, Tc + Dc);
				const FVector2D P = CellCenter(T, Cell);
				if (!Wildfire::GroundRouter::IsDrivable(T, Fire, Cell) || DistanceToFire(World, P, Cfg.SafetyRadiusCells) <= Cfg.SafetyRadiusCells
					|| World.ArrivalFromNow(Cell) < Margin)
				{
					continue;
				}
				const float D = FVector2D::DistSquared(P, Pos);
				if (D < BestD)
				{
					BestD = D;
					BestPos = P;
				}
			}
		}
		if (BestD < TNumericLimits<float>::Max())
		{
			SprayTarget = Target;
			DriveTo(World, BestPos, EGoal::AttackPosition);
			return true;
		}
	}
	return false;
}

void FEngineCrew::PlanRefill(FUnitWorld& World)
{
	DriveTo(World, World.NearestOf(World.WaterPoints, Pos), EGoal::Water);
}

void FEngineCrew::PlanEscape(FUnitWorld& World)
{
	const FCrewConfig& Cfg = World.Config->Crew;
	const float CellM = World.Terrain->CellM;
	const int32 Clearance = Cfg.RetreatClearanceCells;
	constexpr int32 MaxSteps = 20;

	// Check every direction: walk out cell by cell; a path is clear if it never passes next to fire.
	// Among clear points with enough clearance, take the one the fire is predicted to reach LAST
	// (escape to the flank or the black, never ahead of the head), preferring shorter trips on ties.
	const auto Arrival = [&World](const FVector2D& P)
	{
		int32 R, C;
		return World.Terrain->CellAt(P, R, C) ? FMath::Min(World.ArrivalFromNow(World.Terrain->Index(R, C)), 600.f) : 600.f;
	};
	FVector2D Best = Pos;
	float BestScore = -TNumericLimits<float>::Max();
	FVector2D Fallback = Pos;
	int32 FallbackDist = -1;
	const FWildfireTerrain& T = *World.Terrain;
	for (int32 D = 0; D < FMath::Max(4, Cfg.EscapeDirections); ++D)
	{
		const float Bearing = 2.f * PI * D / FMath::Max(4, Cfg.EscapeDirections);
		const FVector2D Dir(FMath::Sin(Bearing), -FMath::Cos(Bearing));
		for (int32 K = 1; K <= MaxSteps; ++K)
		{
			const FVector2D P = Pos + Dir * (K * CellM);
			const int32 Dist = DistanceToFire(World, P, Clearance);
			if (Dist == 0)
			{
				break; // the path crosses burning cells
			}
			if (Dist > FallbackDist)
			{
				FallbackDist = Dist;
				Fallback = P;
			}
			// A safety zone: far enough from the flames, or "the black" (burned / non-fuel ground cannot burn).
			int32 R, C;
			const bool bRefuge = T.CellAt(P, R, C)
				&& (World.Fire->GetState(T.Index(R, C)) == ECellState::Burned || World.Fire->GetState(T.Index(R, C)) == ECellState::NonFuel);
			if (Dist >= Clearance || bRefuge)
			{
				const float Score = (bRefuge ? 600.f : Arrival(P)) - 0.5f * K - (Dist <= 1 ? 30.f : 0.f);
				if (Score > BestScore)
				{
					BestScore = Score;
					Best = P;
				}
			}
		}
	}
	DriveTo(World, BestScore > -TNumericLimits<float>::Max() ? Best : Fallback, EGoal::Escape);
}

void FEngineCrew::OnArrived(FUnitWorld& World)
{
	switch (Goal)
	{
	case EGoal::LineStart:
		Phase = EPhase::Cutting;
		CutLeft = -1.f;
		break;
	case EGoal::AttackPosition:
		if (World.Fire->GetState(SprayTarget) == ECellState::Burning)
		{
			Phase = EPhase::Spraying;
		}
		else
		{
			bNeedsPlan = true;
			Phase = EPhase::Standby;
		}
		break;
	case EGoal::Water:
		Phase = EPhase::Filling;
		PhaseLeft = World.Config->Crew.FillMin;
		break;
	case EGoal::Escape:
		Phase = EPhase::Standby;
		bNeedsPlan = true;
		break;
	default:
		Phase = EPhase::Standby;
		break;
	}
	Goal = EGoal::None;
}

void FEngineCrew::Tick(FUnitWorld& World, float Dt)
{
	if (bCaught)
	{
		Status = EUnitStatus::Grounded;
		return;
	}
	const FCrewConfig& Cfg = World.Config->Crew;
	const FWildfireTerrain& T = *World.Terrain;
	float Budget = Dt;

	if (TurnoutLeft > 0.f)
	{
		const float Use = FMath::Min(Budget, TurnoutLeft);
		TurnoutLeft -= Use;
		Budget -= Use;
		Status = EUnitStatus::Idle;
		if (TurnoutLeft > 0.f)
		{
			return;
		}
		bNeedsPlan = bHasOrder;
	}

	// Safety first (§5.4): fire close or about to arrive -> get out, whatever the order.
	// While escaping, re-plan if the chosen safety point itself is about to burn.
	int32 Er, Ec;
	const bool bTargetThreatened = Phase == EPhase::Escaping && T.CellAt(WorkTarget, Er, Ec)
		&& World.ArrivalFromNow(T.Index(Er, Ec)) < Cfg.SafetyArrivalMin;
	int32 Mr, Mc;
	if (UE_LOG_ACTIVE(LogWildfireSim, VeryVerbose) && T.CellAt(Pos, Mr, Mc) && World.ArrivalFromNow(T.Index(Mr, Mc)) < 15.f)
	{
		UE_LOG(LogWildfireSim, VeryVerbose, TEXT("%s t=%.0f pos %s phase %d fire arrives in %.1f min, danger %d, route %d, target %s"),
			*Id, World.Now, *Pos.ToString(), (int32)Phase, World.ArrivalFromNow(T.Index(Mr, Mc)), InDanger(World) ? 1 : 0, Route.Num(), *WorkTarget.ToString());
	}
	if ((Phase != EPhase::Escaping && InDanger(World)) || bTargetThreatened)
	{
		PlanEscape(World);
	}

	for (int32 Step = 0; Step < MaxActionsPerTick && Budget > Epsilon; ++Step)
	{
		if (bNeedsPlan && Phase != EPhase::Escaping && Phase != EPhase::Filling)
		{
			Plan(World);
		}

		switch (Phase)
		{
		case EPhase::AtStation:
		case EPhase::Standby:
			Status = EUnitStatus::Idle;
			// LINE/ATTACK with nothing to do yet (no fire in reach, line finished): look again next minute.
			if (bHasOrder && (OrderMode == (int32)ECrewMode::Line || OrderMode == (int32)ECrewMode::Attack))
			{
				bNeedsPlan = true;
			}
			Budget = 0.f;
			break;

		case EPhase::Driving:
		case EPhase::ToWater:
		case EPhase::Escaping:
			Status = EUnitStatus::Traveling;
			// Look at the road ahead every minute: fire that started after the route was planned
			// (a new front, a spot fire) means re-routing, or escaping if there is no safe way on.
			if (!RouteAheadSafe(World))
			{
				const EGoal Keep = Goal;
				DriveTo(World, WorkTarget, Keep);
				if (!RouteAheadSafe(World))
				{
					PlanEscape(World); // no safe way on: get to a safety zone (another one, if already escaping)
				}
			}
			if (FollowRoute(Budget))
			{
				OnArrived(World);
			}
			break;

		case EPhase::Cutting:
		{
			Status = EUnitStatus::Working;
			while (LineCells.Num() > 0)
			{
				const ECellState S = World.Fire->GetState(LineCells[0]);
				const bool bSafe = World.ArrivalFromNow(LineCells[0]) >= 1.5f * Cfg.SafetyArrivalMin;
				if ((S == ECellState::Unburned || S == ECellState::Wet) && bSafe)
				{
					break;
				}
				LineCells.RemoveAt(0); // burned over, already cut, or the head arrives before we could finish
				CutLeft = -1.f;
			}
			if (LineCells.Num() == 0)
			{
				Phase = EPhase::Standby;
				break;
			}
			const int32 Cell = LineCells[0];
			const FVector2D CellPos = CellCenter(T, Cell);
			WorkTarget = CellPos;
			// On foot only for short, safe walks: a far line cell means driving there (re-plan), and a walk
			// across burning or about-to-burn ground means dropping that cell.
			if (FVector2D::Distance(Pos, CellPos) > 2.5f * T.CellM)
			{
				bNeedsPlan = true;
				Phase = EPhase::Standby;
				break;
			}
			bool bPathSafe = true;
			for (float S = 0.f; S <= 1.f && bPathSafe; S += 0.2f)
			{
				int32 Pr, Pc;
				const FVector2D P = FMath::Lerp(Pos, CellPos, S);
				bPathSafe = !T.CellAt(P, Pr, Pc) || (World.Fire->GetState(T.Index(Pr, Pc)) != ECellState::Burning
					&& World.ArrivalFromNow(T.Index(Pr, Pc)) >= 2.f);
			}
			if (!bPathSafe)
			{
				LineCells.RemoveAt(0);
				CutLeft = -1.f;
				break;
			}
			// Walk to the cell (Tobler slope factor), then cut 30 m of line at the fuel's production rate.
			int32 Cr, Cc;
			T.CellAt(Pos, Cr, Cc);
			const float Grade = T.InBounds(Cr, Cc) ? (T.Elevation[Cell] - T.Elevation[T.Index(Cr, Cc)]) / T.CellM : 0.f;
			const float Walk = Cfg.WalkSpeedKmh * 1000.f / 60.f * Wildfire::GroundRouter::ToblerFactor(Grade);
			if (!MoveStraight(CellPos, Walk, Budget))
			{
				break;
			}
			if (CutLeft < 0.f)
			{
				CutLeft = T.CellM / FMath::Max(0.01f, Cfg.LineRate(T.Category[Cell]));
			}
			const float Use = FMath::Min(Budget, CutLeft);
			CutLeft -= Use;
			Budget -= Use;
			if (CutLeft <= Epsilon)
			{
				if (World.Fire->CutFirebreak(Cell))
				{
					AddEvent(World, EventFirebreak, CellPos, 0.f, Id, Cell);
					++CellsCut;
				}
				LineCells.RemoveAt(0);
				CutLeft = -1.f;
			}
			break;
		}

		case EPhase::Spraying:
		{
			Status = EUnitStatus::Working;
			if (World.Fire->GetState(SprayTarget) != ECellState::Burning)
			{
				bNeedsPlan = true; // target out: pick the next one
				Phase = EPhase::Standby;
				break;
			}
			if (Water <= Epsilon)
			{
				bResumeAfterRefill = true; // tank empty: auto-refill, then back to the fire
				PlanRefill(World);
				break;
			}
			const float Use = FMath::Min(Budget, Water / Cfg.SprayLPerMin);
			const float Litres = Use * Cfg.SprayLPerMin;
			Water -= Litres;
			Budget -= Use;
			World.WaterUsedL += Litres;
			World.Fire->ApplyWater(SprayTarget, Litres * Cfg.DeliveryEfficiency, World.Now);
			WorkTarget = CellCenter(T, SprayTarget);
			AddEvent(World, EventSpray, WorkTarget, Litres, Id, SprayTarget);
			break;
		}

		case EPhase::Filling:
		{
			Status = EUnitStatus::Refilling;
			const float Use = FMath::Min(Budget, PhaseLeft);
			PhaseLeft -= Use;
			Budget -= Use;
			if (PhaseLeft <= Epsilon)
			{
				Water = WaterCapacity;
				Phase = EPhase::Standby;
				if (bResumeAfterRefill)
				{
					bResumeAfterRefill = false;
					bNeedsPlan = true;
				}
			}
			break;
		}

		case EPhase::Caught:
			Status = EUnitStatus::Grounded;
			Budget = 0.f;
			break;
		}
	}

	if (Status == EUnitStatus::Traveling || Status == EUnitStatus::Working || Status == EUnitStatus::Refilling)
	{
		World.CrewMin += Dt;
	}
}

FString FEngineCrew::TaskLabel() const
{
	switch (Phase)
	{
	case EPhase::AtStation: return TurnoutLeft > 0.f ? TEXT("turnout at station") : TEXT("at station");
	case EPhase::Driving: return Goal == EGoal::Staging ? TEXT("driving to staging") : FString::Printf(TEXT("driving to sector %d"), OrderSector);
	case EPhase::Cutting: return FString::Printf(TEXT("cutting line (%d cells left)"), LineCells.Num());
	case EPhase::Spraying: return TEXT("spraying the fire edge");
	case EPhase::ToWater: return TEXT("driving to water point");
	case EPhase::Filling: return TEXT("filling tank");
	case EPhase::Escaping: return TEXT("RETREATING from fire");
	case EPhase::Standby: return TEXT("standby");
	case EPhase::Caught: return TEXT("CAUGHT BY FIRE");
	default: return TEXT("");
	}
}

// ---------------------------------------------------------------------------------------- drone

bool FScoutDrone::IsModeAllowed(int32 Mode, const FUnitWorld& World) const
{
	return World.Config->Drone.bEnabled || Mode == (int32)EDroneMode::Return;
}

FVector2D FScoutDrone::ScanWaypoint(int32 Index) const
{
	// Lawnmower: passes spaced so the footprints just cover the sector, alternating direction.
	int32 R0, R1, C0, C1;
	Wildfire::SectorBounds(OrderSector, R0, R1, C0, C1);
	const int32 Passes = 3;
	const int32 Pass = (Index / 2) % Passes;
	const bool bLeftToRight = Pass % 2 == 0;
	const bool bStart = Index % 2 == 0;
	const float Y = (R0 + (Pass + 0.5f) * Wildfire::SectorCells / float(Passes)) * Wildfire::CellSizeM;
	const float XLeft = (C0 + 1.5f) * Wildfire::CellSizeM;
	const float XRight = (C1 - 1.5f) * Wildfire::CellSizeM;
	return FVector2D((bStart == bLeftToRight) ? XLeft : XRight, Y);
}

void FScoutDrone::Reveal(FUnitWorld& World) const
{
	if (!World.SeenTime)
	{
		return;
	}
	const FWildfireTerrain& T = *World.Terrain;
	int32 R, C;
	T.CellAt(Pos, R, C);
	const int32 Half = World.Config->Drone.FootprintCells / 2;
	for (int32 Dr = -Half; Dr <= Half; ++Dr)
	{
		for (int32 Dc = -Half; Dc <= Half; ++Dc)
		{
			if (T.InBounds(R + Dr, C + Dc))
			{
				(*World.SeenTime)[T.Index(R + Dr, C + Dc)] = World.Now;
			}
		}
	}
}

void FScoutDrone::OnNewOrder(FUnitWorld& World)
{
	switch ((EDroneMode)OrderMode)
	{
	case EDroneMode::Scan:
	case EDroneMode::Hold:
		if (Phase != EPhase::Swapping && Phase != EPhase::Returning)
		{
			Phase = EPhase::Transit;
			ScanIndex = 0;
		}
		break;
	case EDroneMode::Return:
		if (Phase != EPhase::AtHome && Phase != EPhase::Swapping)
		{
			Phase = EPhase::Returning;
		}
		break;
	}
}

void FScoutDrone::Tick(FUnitWorld& World, float Dt)
{
	const FDroneConfig& Cfg = World.Config->Drone;
	if (!Cfg.bEnabled)
	{
		Status = EUnitStatus::Idle; // v1: slots exist but drones stay at the staging point
		return;
	}
	const float Speed = Cfg.SpeedMps * 60.f;
	float Budget = Dt;
	for (int32 Step = 0; Step < MaxActionsPerTick && Budget > Epsilon; ++Step)
	{
		bAirborne = Phase == EPhase::Transit || Phase == EPhase::Scanning || Phase == EPhase::Hovering || Phase == EPhase::Returning;
		const float HomeMin = FVector2D::Distance(Pos, World.Staging) / Speed;
		if (bAirborne && Phase != EPhase::Returning && Energy * Cfg.EnduranceMin < HomeMin + 2.f)
		{
			Phase = EPhase::Returning; // battery low
		}
		const float Before = Budget;
		switch (Phase)
		{
		case EPhase::AtHome:
			Status = EUnitStatus::Idle;
			WorkSector = INDEX_NONE;
			if (bHasOrder && OrderMode != (int32)EDroneMode::Return && Energy > 0.2f)
			{
				Phase = EPhase::Transit;
			}
			else
			{
				Budget = 0.f;
			}
			break;
		case EPhase::Transit:
			Status = EUnitStatus::Traveling;
			WorkSector = OrderSector;
			WorkTarget = OrderMode == (int32)EDroneMode::Scan ? ScanWaypoint(ScanIndex) : Wildfire::SectorCenterM(OrderSector);
			if (MoveStraight(WorkTarget, Speed, Budget))
			{
				Phase = OrderMode == (int32)EDroneMode::Scan ? EPhase::Scanning : EPhase::Hovering;
			}
			break;
		case EPhase::Scanning:
			Status = EUnitStatus::Working;
			WorkTarget = ScanWaypoint(ScanIndex);
			if (MoveStraight(WorkTarget, Speed, Budget))
			{
				++ScanIndex;
			}
			break;
		case EPhase::Hovering:
			Status = EUnitStatus::Working;
			Budget = 0.f;
			break;
		case EPhase::Returning:
			Status = EUnitStatus::Traveling;
			WorkTarget = World.Staging;
			if (MoveStraight(World.Staging, Speed, Budget))
			{
				Phase = Energy < 0.9f ? EPhase::Swapping : EPhase::AtHome;
				PhaseLeft = Cfg.SwapMin;
			}
			break;
		case EPhase::Swapping:
		{
			Status = EUnitStatus::Refilling;
			const float Use = FMath::Min(Budget, PhaseLeft);
			PhaseLeft -= Use;
			Budget -= Use;
			if (PhaseLeft <= Epsilon)
			{
				Energy = 1.f;
				Phase = EPhase::AtHome;
			}
			break;
		}
		}
		if (bAirborne)
		{
			Energy = FMath::Max(0.f, Energy - (Before - Budget) / Cfg.EnduranceMin);
			Reveal(World);
		}
	}
}

FString FScoutDrone::TaskLabel() const
{
	switch (Phase)
	{
	case EPhase::AtHome: return TEXT("at staging point");
	case EPhase::Transit: return FString::Printf(TEXT("flying to sector %d"), OrderSector);
	case EPhase::Scanning: return FString::Printf(TEXT("scanning sector %d"), OrderSector);
	case EPhase::Hovering: return FString::Printf(TEXT("watching sector %d"), OrderSector);
	case EPhase::Returning: return TEXT("returning");
	case EPhase::Swapping: return TEXT("battery swap");
	default: return TEXT("");
	}
}
