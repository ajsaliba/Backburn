#include "Fire/FireGrid.h"

const int32 FFireGrid::DirRow[NumDirs] = {-1, -1, 0, 1, 1, 1, 0, -1};
const int32 FFireGrid::DirCol[NumDirs] = {0, 1, 1, 1, 0, -1, -1, -1};
const float FFireGrid::DirBearingDeg[NumDirs] = {0.f, 45.f, 90.f, 135.f, 180.f, 225.f, 270.f, 315.f};

namespace
{
	/** Standard normal draw (Box-Muller) from a seeded stream. */
	float Gaussian(FRandomStream& Rng)
	{
		const float U1 = FMath::Max(Rng.FRand(), 1e-7f);
		const float U2 = Rng.FRand();
		return FMath::Sqrt(-2.f * FMath::Loge(U1)) * FMath::Cos(2.f * PI * U2);
	}

	float DirDistanceM(int32 Dir, float CellM)
	{
		return (Dir % 2 == 0) ? CellM : CellM * UE_SQRT_2;
	}
}

void FFireGrid::Init(const FWildfireTerrain& InTerrain, const FFireConfig& InConfig,
	TSharedPtr<const FFireCoefficientTable> InTable, uint32 Seed)
{
	Terrain = &InTerrain;
	Config = &InConfig;
	Table = InTable;
	Rng.Initialize((int32)Seed);
	ReferenceFuel = Config->FindFuelModel(Config->Crown.ReferenceFuel);

	const int32 N = Terrain->Num();
	State.SetNumUninitialized(N);
	for (int32 I = 0; I < N; ++I)
	{
		State[I] = (uint8)(Terrain->IsBurnable(I) ? ECellState::Unburned : ECellState::NonFuel);
	}
	Progress.Init(0.f, N);
	IgnitionTime.Init(-1.f, N);
	Credited.Init(0, N);
	WetUntil.Init(-1.f, N);
	WaterL.Init(0.f, N);
	HeadRosM.Init(0.f, N);
	Ros8.Init(0.f, N * NumDirs);
	Crown.Init(0, N);
	MaxInc.Init(0.f, N);
	MaxRate.Init(0.f, N);
	ChangeStamp.Init(0, N);
	Stamp = 1;

	// Natural irregularity: one lognormal factor per cell for the whole episode.
	Noise.SetNumUninitialized(N);
	const float Sigma = Config->RosNoiseSigma;
	for (int32 I = 0; I < N; ++I)
	{
		Noise[I] = Sigma > 0.f ? FMath::Exp(Sigma * Gaussian(Rng)) : 1.f;
	}

	Burning.Reset();
	WetCells.Reset();
	Touched.Reset();
	Changed.Reset();
	BurnedOut.Reset();
	Spots.Reset();
	NumBurnedTotal = 0;
	Wind10 = -1.f;
	Moisture = -1;
}

void FFireGrid::SetWeather(float Wind10Mps, float WindFromDeg, int32 MoistureClass)
{
	if (Wind10Mps == Wind10 && WindFromDeg == WindFrom && MoistureClass == Moisture)
	{
		return;
	}
	Wind10 = Wind10Mps;
	WindFrom = WindFromDeg;
	Moisture = FMath::Clamp(MoistureClass, 0, Table->NumMoisture - 1);
	for (int32 I = 0; I < Terrain->Num(); ++I)
	{
		ComputeCell(I);
	}
}

