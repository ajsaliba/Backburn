#include "WildfireTerrainComponent.h"

#include "Engine/Texture2D.h"
#include "Env/WildfireSimulation.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "WildfireViewFrame.h"
#include "WildfireVisualSettings.h"

namespace
{
	constexpr int32 QuadsPerSection = 64;

	/** Ground colour of an ESA WorldCover class in the Lebanese fire season (sRGB, dry October tones). */
	FColor LandCoverColor(int32 Code)
	{
		switch (Code)
		{
		case 10: return FColor::FromHex(TEXT("46552E")); // pine/oak forest floor under canopy
		case 20: return FColor::FromHex(TEXT("67703F")); // maquis
		case 30: return FColor::FromHex(TEXT("B09C62")); // dry grassland
		case 40: return FColor::FromHex(TEXT("9E875A")); // terraces, orchards, stubble
		case 50: return FColor::FromHex(TEXT("A39D90")); // village concrete and asphalt
		case 60: return FColor::FromHex(TEXT("BBB09B")); // limestone, bare ground
		case 70: return FColor::FromHex(TEXT("EEF0F2")); // snow
		case 80: return FColor::FromHex(TEXT("2C5266")); // water
		case 90: return FColor::FromHex(TEXT("566749")); // wetland
		default: return FColor::FromHex(TEXT("8A866A"));
		}
	}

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

	/**
	 * Land-cover colour at a point, blended from the 3 x 3 nearest cells with Gaussian weights around a
	 * noise-displaced sample point: 30 m cell borders become natural, wavy transitions instead of squares.
	 */
	FLinearColor SmoothCoverColor(const FWildfireViewFrame& Frame, const FWildfireTerrain& Tile, const FVector2D& P, float& OutWater)
	{
		const FVector2D Jitter(SmoothNoise(P.X / 90.f, P.Y / 90.f) - 0.5f, SmoothNoise(P.X / 90.f + 37.1f, P.Y / 90.f + 11.3f) - 0.5f);
		const FVector2D Q = (P + Jitter * (0.9f * Tile.CellM) - Frame.TileOriginM) / Tile.CellM; // continuous tile cell coords
		const int32 C0 = FMath::FloorToInt(Q.X);
		const int32 R0 = FMath::FloorToInt(Q.Y);
		FLinearColor Sum = FLinearColor::Black;
		float Weights = 0.f;
		OutWater = 0.f;
		for (int32 Dr = -1; Dr <= 1; ++Dr)
		{
			for (int32 Dc = -1; Dc <= 1; ++Dc)
			{
				const int32 R = FMath::Clamp(R0 + Dr, 0, Tile.Height - 1);
				const int32 C = FMath::Clamp(C0 + Dc, 0, Tile.Width - 1);
				// Squared distance (in cells) from the sample point to this cell's centre.
				const float D2 = FMath::Square(Q.X - (C0 + Dc + 0.5f)) + FMath::Square(Q.Y - (R0 + Dr + 0.5f));
				const float W = FMath::Exp(-D2 / (2.f * 0.35f * 0.35f));
				const int32 Code = Tile.LandCover[Tile.Index(R, C)];
				Sum += FLinearColor::FromSRGBColor(LandCoverColor(Code)) * W;
				OutWater += (Code == 80 ? 1.f : 0.f) * W;
				Weights += W;
			}
		}
		OutWater /= FMath::Max(Weights, 1e-6f);
		return Sum / FMath::Max(Weights, 1e-6f);
	}

	UTexture2D* MakeStateTexture(UObject* Outer, FName Name)
	{
		UTexture2D* T = UTexture2D::CreateTransient(Wildfire::MapCells, Wildfire::MapCells, PF_B8G8R8A8, Name);
		T->SRGB = true;
		T->Filter = TF_Bilinear;
		T->AddressX = TA_Clamp;
		T->AddressY = TA_Clamp;
		T->UpdateResource();
		return T;
	}
}

UWildfireTerrainComponent::UWildfireTerrainComponent(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	bUseAsyncCooking = true;
	SetCollisionProfileName(TEXT("BlockAll"));
	CastShadow = true;
}

