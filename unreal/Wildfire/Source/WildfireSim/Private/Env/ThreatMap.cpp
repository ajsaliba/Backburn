#include "Env/ThreatMap.h"

#include "Fire/FireGrid.h"
#include "Map/WildfireTerrain.h"

namespace Wildfire
{
	namespace
	{
		struct FQueued
		{
			float Time;
			int32 Cell;
			bool operator<(const FQueued& Other) const { return Time < Other.Time; }
		};
	}

	void ComputeThreat(const FWildfireTerrain& Terrain, const FFireGrid& Fire, float Now, float WetDurationMin,
		float HorizonMin, TArray<float>& OutArrivalMin, TArray<float>& OutThreat)
	{
		const int32 N = Terrain.Num();
		const int32 W = Terrain.Width;
		const float Inf = TNumericLimits<float>::Max();
		OutArrivalMin.Init(Inf, N);
		OutThreat.Init(0.f, N);

		TArray<FQueued> Heap;
		for (int32 Cell : Fire.BurningCells())
		{
			if (Fire.GetState(Cell) == ECellState::Burning)
			{
				OutArrivalMin[Cell] = 0.f;
				Heap.HeapPush({0.f, Cell});
			}
		}

		while (Heap.Num() > 0)
		{
			FQueued Q;
			Heap.HeapPop(Q, EAllowShrinking::No);
			if (Q.Time > OutArrivalMin[Q.Cell] || Q.Time > HorizonMin)
			{
				continue;
			}
			const int32 R = Q.Cell / W;
			const int32 C = Q.Cell % W;
			for (int32 D = 0; D < FFireGrid::NumDirs; ++D)
			{
				const int32 Nr = R + FFireGrid::DirRow[D];
				const int32 Nc = C + FFireGrid::DirCol[D];
				if (!Terrain.InBounds(Nr, Nc))
				{
					continue;
				}
				const int32 J = Terrain.Index(Nr, Nc);
				const ECellState S = Fire.GetState(J);
				if (S != ECellState::Unburned && S != ECellState::Wet)
				{
					continue;
				}
				const float Ros = Fire.DirectionalRos(J, D);
				if (Ros <= 1e-4f)
				{
					continue;
				}
				const float Dist = (D % 2 == 0) ? Terrain.CellM : Terrain.CellM * UE_SQRT_2;
				// A cell next to the flames may already be most of the way to igniting: only the rest counts.
				const float Remaining = Q.Time == 0.f ? FMath::Clamp(1.f - Fire.GetProgress(J), 0.f, 1.f) : 1.f;
				float T = Q.Time + Remaining * Dist / Ros;
				if (S == ECellState::Wet)
				{
					T += Fire.WetFraction(J, Now) * WetDurationMin;
				}
				if (T < OutArrivalMin[J])
				{
					OutArrivalMin[J] = T;
					Heap.HeapPush({T, J});
				}
			}
		}

		const float Horizon = FMath::Max(HorizonMin, 1.f);
		for (int32 I = 0; I < N; ++I)
		{
			if (OutArrivalMin[I] < Inf)
			{
				OutThreat[I] = FMath::Clamp(1.f - OutArrivalMin[I] / Horizon, 0.f, 1.f);
			}
		}
	}
}
