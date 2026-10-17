#include "Commanders/WildfireCommanders.h"

#include "Env/WildfireSimulation.h"

namespace
{
	int32 SectorOfPos(const FVector2D& PosM)
	{
		const int32 Col = FMath::Clamp(FMath::FloorToInt(PosM.X / Wildfire::CellSizeM), 0, Wildfire::MapCells - 1);
		const int32 Row = FMath::Clamp(FMath::FloorToInt(PosM.Y / Wildfire::CellSizeM), 0, Wildfire::MapCells - 1);
		return Wildfire::SectorOfCell(Row, Col);
	}

	FVector2D CellPos(int32 Cell)
	{
		return Wildfire::CellCenterM(Cell / Wildfire::MapCells, Cell % Wildfire::MapCells);
	}

	int32 NearestBurning(const FWildfireSimulation& Sim, const FVector2D& From)
	{
		int32 Best = INDEX_NONE;
		float BestD = TNumericLimits<float>::Max();
		for (int32 Cell : Sim.GetFire().BurningCells())
		{
			const float D = FVector2D::DistSquared(CellPos(Cell), From);
			if (D < BestD)
			{
				BestD = D;
				Best = Cell;
			}
		}
		return Best;
	}

	/** Base class: fills every slot with "stand down" and lets subclasses set the orders they want. */
	class FBaseCommander : public IWildfireCommander
	{
	protected:
		static int32 Safe(EUnitType Type)
		{
			return Type == EUnitType::Heli ? (int32)EHeliMode::Hold
				: Type == EUnitType::Crew ? (int32)ECrewMode::Retreat : (int32)EDroneMode::Return;
		}

		/** Set (sector, mode) of a slot, falling back to the safe mode when the mode is masked. */
		static void Order(const FWildfireSimulation& Sim, TArray<int32>& Action, int32 Slot, int32 Sector, int32 Mode)
		{
			const EUnitType Type = Sim.GetUnits()[Slot]->Type;
			Action[2 * Slot] = FMath::Clamp(Sector, 0, Wildfire::NumSectors - 1);
			Action[2 * Slot + 1] = Sim.IsModeLegal(Slot, Mode) ? Mode : Safe(Type);
		}

		static TArray<int32> StandDown(const FWildfireSimulation& Sim)
		{
			TArray<int32> Action;
			for (const TUniquePtr<FWildfireUnit>& U : Sim.GetUnits())
			{
				Action.Add(U->OrderSector);
				Action.Add(Safe(U->Type));
			}
			return Action;
		}
	};

	/** Baseline 1: never dispatch anything. Shows what the fire does on its own. */
	class FDoNothing final : public FBaseCommander
	{
	public:
		virtual FString Name() const override { return TEXT("do_nothing"); }
		virtual TArray<int32> Act(const FWildfireSimulation& Sim) override { return StandDown(Sim); }
	};

	/** Baseline 2: uniformly random legal (sector, mode) for every unit. */
	class FRandomCommander final : public FBaseCommander
	{
	public:
		virtual FString Name() const override { return TEXT("random"); }
		virtual void Reset(int32 Seed) override { Rng.Initialize(Seed * 7919 + 13); }
		virtual TArray<int32> Act(const FWildfireSimulation& Sim) override
		{
			TArray<int32> Action = StandDown(Sim);
			const auto& Units = Sim.GetUnits();
			for (int32 Slot = 0; Slot < Units.Num(); ++Slot)
			{
				TArray<int32> Legal;
				for (int32 M = 0; M < Wildfire::NumModes(Units[Slot]->Type); ++M)
				{
					if (Sim.IsModeLegal(Slot, M))
					{
						Legal.Add(M);
					}
				}
				Order(Sim, Action, Slot, Rng.RandRange(0, Wildfire::NumSectors - 1), Legal.Num() ? Legal[Rng.RandRange(0, Legal.Num() - 1)] : Safe(Units[Slot]->Type));
			}
			return Action;
		}

	private:
		FRandomStream Rng;
	};

	/** Baseline 3: every unit goes to the flames closest to it (what an untrained dispatcher does). */
	class FNearestFlames final : public FBaseCommander
	{
	public:
		virtual FString Name() const override { return TEXT("nearest_flames"); }
		virtual TArray<int32> Act(const FWildfireSimulation& Sim) override
		{
			TArray<int32> Action = StandDown(Sim);
			const auto& Units = Sim.GetUnits();
			for (int32 Slot = 0; Slot < Units.Num(); ++Slot)
			{
				const FWildfireUnit& U = *Units[Slot];
				const int32 Target = NearestBurning(Sim, U.Pos);
				if (Target == INDEX_NONE)
				{
					continue;
				}
				const int32 Sector = SectorOfPos(CellPos(Target));
				const int32 Mode = U.Type == EUnitType::Heli ? (int32)EHeliMode::Drop
					: U.Type == EUnitType::Crew ? (int32)ECrewMode::Attack : (int32)EDroneMode::Scan;
				Order(Sim, Action, Slot, Sector, Mode);
			}
			return Action;
		}
	};

