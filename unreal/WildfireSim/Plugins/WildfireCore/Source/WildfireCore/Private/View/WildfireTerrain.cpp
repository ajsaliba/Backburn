#include "WildfireTerrain.h"

#include "Math/RandomStream.h"
#include "WfContract.h"
#include "WildfireVisualCatalog.h"

namespace
{
constexpr double kCmPerM = 100.0;
constexpr int32 kN = wf::kMapCells;
constexpr int32 kSources = 9;  // colour sources per fine vertex: the 3 x 3 nearest cells

// Smooth value noise in [0, 1]: random values on an integer lattice, blended with a smoothstep. Deterministic
// (same map, same look every time) and cheap; used to bend colour boundaries and to mottle colours.
float Hash01(int32 X, int32 Y, uint32 Seed)
{
	uint32 H = static_cast<uint32>(X) * 374761393u + static_cast<uint32>(Y) * 668265263u + Seed * 2246822519u;
	H = (H ^ (H >> 13)) * 1274126177u;
	H ^= H >> 16;
	return static_cast<float>(H & 0xFFFFFFu) / static_cast<float>(0xFFFFFFu);
}

float ValueNoise(double X, double Y, uint32 Seed)
{
	const int32 X0 = FMath::FloorToInt32(X), Y0 = FMath::FloorToInt32(Y);
	const float TX = FMath::SmoothStep(0.f, 1.f, static_cast<float>(X - X0));
	const float TY = FMath::SmoothStep(0.f, 1.f, static_cast<float>(Y - Y0));
	const float A = FMath::Lerp(Hash01(X0, Y0, Seed), Hash01(X0 + 1, Y0, Seed), TX);
	const float B = FMath::Lerp(Hash01(X0, Y0 + 1, Seed), Hash01(X0 + 1, Y0 + 1, Seed), TX);
	return FMath::Lerp(A, B, TY);
}

// Two octaves, centred on 0, range about [-1, 1].
float Noise2(double X, double Y, uint32 Seed)
{
	return 2.f * (0.67f * ValueNoise(X, Y, Seed) + 0.33f * ValueNoise(2.1 * X + 17.3, 2.1 * Y - 5.1, Seed + 1)) - 1.f;
}

// Catmull-Rom spline through P0..P3 at T in [0, 1] (between P1 and P2).
float CatmullRom(float P0, float P1, float P2, float P3, float T)
{
	return P1 + 0.5f * T * (P2 - P0 + T * (2.f * P0 - 5.f * P1 + 4.f * P2 - P3 + T * (3.f * (P1 - P2) + P3 - P0)));
}
}  // namespace

FLinearColor FWildfireTerrain::CellColor(int32 Cell, uint8 State, const FWildfireVisualCatalog& Catalog) const
{
	const FWildfireTerrainSpec& Look = Catalog.Terrain;
	switch (State)
	{
	case wf::BURNING: return Look.Burning;  // glowing embers under the flames
	case wf::BURNED: return Look.Burned;
	case wf::WET: return FMath::Lerp(BaseColor[Cell], Look.Wet, Look.WetBlend);
	case wf::FIREBREAK: return Look.Firebreak;
	default: return BaseColor[Cell];
	}
}

