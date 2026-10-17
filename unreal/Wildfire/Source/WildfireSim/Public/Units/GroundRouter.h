// Where an engine truck can drive, and the fastest way to get somewhere (A* over cells).
//
// Travel time of a step = distance / (drive speed x land-cover factor x Tobler slope factor).
// Impassable: water/wetland (factor 0), village cores, grades steeper than MaxGrade, and burning cells.
// Positions outside the window (stations, staging points off the map) are reached in a straight
// line at drive speed from the window cell closest to them.

#pragma once

#include "CoreMinimal.h"
#include "WildfireConfig.h"

struct FWildfireTerrain;
class FFireGrid;

/** One straight piece of a route, driven at one speed. */
struct FRouteLeg
{
	FVector2D To = FVector2D::ZeroVector;
	float SpeedMPerMin = 1.f;
};

namespace Wildfire::GroundRouter
{
	/** Tobler hiking function relative to flat ground: exp(-3.5 |s + 0.05|) / exp(-3.5 * 0.05). */
	WILDFIRESIM_API float ToblerFactor(float SignedGrade);

	/**
	 * Fastest route from From to To (metres, window frame); falls back to the reachable cell closest to To.
	 * With ArrivalFromNow (predicted minutes until the fire reaches a cell), the route is time-aware:
	 * a cell may only be entered if the truck gets there at least MarginMin before the fire does
	 * (LCES: never drive into the fire's path; when escaping, just outrun it).
	 */
	WILDFIRESIM_API TArray<FRouteLeg> FindRoute(const FWildfireTerrain& Terrain, const FFireGrid& Fire,
		const FCrewConfig& Crew, const FVector2D& From, const FVector2D& To,
		const TFunction<float(int32)>& ArrivalFromNow = {}, float MarginMin = 0.f);

	/** Can a truck stand on this cell right now? */
	WILDFIRESIM_API bool IsDrivable(const FWildfireTerrain& Terrain, const FFireGrid& Fire, int32 Cell);
}