void UWildfireTerrainComponent::BuildTerrain(const FWildfireViewFrame& Frame, const FWildfireSimulation& Sim, UMaterialInterface* BaseMaterial)
{
	ClearAllMeshSections();
	const UWildfireVisualSettings* Visuals = UWildfireVisualSettings::Get();
	const FWildfireTerrain& Tile = *Frame.Tile;
	const float Spacing = Visuals->TerrainVertexSpacingM;

	// Region drawn: the whole tile, or just the simulated window.
	FVector2D Min = Frame.TileOriginM;
	FVector2D Max = Frame.TileOriginM + FVector2D(Tile.SizeXM(), Tile.SizeYM());
	if (!Visuals->bDrawSurroundings)
	{
		Min = FVector2D::ZeroVector;
		Max = FVector2D(Wildfire::WindowSizeM, Wildfire::WindowSizeM);
	}
	const int32 QuadsX = FMath::Max(1, FMath::RoundToInt((Max.X - Min.X) / Spacing));
	const int32 QuadsY = FMath::Max(1, FMath::RoundToInt((Max.Y - Min.Y) / Spacing));

	int32 Section = 0;
	for (int32 Sy = 0; Sy < QuadsY; Sy += QuadsPerSection)
	{
		for (int32 Sx = 0; Sx < QuadsX; Sx += QuadsPerSection)
		{
			const int32 Nx = FMath::Min(QuadsPerSection, QuadsX - Sx);
			const int32 Ny = FMath::Min(QuadsPerSection, QuadsY - Sy);
			TArray<FVector> Vertices;
			TArray<FVector> Normals;
			TArray<FVector2D> Uvs;
			TArray<FColor> Colors;
			TArray<int32> Triangles;
			TArray<FProcMeshTangent> Tangents;
			Vertices.Reserve((Nx + 1) * (Ny + 1));
			for (int32 J = 0; J <= Ny; ++J)
			{
				for (int32 I = 0; I <= Nx; ++I)
				{
					const FVector2D P(Min.X + (Sx + I) * Spacing, Min.Y + (Sy + J) * Spacing);
					Vertices.Add(Frame.ToWorld(P));

					// Normal from the height field (world: X east, Y south).
					const float Dx = Frame.GroundZ(P + FVector2D(Spacing, 0)) - Frame.GroundZ(P - FVector2D(Spacing, 0));
					const float Dy = Frame.GroundZ(P + FVector2D(0, Spacing)) - Frame.GroundZ(P - FVector2D(0, Spacing));
					const FVector N = FVector(-Dx, -Dy, 2.f * Spacing * 100.f).GetSafeNormal();
					Normals.Add(N);
					Uvs.Add(FVector2D((P.X - Min.X) / (Max.X - Min.X), (P.Y - Min.Y) / (Max.Y - Min.Y)));

					// Colour: blended land cover + natural variation + bare rock on steep slopes.
					float Water = 0.f;
					FLinearColor C = SmoothCoverColor(Frame, Tile, P, Water);
					const float Large = SmoothNoise(P.X / 240.f, P.Y / 240.f);
					const float Fine = Hash01(FMath::FloorToInt(P.X / Spacing), FMath::FloorToInt(P.Y / Spacing));
					C = C * (0.84f + 0.24f * Large + 0.07f * (Fine - 0.5f));
					const float Steep = FMath::Clamp((1.f - N.Z - 0.18f) * 3.f, 0.f, 0.7f) * (1.f - Water);
					C = FMath::Lerp(C, FLinearColor::FromSRGBColor(FColor::FromHex(TEXT("8E8576"))), Steep);
					FColor Out = C.ToFColorSRGB();
					Out.A = Water > 0.5f ? 255 : 0; // alpha marks water (smooth, reflective)
					Colors.Add(Out);
				}
			}
			for (int32 J = 0; J < Ny; ++J)
			{
				for (int32 I = 0; I < Nx; ++I)
				{
					const int32 V00 = J * (Nx + 1) + I;
					const int32 V10 = V00 + 1;
					const int32 V01 = V00 + (Nx + 1);
					const int32 V11 = V01 + 1;
					// Unreal's front face is the side where cross(B - A, C - A) points AWAY from the viewer
					// (left-handed engine; same order as UKismetProceduralMeshLibrary::CreateGridMeshWelded).
					Triangles.Append({V00, V01, V10, V10, V01, V11});
				}
			}
			CreateMeshSection(Section++, Vertices, Triangles, Normals, Uvs, Colors, Tangents, true);
		}
	}
	if (Visuals->bDrawSurroundings)
	{
		Section = BuildSkirt(Frame, Min, Max, Section);
	}

	if (!StateTexture)
	{
		StateTexture = MakeStateTexture(this, TEXT("WildfireStateTex"));
		OverlayTexture = MakeStateTexture(this, TEXT("WildfireOverlayTex"));
	}
	Material = UMaterialInstanceDynamic::Create(BaseMaterial, this);
	Material->SetTextureParameterValue(TEXT("StateTex"), StateTexture);
	Material->SetTextureParameterValue(TEXT("OverlayTex"), OverlayTexture);
	Material->SetScalarParameterValue(TEXT("OriginX"), 0.f);
	Material->SetScalarParameterValue(TEXT("OriginY"), 0.f);
	Material->SetScalarParameterValue(TEXT("SizeCm"), Wildfire::WindowSizeM * 100.f);
	Material->SetScalarParameterValue(TEXT("EmissiveScale"), Visuals->FireEmissiveScale);
	Material->SetScalarParameterValue(TEXT("ShowThreat"), bShowThreat ? 1.f : 0.f);
	Material->SetScalarParameterValue(TEXT("ShowSectors"), bShowSectors ? 1.f : 0.f);
	for (int32 S = 0; S < GetNumSections(); ++S)
	{
		SetMaterial(S, Material);
	}
	UpdateStates(Sim);
	UpdateOverlay(Sim);
}