void FFireGrid::ComputeCell(int32 Cell)
{
	using namespace Wildfire::Rothermel;
	float* Out = &Ros8[Cell * NumDirs];
	const int32 FuelIndex = Terrain->Fuel[Cell];
	if (FuelIndex < 0)
	{
		HeadRosM[Cell] = 0.f;
		FMemory::Memzero(Out, NumDirs * sizeof(float));
		return;
	}

	const float WindTo = FMath::Fmod(WindFrom + 180.f, 360.f);
	const float TanSlope = FMath::Min(Terrain->TanSlope[Cell], Config->MaxTanSlope);
	const float Upslope = Terrain->UpslopeBearingDeg[Cell];
	const FFuelModelParams& Fuel = Config->FuelModels[FuelIndex];

	// Surface fire: Rothermel at midflame wind = wind adjustment factor x 10-m wind.
	FHeadSpread Head = HeadSpread(Table->Get(FuelIndex, Moisture, Terrain->LoadIndex[Cell]), Fuel.WindAdjustment * Wind10,
		WindTo, TanSlope, Upslope, Config->MaxLengthToBreadth);

	// Crown-fire proxy (Rothermel 1991): conifer cell, very dry, strong wind -> 3.34 x FM10 at 0.4 x 20-ft wind.
	Crown[Cell] = 0;
	const FCrownFireConfig& Cr = Config->Crown;
	if (Cr.bEnabled && ReferenceFuel != INDEX_NONE && Terrain->Category[Cell] == EFuelCategory::Forest
		&& Moisture <= Cr.MaxMoistureClass && Wind10 >= Cr.MinWindMps)
	{
		FHeadSpread CrownHead = HeadSpread(Table->Get(ReferenceFuel, Moisture, Table->UnitLoadIndex),
			Cr.MidflameFactor * Wind10 / Cr.Wind10mTo20ft, WindTo, TanSlope, Upslope, Config->MaxLengthToBreadth);
		CrownHead.HeadRosMPerMin *= Cr.RosFactor;
		if (CrownHead.HeadRosMPerMin > Head.HeadRosMPerMin)
		{
			Head = CrownHead;
			Crown[Cell] = 1;
		}
	}

	Head.HeadRosMPerMin = FMath::Min(Head.HeadRosMPerMin * Noise[Cell], Config->MaxRosMPerMin);
	HeadRosM[Cell] = Head.HeadRosMPerMin;
	for (int32 D = 0; D < NumDirs; ++D)
	{
		Out[D] = FMath::Min(RosInDirection(Head, DirBearingDeg[D]), Config->MaxRosMPerMin);
	}
}

bool FFireGrid::Ignite(int32 Cell, float Time)
{
	if (!State.IsValidIndex(Cell) || State[Cell] != (uint8)ECellState::Unburned)
	{
		return false;
	}
	State[Cell] = (uint8)ECellState::Burning;
	IgnitionTime[Cell] = Time;
	Credited[Cell] = 0;
	Progress[Cell] = 0.f;
	WaterL[Cell] = 0.f;
	Burning.Add(Cell);
	MarkChanged(Cell);
	return true;
}

bool FFireGrid::ApplyWater(int32 Cell, float EffectiveLitres, float Time)
{
	if (!State.IsValidIndex(Cell) || EffectiveLitres <= 0.f)
	{
		return false;
	}
	const float WetEnd = Time + Config->Water.WetDurationMin;
	switch ((ECellState)State[Cell])
	{
	case ECellState::Burning:
		WaterL[Cell] += EffectiveLitres;
		if (Config->Water.bExtinguishBurning && WaterL[Cell] >= Config->ExtinguishLitres(Terrain->Category[Cell]))
		{
			State[Cell] = (uint8)ECellState::Wet;
			WetUntil[Cell] = WetEnd;
			WaterL[Cell] = 0.f;
			Progress[Cell] = 0.f;
			WetCells.Add(Cell);
			MarkChanged(Cell);
			return true;
		}
		return false;
	case ECellState::Unburned:
		State[Cell] = (uint8)ECellState::Wet;
		WetUntil[Cell] = WetEnd;
		Progress[Cell] = 0.f;
		WetCells.Add(Cell);
		MarkChanged(Cell);
		return true;
	case ECellState::Wet:
		WetUntil[Cell] = FMath::Max(WetUntil[Cell], WetEnd);
		return false;
	default:
		return false;
	}
}

bool FFireGrid::CutFirebreak(int32 Cell)
{
	if (!State.IsValidIndex(Cell))
	{
		return false;
	}
	const ECellState S = (ECellState)State[Cell];
	if (S != ECellState::Unburned && S != ECellState::Wet)
	{
		return false;
	}
	State[Cell] = (uint8)ECellState::Firebreak;
	Progress[Cell] = 0.f;
	MarkChanged(Cell);
	return true;
}

float FFireGrid::WetFraction(int32 Cell, float Time) const
{
	if (State[Cell] != (uint8)ECellState::Wet || Config->Water.WetDurationMin <= 0.f)
	{
		return 0.f;
	}
	return FMath::Clamp((WetUntil[Cell] - Time) / Config->Water.WetDurationMin, 0.f, 1.f);
}

bool FFireGrid::IsFlaming(int32 Cell, float Time) const
{
	return State[Cell] == (uint8)ECellState::Burning
		&& Time - IgnitionTime[Cell] < Config->BurnMinutes(Terrain->Category[Cell]);
}