void FWildfireTerrain::Build(UProceduralMeshComponent* Mesh, UMaterialInterface* Material, TArrayView<const float> Elevation,
                             TArrayView<const uint8> LandCover, const FWildfireVisualCatalog& Catalog, float VerticalExaggeration)
{
	const FWildfireTerrainSpec& Look = Catalog.Terrain;
	PerCell = FMath::Clamp(Look.VerticesPerCell, 1, 8);
	FineSide = kN * PerCell;
	FineStepCm = wf::kCellSizeM * kCmPerM / PerCell;
	DependRadius = FMath::CeilToInt32(Look.EdgeJitterCells + 1.5f);

	// Cell colours: land cover with a small per-cell variation (fixed seed: the same look every time).
	FRandomStream Rng(20261017);
	BaseColor.SetNum(kN * kN);
	for (int32 I = 0; I < kN * kN; ++I)
	{
		const int32 Code = I < LandCover.Num() ? LandCover[I] : 0;
		BaseColor[I] = Catalog.Cover(Code).GroundColor * Rng.FRandRange(1.f - Look.ColorVariation, 1.f + Look.ColorVariation);
	}
	ShownState.Init(255, kN * kN);

	// Heights at every fine vertex: bicubic through the cell-centre elevations (cell (r, c) centre = (c + .5, r + .5)).
	float MinE = TNumericLimits<float>::Max();
	for (float E : Elevation)
	{
		MinE = FMath::Min(MinE, E);
	}
	auto E = [&](int32 Row, int32 Col) {
		const int32 R = FMath::Clamp(Row, 0, kN - 1), C = FMath::Clamp(Col, 0, kN - 1);
		const int32 I = R * kN + C;
		return I < Elevation.Num() ? Elevation[I] - MinE : 0.f;
	};
	const int32 Side = FineSide + 1;
	Heights.SetNum(Side * Side);
	for (int32 GY = 0; GY < Side; ++GY)
	{
		const double U = static_cast<double>(GY) / PerCell - 0.5;  // in cell-centre units
		const int32 R1 = FMath::FloorToInt32(U);
		const float TY = static_cast<float>(U - R1);
		for (int32 GX = 0; GX < Side; ++GX)
		{
			const double V = static_cast<double>(GX) / PerCell - 0.5;
			const int32 C1 = FMath::FloorToInt32(V);
			const float TX = static_cast<float>(V - C1);
			float Rows[4];
			for (int32 K = 0; K < 4; ++K)
			{
				const int32 R = R1 - 1 + K;
				Rows[K] = CatmullRom(E(R, C1 - 1), E(R, C1), E(R, C1 + 1), E(R, C1 + 2), TX);
			}
			Heights[GY * Side + GX] = FMath::Max(0.f, CatmullRom(Rows[0], Rows[1], Rows[2], Rows[3], TY)) * kCmPerM * VerticalExaggeration;
		}
	}
	auto H = [&](int32 GX, int32 GY) { return Heights[FMath::Clamp(GY, 0, FineSide) * Side + FMath::Clamp(GX, 0, FineSide)]; };

	// One section per sector; its own vertices (the shared edges are duplicated, with identical values).
	const int32 SecFine = wf::kSectorCells * PerCell;  // fine squares per section side
	const int32 SecSide = SecFine + 1;
	TArray<int32> Triangles;
	Triangles.Reserve(SecFine * SecFine * 12);
	for (int32 Y = 0; Y < SecFine; ++Y)
	{
		for (int32 X = 0; X < SecFine; ++X)
		{
			const int32 A = Y * SecSide + X, B = A + 1, C = A + SecSide + 1, D = A + SecSide;
			// Both windings, so the surface shows from any side whatever the material's culling.
			Triangles.Append({A, B, C, A, C, D});
			Triangles.Append({A, C, B, A, D, C});
		}
	}
	Mesh->ClearAllMeshSections();
	Sections.SetNum(wf::kNumSectors);
	const float Jitter = Look.EdgeJitterCells;
	const float InvSoft2 = 1.f / FMath::Square(FMath::Max(0.05f, Look.EdgeSoftnessCells));
	for (int32 S = 0; S < wf::kNumSectors; ++S)
	{
		FSection& Sec = Sections[S];
		const int32 GX0 = (S % wf::kSectorsPerSide) * SecFine, GY0 = (S / wf::kSectorsPerSide) * SecFine;
		const int32 Count = SecSide * SecSide;
		Sec.Vertices.SetNum(Count);
		Sec.Normals.SetNum(Count);
		Sec.UV0.SetNum(Count);
		Sec.Tangents.Init(FProcMeshTangent(1.f, 0.f, 0.f), Count);
		Sec.Colors.Init(FLinearColor::Black, Count);
		Sec.SourceCell.SetNum(Count * kSources);
		Sec.SourceWeight.SetNum(Count * kSources);
		Sec.Detail.SetNum(Count);
		Sec.bDirty = true;
		for (int32 Y = 0; Y < SecSide; ++Y)
		{
			for (int32 X = 0; X < SecSide; ++X)
			{
				const int32 K = Y * SecSide + X;
				const int32 GX = GX0 + X, GY = GY0 + Y;
				Sec.Vertices[K] = FVector(GX * FineStepCm, GY * FineStepCm, H(GX, GY));
				// Smooth normal from the fine heights (central differences), so the sun shades every small slope.
				const double DzDx = (H(GX + 1, GY) - H(GX - 1, GY)) / (2.0 * FineStepCm);
				const double DzDy = (H(GX, GY + 1) - H(GX, GY - 1)) / (2.0 * FineStepCm);
				Sec.Normals[K] = FVector(-DzDx, -DzDy, 1.0).GetSafeNormal();
				Sec.UV0[K] = FVector2D(static_cast<double>(GX) / FineSide, static_cast<double>(GY) / FineSide);

				// Colour sources: the point (in cell units) bent by the noise, then the 3 x 3 nearest cell centres,
				// weighted by distance (Gaussian). Distance is round, so boundaries come out as smooth curves, not
				// the squares a row/column (bilinear) blend would keep; the noise makes those curves irregular.
				const double PX = static_cast<double>(GX) / PerCell, PY = static_cast<double>(GY) / PerCell;
				const double WX = PX + Jitter * Noise2(PX * 0.9, PY * 0.9, 11u) - 0.5;  // cell-centre coordinates
				const double WY = PY + Jitter * Noise2(PX * 0.9, PY * 0.9, 23u) - 0.5;
				const int32 CN = FMath::RoundToInt32(WX), RN = FMath::RoundToInt32(WY);
				float Sum = 0.f;
				for (int32 J = 0; J < kSources; ++J)
				{
					const int32 R = RN + J / 3 - 1, C = CN + J % 3 - 1;
					const double D2 = FMath::Square(WX - C) + FMath::Square(WY - R);
					const float W = FMath::Exp(-static_cast<float>(D2) * InvSoft2);
					Sec.SourceCell[K * kSources + J] = FMath::Clamp(R, 0, kN - 1) * kN + FMath::Clamp(C, 0, kN - 1);
					Sec.SourceWeight[K * kSources + J] = W;
					Sum += W;
				}
				for (int32 J = 0; J < kSources; ++J)
				{
					Sec.SourceWeight[K * kSources + J] /= Sum;
				}
				Sec.Detail[K] = 1.f + Look.DetailNoise * Noise2(PX * 3.0, PY * 3.0, 37u);
			}
		}
		// bSRGBConversion = false: the material reads vertex colours as linear values, so they are stored linearly
		// (with true, every colour is gamma-lifted towards white: burned black shows as mid-grey, D26).
		Mesh->CreateMeshSection_LinearColor(S, Sec.Vertices, Triangles, Sec.Normals, Sec.UV0, Sec.Colors, Sec.Tangents, false, false);
		Mesh->SetMaterial(S, Material);
	}
}

