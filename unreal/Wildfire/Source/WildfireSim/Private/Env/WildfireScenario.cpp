#include "Env/WildfireScenario.h"

#include "WildfireContract.h"
#include "WildfireLog.h"

namespace
{
	constexpr int32 CoverBuilt = 50;
	constexpr int32 MaxSitePoints = 64;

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

	/** Unit vector (east, south) pointing toward a compass bearing. */
	FVector2D BearingVector(float BearingDeg)
	{
		const float R = FMath::DegreesToRadians(BearingDeg);
		return FVector2D(FMath::Sin(R), -FMath::Cos(R));
	}

	float SampleWindDirection(const FScenarioConfig& Cfg, FRandomStream& Rng)
	{
		float Total = 0.f;
		for (const FWindDirectionMode& M : Cfg.WindDirections)
		{
			Total += M.Weight;
		}
		float Pick = Rng.FRand() * Total;
		for (const FWindDirectionMode& M : Cfg.WindDirections)
		{
			if (Pick <= M.Weight)
			{
				return WrapDeg(M.MeanDeg + M.StdDeg * Gaussian(Rng));
			}
			Pick -= M.Weight;
		}
		return 250.f;
	}

	/** Cells within RadiusCells (square neighbourhood) of a valuable cell (village or farm). */
	TArray<uint8> NearValueMask(const FWildfireTerrain& T, int32 RadiusCells)
	{
		const int32 W = T.Width;
		const int32 H = T.Height;
		TArray<uint8> Src;
		Src.SetNumZeroed(T.Num());
		for (int32 I = 0; I < T.Num(); ++I)
		{
			Src[I] = T.Value[I] >= 20.f ? 1 : 0;
		}
		// Separable max filter (rows, then columns) with running counts.
		TArray<uint8> Tmp;
		Tmp.SetNumZeroed(T.Num());
		for (int32 R = 0; R < H; ++R)
		{
			int32 Count = 0;
			for (int32 C = 0; C < FMath::Min(RadiusCells, W); ++C)
			{
				Count += Src[R * W + C];
			}
			for (int32 C = 0; C < W; ++C)
			{
				if (C + RadiusCells < W) Count += Src[R * W + C + RadiusCells];
				if (C - RadiusCells - 1 >= 0) Count -= Src[R * W + C - RadiusCells - 1];
				Tmp[R * W + C] = Count > 0 ? 1 : 0;
			}
		}
		TArray<uint8> Out;
		Out.SetNumZeroed(T.Num());
		for (int32 C = 0; C < W; ++C)
		{
			int32 Count = 0;
			for (int32 R = 0; R < FMath::Min(RadiusCells, H); ++R)
			{
				Count += Tmp[R * W + C];
			}
			for (int32 R = 0; R < H; ++R)
			{
				if (R + RadiusCells < H) Count += Tmp[(R + RadiusCells) * W + C];
				if (R - RadiusCells - 1 >= 0) Count -= Tmp[(R - RadiusCells - 1) * W + C];
				Out[R * W + C] = Count > 0 ? 1 : 0;
			}
		}
		return Out;
	}

	/** Weighted random burnable cell (weight boosted near villages and farms). */
	int32 SampleIgnition(const FWildfireTerrain& T, const FScenarioConfig& Cfg, FRandomStream& Rng, const TArray<uint8>& Near)
	{
		double Total = 0.0;
		TArray<double> Cumulative;
		Cumulative.SetNumUninitialized(T.Num());
		for (int32 I = 0; I < T.Num(); ++I)
		{
			const double W = T.IsBurnable(I) ? (Near[I] ? Cfg.NearValueBoost : 1.0) : 0.0;
			Total += W;
			Cumulative[I] = Total;
		}
		if (Total <= 0.0)
		{
			return INDEX_NONE;
		}
		const double Pick = Rng.FRand() * Total;
		int32 Lo = 0;
		int32 Hi = T.Num() - 1;
		while (Lo < Hi)
		{
			const int32 Mid = (Lo + Hi) / 2;
			if (Cumulative[Mid] < Pick) Lo = Mid + 1; else Hi = Mid;
		}
		return Lo;
	}