void FFireGrid::MarkChanged(int32 Cell)
{
	if (ChangeStamp[Cell] != Stamp)
	{
		ChangeStamp[Cell] = Stamp;
		Changed.Add(Cell);
	}
}

TArray<int32> FFireGrid::ConsumeChanges()
{
	TArray<int32> Out = MoveTemp(Changed);
	Changed.Reset();
	++Stamp;
	return Out;
}

void FFireGrid::Advance(float Time, float Dt)
{
	BurnedOut.Reset();
	Spots.Reset();
	const int32 W = Terrain->Width;
	const int32 H = Terrain->Height;

	// 1. Wet cells dry out after k minutes.
	for (int32 I = WetCells.Num() - 1; I >= 0; --I)
	{
		const int32 Cell = WetCells[I];
		if (State[Cell] != (uint8)ECellState::Wet)
		{
			WetCells.RemoveAtSwap(I, EAllowShrinking::No);
		}
		else if (Time >= WetUntil[Cell])
		{
			State[Cell] = (uint8)ECellState::Unburned;
			Progress[Cell] = 0.f;
			MarkChanged(Cell);
			WetCells.RemoveAtSwap(I, EAllowShrinking::No);
		}
	}

	// 2. Number of sub-steps from the fastest spread rate near the fire (Courant condition).
	float MaxRos = 0.f;
	for (int32 Cell : Burning)
	{
		const int32 R = Cell / W;
		const int32 C = Cell % W;
		for (int32 D = 0; D < NumDirs; ++D)
		{
			const int32 Nr = R + DirRow[D];
			const int32 Nc = C + DirCol[D];
			if (Nr >= 0 && Nc >= 0 && Nr < H && Nc < W)
			{
				MaxRos = FMath::Max(MaxRos, HeadRosM[Nr * W + Nc]);
			}
		}
	}
	const int32 Substeps = FMath::Clamp(
		FMath::CeilToInt(MaxRos * Dt / (Config->MaxCourant * Terrain->CellM)), 1, FMath::Max(1, Config->MaxSubsteps));
	const float SubDt = Dt / Substeps;
	for (int32 S = 0; S < Substeps; ++S)
	{
		RunSubstep(Time + S * SubDt, SubDt);
	}

	// 3. Burn-out, then 4. embers from flaming cells.
	BurnOut(Time + Dt);
	ThrowEmbers(Time, Dt);
}

void FFireGrid::RunSubstep(float T0, float H)
{
	const int32 W = Terrain->Width;
	const int32 Ht = Terrain->Height;
	const float T1 = T0 + H;
	const float CellM = Terrain->CellM;

	// Each burning cell pushes progress into its unburned neighbours; keep the max per neighbour.
	const int32 NumSources = Burning.Num();
	for (int32 B = 0; B < NumSources; ++B)
	{
		const int32 K = Burning[B];
		if (State[K] != (uint8)ECellState::Burning)
		{
			continue;
		}
		// First credit covers the time since ignition (carry-over), later ones a full sub-step.
		const float Duration = Credited[K] ? H : FMath::Max(0.f, T1 - IgnitionTime[K]);
		Credited[K] = 1;
		const int32 R = K / W;
		const int32 C = K % W;
		for (int32 D = 0; D < NumDirs; ++D)
		{
			const int32 Nr = R + DirRow[D];
			const int32 Nc = C + DirCol[D];
			if (Nr < 0 || Nc < 0 || Nr >= Ht || Nc >= W)
			{
				continue;
			}
			const int32 J = Nr * W + Nc;
			if (State[J] != (uint8)ECellState::Unburned)
			{
				continue;
			}
			const float Rate = Ros8[J * NumDirs + D] / DirDistanceM(D, CellM); // progress per minute
			const float Inc = Rate * Duration;
			if (Inc > MaxInc[J])
			{
				if (MaxInc[J] == 0.f)
				{
					Touched.Add(J);
				}
				MaxInc[J] = Inc;
				MaxRate[J] = Rate;
			}
		}
	}

	// Apply the increments; cells reaching 1 ignite at the exact time they crossed it.
	for (int32 J : Touched)
	{
		const float P = Progress[J] + MaxInc[J];
		if (P >= 1.f)
		{
			const float Overshoot = MaxRate[J] > 0.f ? (P - 1.f) / MaxRate[J] : 0.f;
			const float IgniteAt = FMath::Max(T1 - Overshoot, T0 - H);
			Ignite(J, IgniteAt);
		}
		else
		{
			Progress[J] = P;
		}
		MaxInc[J] = 0.f;
		MaxRate[J] = 0.f;
	}
	Touched.Reset();
}

