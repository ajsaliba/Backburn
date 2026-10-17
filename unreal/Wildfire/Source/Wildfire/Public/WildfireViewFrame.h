// Where simulation things go in the Unreal world.
//
// Simulation: metres from the window's top-left corner, x east, y south (episode-file frame).
// World:      centimetres, +X east, +Y south, +Z up, window top-left at the origin. This is the
//             same orientation UE's GeoReferencing uses for a flat planet, so lat/lon conversion works.
// Height:     (elevation - lowest elevation of the tile) x vertical exaggeration.

#pragma once

#include "CoreMinimal.h"

struct FWildfireTerrain;

struct WILDFIRE_API FWildfireViewFrame
{
	const FWildfireTerrain* Tile = nullptr;
	/** Tile top-left corner in the window frame, metres (= -window origin x 30 m). */
	FVector2D TileOriginM = FVector2D::ZeroVector;
	float BaseElevationM = 0.f;
	float Exaggeration = 1.f;

	void Setup(const FWildfireTerrain& InTile, const FIntPoint& WindowOriginRowCol, float InExaggeration);
	bool IsValid() const { return Tile != nullptr; }

	/** Width of the drawn hills beyond the tile (helibases and assumed dip sites lie 5-25 km out). */
	static constexpr float SkirtM = 12000.f;

	/** Ground height (world cm) under a point, bilinear over the tile's cell elevations (clamped at the tile edge). */
	float GroundZ(const FVector2D& PosM) const;

	/** Drawn surface height (world cm) anywhere: the tile, then hills fading from its edge over SkirtM. */
	float SurfaceZ(const FVector2D& PosM) const;

	/** World location of a simulation point at HeightM above the drawn surface. */
	FVector ToWorld(const FVector2D& PosM, float HeightM = 0.f) const;

	/** Simulation point under a world location. */
	static FVector2D ToSimM(const FVector& World) { return FVector2D(World.X, World.Y) / 100.0; }

	/** Window cell under a world location; false outside the 128 x 128 window. */
	static bool WorldToCell(const FVector& World, int32& OutRow, int32& OutCol);

	/** Centre of a window cell, on the ground. */
	FVector CellWorld(int32 Row, int32 Col, float HeightM = 0.f) const;

	/** Tile layers at a simulation point (land cover code, tile cell index). */
	int32 TileCellAt(const FVector2D& PosM) const;
};
