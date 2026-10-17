// FWildfireTerrain — the ground: a fine, smooth surface drawn over the simulator's 30 m cells.
//
// The simulator thinks in 128 x 128 cells of 30 m (contract v1), and drawing each cell as one flat-coloured square
// makes the map look like big pixels. The view does not have to share that grain. Here every cell is drawn with
// V x V smaller squares (catalog terrain.vertices_per_cell; 4 -> one vertex every 7.5 m), and each fine vertex gets:
//   - a height from a smooth (bicubic) curve through the cell-centre elevations, so hills are round, not stepped;
//   - a colour blended from the 3 x 3 nearest cell centres, weighted by (round) distance, so boundaries become
//     smooth curves instead of squares (edge_softness_cells sets how wide the fade is), bent by a smooth noise
//     (edge_jitter_cells) so forest edges and burn scars look natural instead of stair-stepped, plus a small
//     fine-grained colour mottle (detail_noise) so a field is not one flat colour.
// The cell a colour comes from is still the simulator's cell: nothing is invented, only drawn more finely.
//
// The mesh is split into one section per sector (8 x 8): when cells change state (start burning, burn out, get
// wet), only the sections near them are recoloured and re-uploaded. View only: the physics never reads this.
#pragma once

#include "CoreMinimal.h"
#include "ProceduralMeshComponent.h"

struct FWildfireVisualCatalog;
class UMaterialInterface;

class FWildfireTerrain
{
public:
	// Builds the surface (heights, normals, per-vertex colour sources). Elevation and LandCover: one value per cell.
	void Build(UProceduralMeshComponent* Mesh, UMaterialInterface* Material, TArrayView<const float> Elevation, TArrayView<const uint8> LandCover,
	           const FWildfireVisualCatalog& Catalog, float VerticalExaggeration);
	// Recolours the sections touched by cells whose state changed since the last call. Returns how many were updated.
	int32 UpdateColors(UProceduralMeshComponent* Mesh, TArrayView<const uint8> State, const FWildfireVisualCatalog& Catalog);
	// Height (cm above the lowest cell, exaggerated) of the drawn surface, so objects stand exactly on it.
	float HeightCm(double XMeters, double YMeters) const;
	bool IsBuilt() const { return Heights.Num() > 0; }

private:
	struct FSection
	{
		TArray<FVector> Vertices;
		TArray<FVector> Normals;
		TArray<FVector2D> UV0;
		TArray<FLinearColor> Colors;
		TArray<FProcMeshTangent> Tangents;
		TArray<int32> SourceCell;  // 9 per vertex: the cells whose colours are blended
		TArray<float> SourceWeight;  // 9 per vertex, summing to 1
		TArray<float> Detail;  // per-vertex brightness factor (mottle)
		bool bDirty = true;
	};

	FLinearColor CellColor(int32 Cell, uint8 State, const FWildfireVisualCatalog& Catalog) const;

	int32 PerCell = 4;  // fine vertices per cell side
	int32 FineSide = 0;  // fine squares per map side (cells × PerCell)
	double FineStepCm = 0.0;
	int32 DependRadius = 2;  // cells: how far a cell's colour reaches into the fine grid (blend + edge jitter)
	TArray<float> Heights;  // (FineSide + 1)^2 heights, cm
	TArray<FLinearColor> BaseColor;  // per cell: land-cover colour with its small per-cell variation
	TArray<uint8> ShownState;  // per cell: state the colours were last drawn for (255 = never)
	TArray<FSection> Sections;
};
