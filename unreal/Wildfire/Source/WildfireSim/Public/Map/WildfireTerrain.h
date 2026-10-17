// Static layers of a map (§5.2): elevation, land cover, canopy, value, water points, dip sites,
// plus what we derive from them once (fuel model, fuel category, slope, aspect, truck speed).
//
// The same struct holds a full tile (256 x 256 cells from the course repo) and the 128 x 128
// window the simulation runs on (Crop). Row 0 is the north edge, column 0 the west edge.

#pragma once

#include "CoreMinimal.h"
#include "WildfireConfig.h"

struct WILDFIRESIM_API FWildfireTerrain
{
	// ---- identity
	FString TileId = TEXT("synthetic");
	FString Name = TEXT("Synthetic terrain");
	/** train | val | test | synthetic. Test tiles are the frozen held-out set: never train on them. */
	FString Split = TEXT("synthetic");
	double CenterLat = 33.8;
	double CenterLon = 35.7;
	float CellM = 30.f;
	/** Projected CRS of the source rasters (e.g. EPSG:32636, UTM 36N) and the UTM corner of cell (0, 0).
	 *  Empty when unknown or when map variation rotated/mirrored the map (then it is no longer geographic). */
	FString Crs;
	double OriginEasting = 0.0;
	double OriginNorthing = 0.0;

	int32 Width = 0;
	int32 Height = 0;

	// ---- loaded layers (row-major, Width * Height)
	TArray<float> Elevation;  // metres above sea level
	TArray<uint8> LandCover;  // ESA WorldCover code
	TArray<float> Canopy;     // 0-1
	TArray<float> Value;      // value weight per cell (village 100, cedar 50, farm 20 ...)
	TArray<uint8> WaterPoint; // 1 = crews can refill here
	TArray<uint8> DipSite;    // 1 = helicopters can fill here (sea edge, large reservoir)
	TArray<float> LoadMult;   // per-cell fuel load multiplier (map variation), 1 by default

	// ---- derived by Derive()
	TArray<int8> Fuel;                 // index into FFireConfig::FuelModels, -1 = never burns
	TArray<uint8> LoadIndex;           // index into FFireConfig::LoadMultipliers
	TArray<EFuelCategory> Category;
	TArray<float> TanSlope;            // tangent of the terrain slope
	TArray<float> UpslopeBearingDeg;   // compass bearing of steepest ascent
	TArray<float> RoutingFactor;       // x truck drive speed, 0 = impassable
	/** Offset of this terrain inside its source tile (set by Crop). */
	int32 SourceRow0 = 0;
	int32 SourceCol0 = 0;

	int32 Num() const { return Width * Height; }
	int32 Index(int32 Row, int32 Col) const { return Row * Width + Col; }
	bool InBounds(int32 Row, int32 Col) const { return Row >= 0 && Col >= 0 && Row < Height && Col < Width; }
	bool IsBurnable(int32 Cell) const { return Fuel.IsValidIndex(Cell) && Fuel[Cell] >= 0; }
	float SizeXM() const { return Width * CellM; }
	float SizeYM() const { return Height * CellM; }

	/** Cell containing a point in metres from the top-left corner; false if outside. */
	bool CellAt(const FVector2D& PosM, int32& OutRow, int32& OutCol) const;

	/**
	 * Derive fuel, category, load index, routing factor, slope and aspect from the loaded layers.
	 * Built-up cells with VillageCoreNeighbours built-up neighbours are closed to trucks (narrow lanes).
	 * Value comes from the land-cover rules when the source had no value layer.
	 */
	void Derive(const FFireConfig& Config, int32 VillageCoreNeighbours = 8);

	/** A Size x Size window starting at (Row0, Col0); derived layers are recomputed by the caller. */
	FWildfireTerrain Crop(int32 Row0, int32 Col0, int32 Size) const;

	/** Rotate the map 90 degrees clockwise, Times times (map variation). */
	void Rotate90(int32 Times);

	/** Mirror the map east-west (map variation). */
	void FlipEastWest();

	/** Scale elevation around its mean (map variation: mild terrain exaggeration). */
	void ExaggerateTerrain(float Factor);

	// ---- sources

	/** Load a tile exported by Tools/export_tile.py: <Dir>/tile.json + raw little-endian layers. */
	static bool LoadTile(const FString& Directory, FWildfireTerrain& Out, FString& OutError);

	/** A seeded, Lebanon-like synthetic map (ridges, valleys, pine forest, maquis, farms, villages, a reservoir). */
	static FWildfireTerrain MakeSynthetic(int32 Size, int32 Seed);

	/** Uniform land cover on a plane; TanSlope > 0 makes the ground rise toward the north (tests). */
	static FWildfireTerrain MakeUniform(int32 Width, int32 Height, int32 LandCoverCode, float TanSlopeNorth = 0.f);
};

/** The tiles found on disk (Data/Tiles/<id>/tile.json). */
struct WILDFIRESIM_API FWildfireTileInfo
{
	FString TileId;
	FString Name;
	FString Split;
	FString Directory;
};

namespace Wildfire
{
	/** Default tile folder: <Project>/Data/Tiles. */
	WILDFIRESIM_API FString DefaultTilesDirectory();

	/** Every tile in a folder, sorted by id. */
	WILDFIRESIM_API TArray<FWildfireTileInfo> ListTiles(const FString& TilesDirectory);
}