	/** Baseline 4: hit the head of the fire (fastest-spreading flames); one crew cuts line ahead of it. */
	class FHeadFireFirst final : public FBaseCommander
	{
	public:
		virtual FString Name() const override { return TEXT("head_fire_first"); }
		virtual TArray<int32> Act(const FWildfireSimulation& Sim) override
		{
			TArray<int32> Action = StandDown(Sim);
			const FFireGrid& Fire = Sim.GetFire();
			int32 Head = INDEX_NONE;
			float BestRos = -1.f;
			for (int32 Cell : Fire.BurningCells())
			{
				if (Fire.HeadRos(Cell) > BestRos)
				{
					BestRos = Fire.HeadRos(Cell);
					Head = Cell;
				}
			}
			if (Head == INDEX_NONE)
			{
				return Action;
			}
			const FVector2D HeadPos = CellPos(Head);
			const float To = FMath::DegreesToRadians(Sim.WindFromDeg() + 180.f);
			const FVector2D Down(FMath::Sin(To), -FMath::Cos(To));
			const int32 HeadSector = SectorOfPos(HeadPos);
			const int32 AheadSector = SectorOfPos(HeadPos + Down * (Wildfire::SectorCells * Wildfire::CellSizeM));

			int32 CrewIndex = 0;
			const auto& Units = Sim.GetUnits();
			for (int32 Slot = 0; Slot < Units.Num(); ++Slot)
			{
				const FWildfireUnit& U = *Units[Slot];
				switch (U.Type)
				{
				case EUnitType::Heli:
					Order(Sim, Action, Slot, HeadSector, (int32)EHeliMode::Drop);
					break;
				case EUnitType::Crew:
					if (CrewIndex++ == 0)
					{
						Order(Sim, Action, Slot, AheadSector, (int32)ECrewMode::Line);
					}
					else
					{
						const int32 Flank = NearestBurning(Sim, U.Pos);
						Order(Sim, Action, Slot, SectorOfPos(CellPos(Flank)), (int32)ECrewMode::Attack);
					}
					break;
				case EUnitType::Drone:
					Order(Sim, Action, Slot, HeadSector, (int32)EDroneMode::Scan);
					break;
				}
			}
			return Action;
		}
	};

	/** Baseline 5: protect the most-threatened assets (value x threat map) first. */
	class FProtectAssets final : public FBaseCommander
	{
	public:
		virtual FString Name() const override { return TEXT("protect_assets"); }
		virtual TArray<int32> Act(const FWildfireSimulation& Sim) override
		{
			TArray<int32> Action = StandDown(Sim);
			const FWildfireTerrain& T = Sim.GetTerrain();
			const FFireGrid& Fire = Sim.GetFire();
			const TArray<float>& Threat = Sim.GetThreat();
			const TArray<float>& Arrival = Sim.GetArrivalMin();
			if (Fire.NumBurning() == 0)
			{
				return Action;
			}

			// Score each sector by the value it is about to lose.
			TArray<float> SectorRisk;
			SectorRisk.Init(0.f, Wildfire::NumSectors);
			int32 Asset = INDEX_NONE;
			float BestScore = 0.f;
			for (int32 I = 0; I < T.Num(); ++I)
			{
				const ECellState S = Fire.GetState(I);
				if ((S == ECellState::Unburned || S == ECellState::Wet) && Threat[I] > 0.f)
				{
					const float Score = T.Value[I] * Threat[I];
					SectorRisk[Wildfire::SectorOfCell(I / T.Width, I % T.Width)] += Score;
					if (T.Value[I] >= 20.f && Score > BestScore)
					{
						BestScore = Score;
						Asset = I;
					}
				}
			}
			const auto& Units = Sim.GetUnits();
			if (Asset == INDEX_NONE)
			{
				return FNearestFlames().Act(Sim); // nothing valuable threatened: plain initial attack
			}

			const FVector2D AssetPos = CellPos(Asset);
			const int32 FireNearAsset = NearestBurning(Sim, AssetPos);
			const int32 FireSector = SectorOfPos(CellPos(FireNearAsset));
			const int32 AssetSector = SectorOfPos(AssetPos);
			const bool bImminent = Arrival.IsValidIndex(Asset) && Arrival[Asset] < 30.f;

			int32 CrewIndex = 0;
			for (int32 Slot = 0; Slot < Units.Num(); ++Slot)
			{
				const FWildfireUnit& U = *Units[Slot];
				switch (U.Type)
				{
				case EUnitType::Heli:
					Order(Sim, Action, Slot, FireSector, (int32)EHeliMode::Drop);
					break;
				case EUnitType::Crew:
					// First crew: line around the asset's sector, or direct attack if the fire is about to arrive.
					if (CrewIndex++ == 0 && !bImminent && AssetSector != FireSector)
					{
						Order(Sim, Action, Slot, AssetSector, (int32)ECrewMode::Line);
					}
					else
					{
						Order(Sim, Action, Slot, FireSector, (int32)ECrewMode::Attack);
					}
					break;
				case EUnitType::Drone:
					Order(Sim, Action, Slot, FireSector, (int32)EDroneMode::Scan);
					break;
				}
			}
			return Action;
		}
	};
}

namespace Wildfire
{
	TUniquePtr<IWildfireCommander> MakeCommander(EWildfireCommander Kind)
	{
		switch (Kind)
		{
		case EWildfireCommander::DoNothing: return MakeUnique<FDoNothing>();
		case EWildfireCommander::Random: return MakeUnique<FRandomCommander>();
		case EWildfireCommander::NearestFlames: return MakeUnique<FNearestFlames>();
		case EWildfireCommander::HeadFireFirst: return MakeUnique<FHeadFireFirst>();
		case EWildfireCommander::ProtectAssets: return MakeUnique<FProtectAssets>();
		default: return nullptr;
		}
	}

	FString CommanderId(EWildfireCommander Kind)
	{
		switch (Kind)
		{
		case EWildfireCommander::DoNothing: return TEXT("do_nothing");
		case EWildfireCommander::Random: return TEXT("random");
		case EWildfireCommander::NearestFlames: return TEXT("nearest_flames");
		case EWildfireCommander::HeadFireFirst: return TEXT("head_fire_first");
		case EWildfireCommander::ProtectAssets: return TEXT("protect_assets");
		case EWildfireCommander::External: return TEXT("external");
		case EWildfireCommander::Manual: return TEXT("manual");
		}
		return TEXT("unknown");
	}
}