int32 FWildfireTerrain::UpdateColors(UProceduralMeshComponent* Mesh, TArrayView<const uint8> State, const FWildfireVisualCatalog& Catalog)
{
	if (!IsBuilt())
	{
		return 0;
	}
	// Which sections need new colours: those within DependRadius cells of a cell that changed state.
	for (int32 I = 0; I < kN * kN && I < State.Num(); ++I)
	{
		if (State[I] == ShownState[I])
		{
			continue;
		}
		ShownState[I] = State[I];
		const int32 Row = I / kN, Col = I % kN;
		const int32 S0R = FMath::Clamp(Row - DependRadius, 0, kN - 1) / wf::kSectorCells;
		const int32 S1R = FMath::Clamp(Row + DependRadius, 0, kN - 1) / wf::kSectorCells;
		const int32 S0C = FMath::Clamp(Col - DependRadius, 0, kN - 1) / wf::kSectorCells;
		const int32 S1C = FMath::Clamp(Col + DependRadius, 0, kN - 1) / wf::kSectorCells;
		for (int32 SR = S0R; SR <= S1R; ++SR)
		{
			for (int32 SC = S0C; SC <= S1C; ++SC)
			{
				Sections[SR * wf::kSectorsPerSide + SC].bDirty = true;
			}
		}
	}
	TArray<FLinearColor> Cell;
	int32 Updated = 0;
	for (int32 S = 0; S < Sections.Num(); ++S)
	{
		FSection& Sec = Sections[S];
		if (!Sec.bDirty)
		{
			continue;
		}
		if (Cell.Num() == 0)
		{
			Cell.SetNum(kN * kN);
			for (int32 I = 0; I < kN * kN; ++I)
			{
				Cell[I] = CellColor(I, I < State.Num() ? State[I] : wf::UNBURNED, Catalog);
			}
		}
		for (int32 K = 0; K < Sec.Colors.Num(); ++K)
		{
			FLinearColor C(0.f, 0.f, 0.f, 0.f);
			for (int32 J = 0; J < kSources; ++J)
			{
				C += Cell[Sec.SourceCell[K * kSources + J]] * Sec.SourceWeight[K * kSources + J];
			}
			C *= Sec.Detail[K];
			C.A = 1.f;
			Sec.Colors[K] = C;
		}
		Mesh->UpdateMeshSection_LinearColor(S, Sec.Vertices, Sec.Normals, Sec.UV0, Sec.Colors, Sec.Tangents, false);
		Sec.bDirty = false;
		++Updated;
	}
	return Updated;
}

float FWildfireTerrain::HeightCm(double XMeters, double YMeters) const
{
	if (!IsBuilt())
	{
		return 0.f;
	}
	// Bilinear between the 4 fine vertices around the point: the same surface the triangles draw.
	const double Step = wf::kCellSizeM / PerCell;
	const double FX = FMath::Clamp(XMeters / Step, 0.0, static_cast<double>(FineSide));
	const double FY = FMath::Clamp(YMeters / Step, 0.0, static_cast<double>(FineSide));
	const int32 X0 = FMath::Min(static_cast<int32>(FX), FineSide - 1);
	const int32 Y0 = FMath::Min(static_cast<int32>(FY), FineSide - 1);
	const float TX = static_cast<float>(FX - X0), TY = static_cast<float>(FY - Y0);
	const int32 Side = FineSide + 1;
	const float Top = FMath::Lerp(Heights[Y0 * Side + X0], Heights[Y0 * Side + X0 + 1], TX);
	const float Bottom = FMath::Lerp(Heights[(Y0 + 1) * Side + X0], Heights[(Y0 + 1) * Side + X0 + 1], TX);
	return FMath::Lerp(Top, Bottom, TY);
}