int32 UWildfireTerrainComponent::BuildSkirt(const FWildfireViewFrame& Frame, const FVector2D& Min, const FVector2D& Max, int32 Section)
{
	constexpr float SkirtM = FWildfireViewFrame::SkirtM;
	constexpr float GridM = 125.f; // fine enough for patchy colour under a helicopter at the dip site (~100k triangles)
	const FWildfireTerrain& Tile = *Frame.Tile;
	const FVector2D SMin = Min - FVector2D(SkirtM, SkirtM);
	const FVector2D SMax = Max + FVector2D(SkirtM, SkirtM);
	const int32 QuadsX = FMath::CeilToInt((SMax.X - SMin.X) / GridM);
	const int32 QuadsY = FMath::CeilToInt((SMax.Y - SMin.Y) / GridM);
	// Generic Lebanese mountainside beyond the tile: maquis, garrigue and bare limestone in large patches.
	const FLinearColor Maquis = FLinearColor::FromSRGBColor(FColor::FromHex(TEXT("4F5A33")));
	const FLinearColor Garrigue = FLinearColor::FromSRGBColor(FColor::FromHex(TEXT("7A7650")));
	const FLinearColor Limestone = FLinearColor::FromSRGBColor(FColor::FromHex(TEXT("A39C84")));
	auto HillColor = [&](const FVector2D& P)
	{
		const float Patch = SmoothNoise(P.X / 1800.f + 5.3f, P.Y / 1800.f + 9.1f) * 0.7f + SmoothNoise(P.X / 500.f, P.Y / 500.f) * 0.3f;
		return Patch < 0.5f ? FMath::Lerp(Maquis, Garrigue, FMath::SmoothStep(0.25f, 0.5f, Patch))
							: FMath::Lerp(Garrigue, Limestone, FMath::SmoothStep(0.55f, 0.8f, Patch));
	};

	auto Inside = [&](const FVector2D& P) { return P.X >= Min.X && P.Y >= Min.Y && P.X <= Max.X && P.Y <= Max.Y; };
	auto EdgeOf = [&](const FVector2D& P) { return FVector2D(FMath::Clamp(P.X, Min.X, Max.X), FMath::Clamp(P.Y, Min.Y, Max.Y)); };
	// Height: the same surface units and markers stand on (FWildfireViewFrame::SurfaceZ);
	// tucked 5 m under the real terrain where the coarse ring overlaps the tile.
	auto Height = [&](const FVector2D& P)
	{
		return Inside(P) ? Frame.GroundZ(P) - 500.f : Frame.SurfaceZ(P);
	};

	for (int32 Sy = 0; Sy < QuadsY; Sy += QuadsPerSection)
	{
		for (int32 Sx = 0; Sx < QuadsX; Sx += QuadsPerSection)
		{
			const int32 Nx = FMath::Min(QuadsPerSection, QuadsX - Sx);
			const int32 Ny = FMath::Min(QuadsPerSection, QuadsY - Sy);
			TArray<FVector> Vertices;
			TArray<FVector> Normals;
			TArray<FColor> Colors;
			TArray<int32> Triangles;
			TArray<bool> In;
			for (int32 J = 0; J <= Ny; ++J)
			{
				for (int32 I = 0; I <= Nx; ++I)
				{
					const FVector2D P(SMin.X + (Sx + I) * GridM, SMin.Y + (Sy + J) * GridM);
					In.Add(Inside(P));
					Vertices.Add(FVector(P.X * 100.0, P.Y * 100.0, Height(P)));
					const float Dx = Height(P + FVector2D(GridM, 0)) - Height(P - FVector2D(GridM, 0));
					const float Dy = Height(P + FVector2D(0, GridM)) - Height(P - FVector2D(0, GridM));
					Normals.Add(FVector(-Dx, -Dy, 2.f * GridM * 100.f).GetSafeNormal());
					const FVector2D Edge = EdgeOf(P);
					// The tile's colours continue for ~2 km, then give way to the generic mosaic.
					const float F = FMath::SmoothStep(0.f, 2000.f, float((P - Edge).Size()));
					float Water = 0.f;
					const FLinearColor EdgeColor = SmoothCoverColor(Frame, Tile, Edge, Water);
					FLinearColor C = FMath::Lerp(EdgeColor, HillColor(P), F)
						* (0.8f + 0.15f * SmoothNoise(P.X / 300.f, P.Y / 300.f) + 0.15f * SmoothNoise(P.X / 120.f + 3.7f, P.Y / 120.f + 1.9f));
					FColor Out = C.ToFColorSRGB();
					Out.A = 0;
					Colors.Add(Out);
				}
			}
			for (int32 J = 0; J < Ny; ++J)
			{
				for (int32 I = 0; I < Nx; ++I)
				{
					const int32 V00 = J * (Nx + 1) + I;
					const int32 V10 = V00 + 1;
					const int32 V01 = V00 + (Nx + 1);
					const int32 V11 = V01 + 1;
					if (In[V00] && In[V10] && In[V01] && In[V11])
					{
						continue; // the real terrain is here
					}
					Triangles.Append({V00, V01, V10, V10, V01, V11});
				}
			}
			if (Triangles.Num() > 0)
			{
				CreateMeshSection(Section++, Vertices, Triangles, Normals, TArray<FVector2D>(), Colors, TArray<FProcMeshTangent>(), false);
			}
		}
	}
	return Section;
}

