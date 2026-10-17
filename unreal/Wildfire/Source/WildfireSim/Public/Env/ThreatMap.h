// Threat map (§5.5 channel 9): how soon the fire will reach each cell if nobody acts.
//
// A Dijkstra search spreads "arrival time" out from every burning cell, a step costing
// distance / directional Rothermel ROS of the target cell (the same rates the fire uses).
// FIREBREAK, NONFUEL and BURNED cells block it; WET cells add their remaining wet time.
// threat = 1 - arrival / horizon, clipped to [0, 1]: 1 = burning now, 0 = not within the horizon.

#pragma once

#include "CoreMinimal.h"

class FFireGrid;
struct FWildfireTerrain;

namespace Wildfire
{
	/** Fill ArrivalMin (minutes from now, +inf if unreachable) and Threat (0-1) for every cell. */
	WILDFIRESIM_API void ComputeThreat(const FWildfireTerrain& Terrain, const FFireGrid& Fire, float Now,
		float WetDurationMin, float HorizonMin, TArray<float>& OutArrivalMin, TArray<float>& OutThreat);
}
