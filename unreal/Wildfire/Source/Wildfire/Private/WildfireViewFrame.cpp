#include "WildfireViewFrame.h"

#include "Map/WildfireTerrain.h"
#include "WildfireContract.h"

void FWildfireViewFrame::Setup(const FWildfireTerrain& InTile, const FIntPoint& WindowOriginRowCol, float InExaggeration)
{
	Tile = &InTile;
	TileOriginM = FVector2D(-WindowOriginRowCol.Y * InTile.CellM, -WindowOriginRowCol.X * InTile.CellM);
	Exaggeration = InExaggeration;
	BaseElevationM = TNumericLimits<float>::Max();
	for (float E : InTile.Elevation)
	{
		BaseElevationM = FMath::Min(BaseElevationM, E);
	}
}

float FWildfireViewFrame::GroundZ(const FVector2D& PosM) const
{
	if (!Tile || Tile->Num() == 0)
	{
		return 0.f;
	}
	// Elevations are cell-centre samples: interpolate between the four nearest centres.
	const FVector2D Local = (PosM - TileOriginM) / Tile->CellM - FVector2D(0.5, 0.5);
	const int32 C0 = FMath::Clamp(FMath::FloorToInt(Local.X), 0, Tile->Width - 1);
	const int32 R0 = FMath::Clamp(FMath::FloorToInt(Local.Y), 0, Tile->Height - 1);
	const int32 C1 = FMath::Min(C0 + 1, Tile->Width - 1);
	const int32 R1 = FMath::Min(R0 + 1, Tile->Height - 1);
	const float Fx = FMath::Clamp(float(Local.X - C0), 0.f, 1.f);
	const float Fy = FMath::Clamp(float(Local.Y - R0), 0.f, 1.f);
	const float E = FMath::Lerp(
		FMath::Lerp(Tile->Elevation[Tile->Index(R0, C0)], Tile->Elevation[Tile->Index(R0, C1)], Fx),
		FMath::Lerp(Tile->Elevation[Tile->Index(R1, C0)], Tile->Elevation[Tile->Index(R1, C1)], Fx), Fy);
	return (E - BaseElevationM) * Exaggeration * 100.f;
}

namespace
{
	float Hash01(int32 X, int32 Y)
	{
		uint32 H = (uint32)X * 73856093u ^ (uint32)Y * 19349663u;
		H = (H ^ (H >> 13)) * 1274126177u;
		return ((H ^ (H >> 16)) & 0xFFFF) / 65535.f;
	}

	float SmoothNoise(float X, float Y)
	{
		const int32 X0 = FMath::FloorToInt(X), Y0 = FMath::FloorToInt(Y);
		const float Fx = FMath::SmoothStep(0.f, 1.f, X - X0), Fy = FMath::SmoothStep(0.f, 1.f, Y - Y0);
		return FMath::Lerp(FMath::Lerp(Hash01(X0, Y0), Hash01(X0 + 1, Y0), Fx), FMath::Lerp(Hash01(X0, Y0 + 1), Hash01(X0 + 1, Y0 + 1), Fx), Fy);
	}
}

float FWildfireViewFrame::SurfaceZ(const FVector2D& PosM) const
{
	if (!Tile)
	{
		return 0.f;
	}
	const FVector2D Min = TileOriginM;
	const FVector2D Max = TileOriginM + FVector2D(Tile->SizeXM(), Tile->SizeYM());
	const FVector2D Edge(FMath::Clamp(PosM.X, Min.X, Max.X), FMath::Clamp(PosM.Y, Min.Y, Max.Y));
	const float EdgeZ = GroundZ(Edge);
	const float Out = float((PosM - Edge).Size());
	if (Out <= 0.f)
	{
		return EdgeZ;
	}
	// Beyond the tile: the edge height fades into low generic hills (0-430 m above the tile's lowest point).
	const float F = FMath::SmoothStep(0.f, SkirtM, Out);
	const float Hills = (350.f * SmoothNoise(PosM.X / 2200.f, PosM.Y / 2200.f) + 80.f * SmoothNoise(PosM.X / 700.f, PosM.Y / 700.f)) * 100.f * Exaggeration;
	return FMath::Lerp(EdgeZ, Hills, F);
}

FVector FWildfireViewFrame::ToWorld(const FVector2D& PosM, float HeightM) const
{
	return FVector(PosM.X * 100.0, PosM.Y * 100.0, SurfaceZ(PosM) + HeightM * 100.0);
}

bool FWildfireViewFrame::WorldToCell(const FVector& World, int32& OutRow, int32& OutCol)
{
	OutCol = FMath::FloorToInt(World.X / (Wildfire::CellSizeM * 100.0));
	OutRow = FMath::FloorToInt(World.Y / (Wildfire::CellSizeM * 100.0));
	return OutRow >= 0 && OutCol >= 0 && OutRow < Wildfire::MapCells && OutCol < Wildfire::MapCells;
}

FVector FWildfireViewFrame::CellWorld(int32 Row, int32 Col, float HeightM) const
{
	return ToWorld(Wildfire::CellCenterM(Row, Col), HeightM);
}

int32 FWildfireViewFrame::TileCellAt(const FVector2D& PosM) const
{
	if (!Tile)
	{
		return INDEX_NONE;
	}
	const FVector2D Local = (PosM - TileOriginM) / Tile->CellM;
	const int32 R = FMath::FloorToInt(Local.Y);
	const int32 C = FMath::FloorToInt(Local.X);
	return Tile->InBounds(R, C) ? Tile->Index(R, C) : INDEX_NONE;
}