void UWildfireTerrainComponent::UpdateStates(const FWildfireSimulation& Sim)
{
	const FFireGrid& Fire = Sim.GetFire();
	const int32 N = Fire.Num();
	StatePixels.SetNumUninitialized(N);
	for (int32 I = 0; I < N; ++I)
	{
		FColor P(0, 0, 0, 0);
		switch (Fire.GetState(I))
		{
		case ECellState::Burning:
			P.R = Fire.IsFlaming(I, Sim.GetNow()) ? 255 : 170; // flames, then glowing embers
			P.G = 90;                                           // already blackening underneath
			break;
		case ECellState::Burned:
			P.G = 255;
			break;
		case ECellState::Wet:
			P.B = (uint8)FMath::RoundToInt(255.f * FMath::Sqrt(Fire.WetFraction(I, Sim.GetNow())));
			break;
		case ECellState::Firebreak:
			P.A = 255;
			break;
		default:
			break;
		}
		StatePixels[I] = P;
	}
	Upload(StateTexture, StatePixels);
}

void UWildfireTerrainComponent::UpdateOverlay(const FWildfireSimulation& Sim)
{
	const TArray<float>& Threat = Sim.GetThreat();
	const int32 N = Wildfire::NumCells;
	OverlayPixels.SetNumUninitialized(N);
	TSet<int32> Working;
	for (const TUniquePtr<FWildfireUnit>& U : Sim.GetUnits())
	{
		if (U->bAvailable && U->WorkSector != INDEX_NONE)
		{
			Working.Add(U->WorkSector);
		}
	}
	for (int32 I = 0; I < N; ++I)
	{
		const float T = Threat.IsValidIndex(I) ? Threat[I] : 0.f;
		const int32 Sector = Wildfire::SectorOfCell(I / Wildfire::MapCells, I % Wildfire::MapCells);
		OverlayPixels[I] = FColor((uint8)FMath::RoundToInt(255.f * T), Working.Contains(Sector) ? 255 : 0, 0, 0);
	}
	Upload(OverlayTexture, OverlayPixels);
}

void UWildfireTerrainComponent::SetShowThreat(bool bShow)
{
	bShowThreat = bShow;
	if (Material)
	{
		Material->SetScalarParameterValue(TEXT("ShowThreat"), bShow ? 1.f : 0.f);
	}
}

void UWildfireTerrainComponent::SetShowSectors(bool bShow)
{
	bShowSectors = bShow;
	if (Material)
	{
		Material->SetScalarParameterValue(TEXT("ShowSectors"), bShow ? 1.f : 0.f);
	}
}

void UWildfireTerrainComponent::Upload(UTexture2D* Texture, const TArray<FColor>& Pixels)
{
	if (!Texture || Pixels.Num() != Wildfire::NumCells)
	{
		return;
	}
	// The render thread copies the data later: hand it a private copy and free it in the callback.
	const int32 Bytes = Pixels.Num() * sizeof(FColor);
	uint8* Data = new uint8[Bytes];
	FMemory::Memcpy(Data, Pixels.GetData(), Bytes);
	FUpdateTextureRegion2D* Region = new FUpdateTextureRegion2D(0, 0, 0, 0, Wildfire::MapCells, Wildfire::MapCells);
	Texture->UpdateTextureRegions(0, 1, Region, Wildfire::MapCells * sizeof(FColor), sizeof(FColor), Data,
		[](uint8* SrcData, const FUpdateTextureRegion2D* Regions)
		{
			delete[] SrcData;
			delete Regions;
		});
}