	/** Centroid of the village (connected built-up cells, >= MinCells) nearest to a point; false if none. */
	bool FindStationVillage(const FWildfireTerrain& T, int32 MinCells, const FVector2D& NearM, FVector2D& OutM)
	{
		TArray<uint8> Seen;
		Seen.SetNumZeroed(T.Num());
		float BestD = TNumericLimits<float>::Max();
		TArray<int32> Stack;
		for (int32 Start = 0; Start < T.Num(); ++Start)
		{
			if (Seen[Start] || T.LandCover[Start] != CoverBuilt)
			{
				continue;
			}
			FVector2D Sum = FVector2D::ZeroVector;
			int32 Count = 0;
			Stack.Reset();
			Stack.Add(Start);
			Seen[Start] = 1;
			while (Stack.Num() > 0)
			{
				const int32 Cell = Stack.Pop(EAllowShrinking::No);
				const int32 R = Cell / T.Width;
				const int32 C = Cell % T.Width;
				Sum += FVector2D((C + 0.5f) * T.CellM, (R + 0.5f) * T.CellM);
				++Count;
				const int32 Nr[4] = {R - 1, R + 1, R, R};
				const int32 Nc[4] = {C, C, C - 1, C + 1};
				for (int32 K = 0; K < 4; ++K)
				{
					if (T.InBounds(Nr[K], Nc[K]))
					{
						const int32 N = T.Index(Nr[K], Nc[K]);
						if (!Seen[N] && T.LandCover[N] == CoverBuilt)
						{
							Seen[N] = 1;
							Stack.Add(N);
						}
					}
				}
			}
			if (Count >= MinCells)
			{
				const FVector2D Centroid = Sum / Count;
				const float D = FVector2D::DistSquared(Centroid, NearM);
				if (D < BestD)
				{
					BestD = D;
					OutM = Centroid;
				}
			}
		}
		return BestD < TNumericLimits<float>::Max();
	}

	/** Flagged cells of a tile layer as points in the window frame, the MaxSitePoints closest to the window centre. */
	TArray<FVector2D> SitePoints(const FWildfireTerrain& Tile, const TArray<uint8>& Flags, const FIntPoint& Origin)
	{
		TArray<FVector2D> Points;
		const FVector2D Center(Wildfire::WindowSizeM * 0.5f, Wildfire::WindowSizeM * 0.5f);
		for (int32 I = 0; I < Flags.Num(); ++I)
		{
			if (Flags[I])
			{
				const int32 R = I / Tile.Width - Origin.X;
				const int32 C = I % Tile.Width - Origin.Y;
				Points.Add(FVector2D((C + 0.5f) * Tile.CellM, (R + 0.5f) * Tile.CellM));
			}
		}
		Points.Sort([&Center](const FVector2D& A, const FVector2D& B)
		{
			return FVector2D::DistSquared(A, Center) < FVector2D::DistSquared(B, Center);
		});
		if (Points.Num() > MaxSitePoints)
		{
			Points.SetNum(MaxSitePoints);
		}
		return Points;
	}

	/** Smoothed lognormal fuel-load noise (map variation). */
	void ApplyLoadNoise(FWildfireTerrain& T, float Sigma, int32 Smooth, FRandomStream& Rng)
	{
		const int32 W = T.Width;
		const int32 H = T.Height;
		TArray<float> Noise;
		Noise.SetNumUninitialized(T.Num());
		for (float& N : Noise)
		{
			N = Gaussian(Rng);
		}
		// Box blur (rows then columns) keeps the noise spatially coherent; rescale to unit variance.
		TArray<float> Tmp = Noise;
		const int32 S = FMath::Max(1, Smooth);
		for (int32 Pass = 0; Pass < 2; ++Pass)
		{
			for (int32 R = 0; R < H; ++R)
			{
				for (int32 C = 0; C < W; ++C)
				{
					float Sum = 0.f;
					int32 Count = 0;
					for (int32 K = -S; K <= S; ++K)
					{
						const int32 Rr = Pass == 0 ? R : R + K;
						const int32 Cc = Pass == 0 ? C + K : C;
						if (T.InBounds(Rr, Cc))
						{
							Sum += Noise[Rr * W + Cc];
							++Count;
						}
					}
					Tmp[R * W + C] = Sum / Count;
				}
			}
			Noise = Tmp;
		}
		const float Rescale = FMath::Sqrt(float(2 * S + 1));
		T.LoadMult.SetNum(T.Num());
		for (int32 I = 0; I < T.Num(); ++I)
		{
			T.LoadMult[I] = FMath::Exp(Sigma * Noise[I] * Rescale);
		}
	}