void FFireGrid::BurnOut(float TimeEnd)
{
	const int32 W = Terrain->Width;
	const int32 H = Terrain->Height;
	for (int32 B = Burning.Num() - 1; B >= 0; --B)
	{
		const int32 K = Burning[B];
		if (State[K] != (uint8)ECellState::Burning)
		{
			Burning.RemoveAtSwap(B, EAllowShrinking::No); // put out by water
			continue;
		}
		const float Age = TimeEnd - IgnitionTime[K];
		const float Flaming = Config->BurnMinutes(Terrain->Category[K]);
		if (Age < Flaming)
		{
			continue;
		}
		bool bStillAdvancing = false;
		if (Age < Flaming + Config->MaxEdgeBurnMin)
		{
			const int32 R = K / W;
			const int32 C = K % W;
			for (int32 D = 0; D < NumDirs && !bStillAdvancing; ++D)
			{
				const int32 Nr = R + DirRow[D];
				const int32 Nc = C + DirCol[D];
				if (Nr < 0 || Nc < 0 || Nr >= H || Nc >= W)
				{
					continue;
				}
				const int32 J = Nr * W + Nc;
				const ECellState S = (ECellState)State[J];
				// A wet neighbour keeps the cell smouldering only if the fire could spread into it.
				if ((S == ECellState::Unburned || S == ECellState::Wet) && Ros8[J * NumDirs + D] > 1e-3f)
				{
					bStillAdvancing = true;
				}
			}
		}
		if (!bStillAdvancing)
		{
			State[K] = (uint8)ECellState::Burned;
			MarkChanged(K);
			BurnedOut.Add(K);
			++NumBurnedTotal;
			Burning.RemoveAtSwap(B, EAllowShrinking::No);
		}
	}
}

void FFireGrid::ThrowEmbers(float Time, float Dt)
{
	const FSpottingConfig& Sp = Config->Spotting;
	if (!Sp.bEnabled || Wind10 < Sp.WindThresholdMps || Burning.Num() == 0)
	{
		return;
	}
	const float Ramp = FMath::Clamp(
		(Wind10 - Sp.WindThresholdMps) / FMath::Max(0.01f, Sp.MaxWindMps - Sp.WindThresholdMps), 0.f, 1.f);
	const float BaseProb = Sp.ProbPerMinAtMax * Ramp * Dt;
	if (BaseProb <= 0.f)
	{
		return;
	}
	const float WindToRad = FMath::DegreesToRadians(WindFrom + 180.f);
	const FVector2D Down(FMath::Sin(WindToRad), -FMath::Cos(WindToRad)); // (east, south) unit vector
	const FVector2D Side(-Down.Y, Down.X);
	const int32 W = Terrain->Width;

	// Iterate a snapshot: spot ignitions append to Burning.
	const int32 NumSources = Burning.Num();
	for (int32 B = 0; B < NumSources; ++B)
	{
		const int32 K = Burning[B];
		const EFuelCategory Cat = Terrain->Category[K];
		if (!IsFlaming(K, Time) || (Cat == EFuelCategory::Grass && !Sp.bGrassThrowsEmbers))
		{
			continue;
		}
		const float Prob = BaseProb * (Crown[K] ? Config->Crown.SpotMultiplier : 1.f);
		if (Rng.FRand() >= Prob)
		{
			continue;
		}
		const float Distance = Rng.FRandRange(Sp.DistanceCells.X, Sp.DistanceCells.Y);
		const float Lateral = Sp.LateralSigmaCells * Gaussian(Rng);
		const FVector2D Land = FVector2D(K % W + 0.5f, K / W + 0.5f) + Down * Distance + Side * Lateral;
		const int32 Tr = FMath::FloorToInt(Land.Y);
		const int32 Tc = FMath::FloorToInt(Land.X);
		if (!Terrain->InBounds(Tr, Tc))
		{
			continue;
		}
		const int32 Target = Tr * W + Tc;
		if (Ignite(Target, Time + Dt * Rng.FRand()))
		{
			Spots.Add({K, Target});
		}
	}
}
