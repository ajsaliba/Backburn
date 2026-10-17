#include "Units/GroundRouter.h"

#include "Algo/Reverse.h"
#include "Fire/FireGrid.h"
#include "Map/WildfireTerrain.h"

namespace Wildfire::GroundRouter
{
	float ToblerFactor(float SignedGrade)
	{
		return FMath::Exp(-3.5f * FMath::Abs(SignedGrade + 0.05f)) / FMath::Exp(-3.5f * 0.05f);
	}

	bool IsDrivable(const FWildfireTerrain& Terrain, const FFireGrid& Fire, int32 Cell)
	{
		return Terrain.RoutingFactor[Cell] > 0.f && Fire.GetState(Cell) != ECellState::Burning;
	}

	namespace
	{
		FVector2D ClampIntoWindow(const FWildfireTerrain& T, const FVector2D& P)
		{
			const float Eps = 0.5f * T.CellM;
			return FVector2D(FMath::Clamp(P.X, Eps, T.SizeXM() - Eps), FMath::Clamp(P.Y, Eps, T.SizeYM() - Eps));
		}

		struct FNode
		{
			float F;
			int32 Cell;
			bool operator<(const FNode& Other) const { return F < Other.F; }
		};
	}

	TArray<FRouteLeg> FindRoute(const FWildfireTerrain& Terrain, const FFireGrid& Fire, const FCrewConfig& Crew,
		const FVector2D& From, const FVector2D& To, const TFunction<float(int32)>& ArrivalFromNow, float MarginMin)
	{
		TArray<FRouteLeg> Legs;
		const float DriveMPerMin = Crew.DriveSpeedKmh * 1000.f / 60.f;
		const float CellM = Terrain.CellM;

		// Off-window ends are joined by straight lines to the nearest window point.
		const FVector2D StartIn = ClampIntoWindow(Terrain, From);
		const FVector2D EndIn = ClampIntoWindow(Terrain, To);
		if (!StartIn.Equals(From, 1.f))
		{
			Legs.Add({StartIn, DriveMPerMin});
		}

		int32 Sr, Sc, Er, Ec;
		Terrain.CellAt(StartIn, Sr, Sc);
		Terrain.CellAt(EndIn, Er, Ec);
		const int32 W = Terrain.Width;
		const int32 Start = Terrain.Index(Sr, Sc);
		const int32 Goal = Terrain.Index(Er, Ec);

		if (Start != Goal)
		{
			// A* in minutes; heuristic = straight-line time at the best possible speed.
			const int32 N = Terrain.Num();
			TArray<float> Cost;
			Cost.Init(TNumericLimits<float>::Max(), N);
			TArray<int32> Parent;
			Parent.Init(INDEX_NONE, N);
			TArray<FNode> Open;
			const float MaxSpeed = DriveMPerMin * ToblerFactor(-0.05f);
			auto Heuristic = [&](int32 Cell)
			{
				const float Dr = float(Cell / W - Er);
				const float Dc = float(Cell % W - Ec);
				return FMath::Sqrt(Dr * Dr + Dc * Dc) * CellM / MaxSpeed;
			};
			Cost[Start] = 0.f;
			Open.HeapPush({Heuristic(Start), Start});
			int32 Best = Start;
			float BestH = Heuristic(Start);
			while (Open.Num() > 0)
			{
				FNode Node;
				Open.HeapPop(Node, EAllowShrinking::No);
				const int32 Cell = Node.Cell;
				if (Cell == Goal)
				{
					Best = Goal;
					break;
				}
				if (Node.F > Cost[Cell] + Heuristic(Cell) + 1e-4f)
				{
					continue; // stale entry
				}
				const float H = Heuristic(Cell);
				if (H < BestH)
				{
					BestH = H;
					Best = Cell;
				}
				const int32 R = Cell / W;
				const int32 C = Cell % W;
				for (int32 D = 0; D < FFireGrid::NumDirs; ++D)
				{
					const int32 Nr = R + FFireGrid::DirRow[D];
					const int32 Nc = C + FFireGrid::DirCol[D];
					if (!Terrain.InBounds(Nr, Nc))
					{
						continue;
					}
					const int32 Next = Terrain.Index(Nr, Nc);
					if (!IsDrivable(Terrain, Fire, Next))
					{
						continue;
					}
					const float Dist = (D % 2 == 0) ? CellM : CellM * UE_SQRT_2;
					const float Grade = (Terrain.Elevation[Next] - Terrain.Elevation[Cell]) / Dist;
					if (FMath::Abs(Grade) > Crew.MaxGrade)
					{
						continue;
					}
					const float Factor = 0.5f * (Terrain.RoutingFactor[Cell] + Terrain.RoutingFactor[Next]);
					const float Speed = DriveMPerMin * FMath::Max(Factor, 0.05f) * ToblerFactor(Grade);
					const float NewCost = Cost[Cell] + Dist / Speed;
					if (ArrivalFromNow && ArrivalFromNow(Next) < NewCost + MarginMin)
					{
						continue; // the fire gets there first (or too close behind us)
					}
					if (NewCost < Cost[Next])
					{
						Cost[Next] = NewCost;
						Parent[Next] = Cell;
						Open.HeapPush({NewCost + Heuristic(Next), Next});
					}
				}
			}

			// Walk back from the goal (or the closest reachable cell) and turn the cells into legs.
			TArray<int32> Cells;
			for (int32 Cell = Best; Cell != INDEX_NONE && Cell != Start; Cell = Parent[Cell])
			{
				Cells.Add(Cell);
			}
			Algo::Reverse(Cells);
			int32 Prev = Start;
			for (int32 Cell : Cells)
			{
				const FVector2D P((Cell % W + 0.5f) * CellM, (Cell / W + 0.5f) * CellM);
				const float Dist = (Cell % W != Prev % W && Cell / W != Prev / W) ? CellM * UE_SQRT_2 : CellM;
				const float Grade = (Terrain.Elevation[Cell] - Terrain.Elevation[Prev]) / Dist;
				const float Factor = 0.5f * (Terrain.RoutingFactor[Cell] + Terrain.RoutingFactor[Prev]);
				Legs.Add({P, DriveMPerMin * FMath::Max(Factor, 0.05f) * ToblerFactor(Grade)});
				Prev = Cell;
			}
			if (Best != Goal)
			{
				return Legs; // unreachable: stop at the closest reachable cell
			}
		}

		// Last metres inside the goal cell, then off-window to the true target if needed.
		Legs.Add({EndIn, DriveMPerMin * FMath::Max(Terrain.RoutingFactor[Goal], 0.2f)});
		if (!EndIn.Equals(To, 1.f))
		{
			Legs.Add({To, DriveMPerMin});
		}
		return Legs;
	}
}