	FIntPoint TransformCell(FIntPoint RowCol, int32 Width, int32 Height, int32 Rotation, bool bFlip)
	{
		int32 W = Width;
		int32 H = Height;
		for (int32 K = 0; K < Rotation; ++K)
		{
			RowCol = FIntPoint(RowCol.Y, H - 1 - RowCol.X);
			Swap(W, H);
		}
		if (bFlip)
		{
			RowCol.Y = W - 1 - RowCol.Y;
		}
		return RowCol;
	}
}

namespace Wildfire::ScenarioBuilder
{
	bool Build(const FWildfireScenarioRequest& Request, const FWildfireConfig& Config, const FString& TilesDirectory,
		FWildfireScenario& Out, FWildfireTerrain& OutTile, FWildfireTerrain& OutWindow, FString& OutError)
	{
		const FScenarioConfig& Sc = Config.Scenario;
		FRandomStream Rng(Request.Seed);
		Out = FWildfireScenario();
		Out.Seed = Request.Seed;

		// ---- 1. the map
		FWildfireTerrain Tile;
		const FString& Wanted = Request.TileId;
		if (Wanted.Equals(TEXT("synthetic"), ESearchCase::IgnoreCase))
		{
			Tile = FWildfireTerrain::MakeSynthetic(2 * MapCells, Request.Seed);
		}
		else
		{
			TArray<FWildfireTileInfo> Tiles = ListTiles(TilesDirectory);
			const FWildfireTileInfo* Chosen = nullptr;
			if (!Wanted.IsEmpty())
			{
				Chosen = Tiles.FindByPredicate([&Wanted](const FWildfireTileInfo& T) { return T.TileId == Wanted; });
				if (!Chosen)
				{
					OutError = FString::Printf(TEXT("tile '%s' not found in %s"), *Wanted, *TilesDirectory);
					return false;
				}
			}
			else
			{
				TArray<const FWildfireTileInfo*> Pool;
				for (const FWildfireTileInfo& T : Tiles)
				{
					if (T.Split == Request.Split)
					{
						Pool.Add(&T);
					}
				}
				if (Pool.Num() > 0)
				{
					Chosen = Pool[Rng.RandRange(0, Pool.Num() - 1)];
				}
			}
			// Hard rule: never run on the frozen test set unless explicitly asked (evaluation).
			if (Chosen && Chosen->Split == TEXT("test") && !Request.bAllowTestTiles)
			{
				OutError = FString::Printf(TEXT("tile '%s' is a frozen TEST tile; set bAllowTestTiles for evaluation only"), *Chosen->TileId);
				return false;
			}
			if (Chosen)
			{
				if (!FWildfireTerrain::LoadTile(Chosen->Directory, Tile, OutError))
				{
					return false;
				}
			}
			else
			{
				UE_LOG(LogWildfireSim, Warning, TEXT("No '%s' tiles in %s: using a synthetic map"), *Request.Split, *TilesDirectory);
				Tile = FWildfireTerrain::MakeSynthetic(2 * MapCells, Request.Seed);
			}
		}
		if (Tile.Width < MapCells || Tile.Height < MapCells)
		{
			OutError = FString::Printf(TEXT("tile %s is %dx%d, smaller than the %d-cell window"), *Tile.TileId, Tile.Width, Tile.Height, MapCells);
			return false;
		}
		Out.TileId = Tile.TileId;
		Out.TileName = Tile.Name;
		Out.Split = Tile.Split;

		// ---- 2. weather and time (sampled in the real-world frame, before map variation)
		const bool bHotDry = Request.WindSpeedMps < 0.f && Request.MoistureClass < 0 && Rng.FRand() < Sc.HotDryWindProb;
		Out.bHotDryWind = bHotDry;
		float WindFrom = Request.WindFromDeg >= 0.f ? Request.WindFromDeg
			: bHotDry ? WrapDeg(Sc.HotDryWindMeanDeg + Sc.HotDryWindStdDeg * Gaussian(Rng)) : SampleWindDirection(Sc, Rng);
		Out.WindSpeedMps = Request.WindSpeedMps >= 0.f ? Request.WindSpeedMps
			: bHotDry ? Rng.FRandRange(Sc.HotDryWindSpeedMps.X, Sc.HotDryWindSpeedMps.Y)
			: Rng.FRandRange(Sc.WindSpeedMps.X, Sc.WindSpeedMps.Y);
		if (Request.MoistureClass >= 1 && Request.MoistureClass <= 3)
		{
			Out.MoistureClass = Request.MoistureClass;
		}
		else if (bHotDry)
		{
			Out.MoistureClass = 1;
		}
		else
		{
			const float P = Rng.FRand() * (Sc.ProbVeryDry + Sc.ProbDry + Sc.ProbModerate);
			Out.MoistureClass = P < Sc.ProbVeryDry ? 1 : (P < Sc.ProbVeryDry + Sc.ProbDry ? 2 : 3);
		}
		if (Request.StartHour >= 0.f)
		{
			Out.StartHour = FMath::Fmod(Request.StartHour, 24.f);
		}
		else if (Rng.FRand() < Sc.DayProb)
		{
			Out.StartHour = Rng.FRandRange(Sc.DayHours.X, Sc.DayHours.Y);
		}
		else
		{
			const float NightSpan = 24.f - (Sc.DayHours.Y - Sc.DayHours.X);
			Out.StartHour = FMath::Fmod(Sc.DayHours.Y + Rng.FRand() * NightSpan, 24.f);
		}
		Out.AlarmDelayMin = Request.AlarmDelayMin >= 0.f ? Request.AlarmDelayMin : Rng.FRandRange(Sc.AlarmDelayMin.X, Sc.AlarmDelayMin.Y);
		if (Sc.bWindShift)
		{
			Out.WindShiftAtMin = Rng.FRandRange(Sc.WindShiftTimeMin.X, Sc.WindShiftTimeMin.Y);
			Out.WindShiftDeltaDeg = Rng.FRandRange(Sc.WindShiftDeltaDeg.X, Sc.WindShiftDeltaDeg.Y) * (Rng.FRand() < 0.5f ? -1.f : 1.f);
		}

		// ---- 3. map variation (training): rotate/flip with the wind, load noise, terrain scale
		const bool bVariation = Request.Variation < 0 ? Sc.bVariation : Request.Variation > 0;
		const int32 SrcW = Tile.Width;
		const int32 SrcH = Tile.Height;
		if (bVariation)
		{
			if (Sc.bRotateFlip)
			{
				Out.Rotation = Rng.RandRange(0, 3);
				Out.bFlip = Rng.FRand() < 0.5f;
				Tile.Rotate90(Out.Rotation);
				WindFrom = WrapDeg(WindFrom + 90.f * Out.Rotation);
				if (Out.bFlip)
				{
					Tile.FlipEastWest();
					WindFrom = WrapDeg(360.f - WindFrom);
				}
			}
			Out.TerrainScale = Rng.FRandRange(Sc.TerrainExaggeration.X, Sc.TerrainExaggeration.Y);
			Tile.ExaggerateTerrain(Out.TerrainScale);
			ApplyLoadNoise(Tile, Sc.FuelLoadSigma, Sc.NoiseSmoothCells, Rng);
		}
		Out.WindFromDeg = WindFrom;
		Tile.Derive(Config.Fire, Config.Crew.VillageCoreNeighbours);

		// ---- 4. ignition, then the window centred on it
		FIntPoint First;
		if (Request.IgnitionRowCol.X >= 0 && Request.IgnitionRowCol.Y >= 0)
		{
			First = TransformCell(Request.IgnitionRowCol, SrcW, SrcH, Out.Rotation, Out.bFlip);
			if (!Tile.InBounds(First.X, First.Y) || !Tile.IsBurnable(Tile.Index(First.X, First.Y)))
			{
				OutError = TEXT("requested ignition cell is outside the tile or cannot burn");
				return false;
			}
		}
		else
		{
			const TArray<uint8> Near = NearValueMask(Tile, FMath::RoundToInt(Sc.NearValueRadiusM / Tile.CellM));
			const int32 Cell = SampleIgnition(Tile, Sc, Rng, Near);
			if (Cell == INDEX_NONE)
			{
				OutError = TEXT("the tile has no burnable cell");
				return false;
			}
			First = FIntPoint(Cell / Tile.Width, Cell % Tile.Width);
		}
		const int32 Row0 = FMath::Clamp(First.X - MapCells / 2, 0, Tile.Height - MapCells);
		const int32 Col0 = FMath::Clamp(First.Y - MapCells / 2, 0, Tile.Width - MapCells);
		Out.WindowOrigin = FIntPoint(Row0, Col0);
		OutWindow = Tile.Crop(Row0, Col0, MapCells);
		OutWindow.Derive(Config.Fire, Config.Crew.VillageCoreNeighbours);
		Out.Ignitions.Add(FIntPoint(First.X - Row0, First.Y - Col0));
		Out.IgnitionDelaysMin.Add(0.f);

		const int32 NumFires = FMath::Clamp(Request.NumFires > 0 ? Request.NumFires : Sc.NumFires, 1, 3);
		for (int32 F = 1, Tries = 0; F < NumFires && Tries < 2000; ++Tries)
		{
			const int32 R = Rng.RandRange(0, MapCells - 1);
			const int32 C = Rng.RandRange(0, MapCells - 1);
			if (!OutWindow.IsBurnable(OutWindow.Index(R, C)))
			{
				continue;
			}
			bool bFar = true;
			for (const FIntPoint& P : Out.Ignitions)
			{
				bFar &= FMath::Max(FMath::Abs(P.X - R), FMath::Abs(P.Y - C)) >= Sc.MinSeparationCells;
			}
			if (bFar)
			{
				Out.Ignitions.Add(FIntPoint(R, C));
				Out.IgnitionDelaysMin.Add(Sc.ExtraFireDelaysMin.Num() > 0
					? Sc.ExtraFireDelaysMin[Rng.RandRange(0, Sc.ExtraFireDelaysMin.Num() - 1)] : 0.f);
				++F;
			}
		}

		// ---- 5. bases, water and the staging point (window frame, metres)
		const FVector2D Center(WindowSizeM * 0.5f, WindowSizeM * 0.5f);
		const FVector2D FireM = CellCenterM(Out.Ignitions[0].X, Out.Ignitions[0].Y);
		Out.HeliBase = Center + BearingVector(Rng.FRandRange(0.f, 360.f)) * (Rng.FRandRange(Config.Heli.BaseDistanceKm.X, Config.Heli.BaseDistanceKm.Y) * 1000.f);

		Out.DipSites = Sc.bPreferRealDipSites ? SitePoints(Tile, Tile.DipSite, Out.WindowOrigin) : TArray<FVector2D>();
		if (Out.DipSites.Num() == 0)
		{
			Out.bDipSiteAssumed = true;
			Out.DipSites.Add(Center + BearingVector(Rng.FRandRange(0.f, 360.f)) * (Rng.FRandRange(Sc.DipSiteDistanceKm.X, Sc.DipSiteDistanceKm.Y) * 1000.f));
		}

		Out.WaterPoints = SitePoints(Tile, Tile.WaterPoint, Out.WindowOrigin);
		const bool bWaterInWindow = Out.WaterPoints.ContainsByPredicate([](const FVector2D& P)
		{
			return P.X >= 0.f && P.Y >= 0.f && P.X < WindowSizeM && P.Y < WindowSizeM;
		});
		if (!bWaterInWindow)
		{
			Out.WaterPoints.Add(Center + BearingVector(Rng.FRandRange(0.f, 360.f)) * (Config.Crew.OffmapWaterPointKm * 1000.f));
		}

		const FVector2D FireInTile = FireM + FVector2D(Col0 * Tile.CellM, Row0 * Tile.CellM);
		FVector2D StationInTile;
		if (FindStationVillage(Tile, Config.Crew.StationMinCells, FireInTile, StationInTile))
		{
			Out.CrewStation = StationInTile - FVector2D(Col0 * Tile.CellM, Row0 * Tile.CellM);
		}
		else
		{
			Out.CrewStation = Center + BearingVector(Rng.FRandRange(0.f, 360.f)) * (Config.Crew.OffmapStationKm * 1000.f);
		}

		// Staging/ICP: upwind of the ignition (wind "from" bearing points upwind).
		Out.Staging = FireM + BearingVector(Out.WindFromDeg) * (Config.Crew.StagingDistanceCells * Tile.CellM);

		// ---- 6. per-unit turnout times
		for (EUnitType Type : V1Fleet())
		{
			const FVector2D Range = Type == EUnitType::Heli ? Config.Heli.TurnoutMin
				: Type == EUnitType::Crew ? Config.Crew.TurnoutMin : FVector2D::ZeroVector;
			Out.TurnoutMin.Add(Rng.FRandRange(Range.X, Range.Y));
		}

		OutTile = MoveTemp(Tile);
		return true;
	}
}
