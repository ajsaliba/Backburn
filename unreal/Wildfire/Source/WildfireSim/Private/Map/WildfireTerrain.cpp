#include "Map/WildfireTerrain.h"

#include "Dom/JsonObject.h"
#include "HAL/FileManager.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "WildfireLog.h"

namespace
{
	constexpr int32 CoverTree = 10;
	constexpr int32 CoverShrub = 20;
	constexpr int32 CoverGrass = 30;
	constexpr int32 CoverCrop = 40;
	constexpr int32 CoverBuilt = 50;
	constexpr int32 CoverBare = 60;
	constexpr int32 CoverWater = 80;

	/** Apply the same cell remapping to every per-cell layer. NewIndexOfOld(r, c) gives the target index. */
	template <typename T, typename FMap>
	void Remap(TArray<T>& Layer, int32 Width, int32 Height, FMap NewIndexOfOld)
	{
		if (Layer.Num() != Width * Height)
		{
			return;
		}
		TArray<T> Out;
		Out.SetNumUninitialized(Layer.Num());
		for (int32 R = 0; R < Height; ++R)
		{
			for (int32 C = 0; C < Width; ++C)
			{
				Out[NewIndexOfOld(R, C)] = Layer[R * Width + C];
			}
		}
		Layer = MoveTemp(Out);
	}

	template <typename T>
	void CropLayer(const TArray<T>& In, TArray<T>& Out, int32 InWidth, int32 Row0, int32 Col0, int32 Size)
	{
		if (In.Num() == 0)
		{
			return;
		}
		Out.SetNumUninitialized(Size * Size);
		for (int32 R = 0; R < Size; ++R)
		{
			FMemory::Memcpy(&Out[R * Size], &In[(Row0 + R) * InWidth + Col0], Size * sizeof(T));
		}
	}

	template <typename T>
	bool ReadRaw(const FString& Path, int32 Count, TArray<T>& Out, FString& OutError)
	{
		TArray<uint8> Bytes;
		if (!FFileHelper::LoadFileToArray(Bytes, *Path))
		{
			OutError = FString::Printf(TEXT("cannot read %s"), *Path);
			return false;
		}
		if (Bytes.Num() != Count * (int32)sizeof(T))
		{
			OutError = FString::Printf(TEXT("%s has %d bytes, expected %d"), *Path, Bytes.Num(), Count * (int32)sizeof(T));
			return false;
		}
		Out.SetNumUninitialized(Count);
		FMemory::Memcpy(Out.GetData(), Bytes.GetData(), Bytes.Num());
		return true;
	}

	// ---- small seeded value noise for the synthetic map
	float Hash01(int32 X, int32 Y, int32 Seed)
	{
		uint32 H = (uint32)X * 374761393u + (uint32)Y * 668265263u + (uint32)Seed * 2246822519u;
		H = (H ^ (H >> 13)) * 1274126177u;
		H ^= H >> 16;
		return (H & 0xFFFFFF) / float(0x1000000);
	}

	float ValueNoise(float X, float Y, int32 Seed)
	{
		const int32 X0 = FMath::FloorToInt(X);
		const int32 Y0 = FMath::FloorToInt(Y);
		const float Fx = X - X0;
		const float Fy = Y - Y0;
		const float Sx = Fx * Fx * (3.f - 2.f * Fx);
		const float Sy = Fy * Fy * (3.f - 2.f * Fy);
		const float A = FMath::Lerp(Hash01(X0, Y0, Seed), Hash01(X0 + 1, Y0, Seed), Sx);
		const float B = FMath::Lerp(Hash01(X0, Y0 + 1, Seed), Hash01(X0 + 1, Y0 + 1, Seed), Sx);
		return FMath::Lerp(A, B, Sy);
	}

	/** Fractal noise in [0, 1). */
	float Fbm(float X, float Y, int32 Seed, int32 Octaves)
	{
		float Sum = 0.f;
		float Amp = 0.5f;
		float Norm = 0.f;
		for (int32 O = 0; O < Octaves; ++O)
		{
			Sum += Amp * ValueNoise(X, Y, Seed + O * 101);
			Norm += Amp;
			X *= 2.03f;
			Y *= 2.03f;
			Amp *= 0.5f;
		}
		return Sum / Norm;
	}
}

bool FWildfireTerrain::CellAt(const FVector2D& PosM, int32& OutRow, int32& OutCol) const
{
	OutCol = FMath::FloorToInt(PosM.X / CellM);
	OutRow = FMath::FloorToInt(PosM.Y / CellM);
	return InBounds(OutRow, OutCol);
}

void FWildfireTerrain::Derive(const FFireConfig& Config, int32 VillageCoreNeighbours)
{
	const int32 N = Num();
	if (LoadMult.Num() != N)
	{
		LoadMult.Init(1.f, N);
	}
	if (Canopy.Num() != N)
	{
		Canopy.Init(0.f, N);
	}
	if (WaterPoint.Num() != N)
	{
		WaterPoint.Init(0, N);
	}
	if (DipSite.Num() != N)
	{
		DipSite.Init(0, N);
	}
	const bool bFillValue = Value.Num() != N;
	if (bFillValue)
	{
		Value.Init(0.f, N);
	}

	Fuel.Init(-1, N);
	LoadIndex.Init(0, N);
	Category.Init(EFuelCategory::NonFuel, N);
	RoutingFactor.Init(0.f, N);

	for (int32 I = 0; I < N; ++I)
	{
		const FLandCoverRule* Rule = Config.FindLandCover(LandCover[I]);
		if (!Rule)
		{
			continue;
		}
		RoutingFactor[I] = Rule->RoutingSpeedFactor;
		if (bFillValue)
		{
			Value[I] = Rule->Value;
		}
		FName Key = Rule->FuelModel;
		if (!Rule->SparseFuelModel.IsNone() && Canopy[I] < Rule->SparseCanopyBelow)
		{
			Key = Rule->SparseFuelModel;
		}
		const int32 FuelIndex = Key.IsNone() ? INDEX_NONE : Config.FindFuelModel(Key);
		if (FuelIndex == INDEX_NONE)
		{
			continue;
		}
		Fuel[I] = (int8)FuelIndex;
		Category[I] = Config.FuelModels[FuelIndex].Category;

		// Nearest precomputed fuel-load multiplier.
		const float Wanted = Rule->LoadMultiplier * LoadMult[I];
		float Best = TNumericLimits<float>::Max();
		for (int32 L = 0; L < Config.LoadMultipliers.Num(); ++L)
		{
			const float D = FMath::Abs(Config.LoadMultipliers[L] - Wanted);
			if (D < Best)
			{
				Best = D;
				LoadIndex[I] = (uint8)L;
			}
		}
	}

	// Village cores: lanes too narrow for an engine.
	for (int32 R = 0; R < Height; ++R)
	{
		for (int32 C = 0; C < Width; ++C)
		{
			const int32 I = Index(R, C);
			if (LandCover[I] != CoverBuilt)
			{
				continue;
			}
			int32 BuiltNeighbours = 0;
			for (int32 Dr = -1; Dr <= 1; ++Dr)
			{
				for (int32 Dc = -1; Dc <= 1; ++Dc)
				{
					if ((Dr || Dc) && InBounds(R + Dr, C + Dc) && LandCover[Index(R + Dr, C + Dc)] == CoverBuilt)
					{
						++BuiltNeighbours;
					}
				}
			}
			if (BuiltNeighbours >= VillageCoreNeighbours)
			{
				RoutingFactor[I] = 0.f;
			}
		}
	}

	// Slope and aspect by central differences (one-sided at the edges).
	TanSlope.Init(0.f, N);
	UpslopeBearingDeg.Init(0.f, N);
	for (int32 R = 0; R < Height; ++R)
	{
		for (int32 C = 0; C < Width; ++C)
		{
			const int32 Cw = FMath::Max(C - 1, 0);
			const int32 Ce = FMath::Min(C + 1, Width - 1);
			const int32 Rn = FMath::Max(R - 1, 0);
			const int32 Rs = FMath::Min(R + 1, Height - 1);
			const float DzEast = (Elevation[Index(R, Ce)] - Elevation[Index(R, Cw)]) / (FMath::Max(1, Ce - Cw) * CellM);
			// Rows grow southward, so the northward gradient is minus the row gradient.
			const float DzNorth = (Elevation[Index(Rn, C)] - Elevation[Index(Rs, C)]) / (FMath::Max(1, Rs - Rn) * CellM);
			const int32 I = Index(R, C);
			TanSlope[I] = FMath::Sqrt(DzEast * DzEast + DzNorth * DzNorth);
			float Bearing = FMath::RadiansToDegrees(FMath::Atan2(DzEast, DzNorth));
			UpslopeBearingDeg[I] = Bearing < 0.f ? Bearing + 360.f : Bearing;
		}
	}
}

FWildfireTerrain FWildfireTerrain::Crop(int32 Row0, int32 Col0, int32 Size) const
{
	check(Row0 >= 0 && Col0 >= 0 && Row0 + Size <= Height && Col0 + Size <= Width);
	FWildfireTerrain Out;
	Out.TileId = TileId;
	Out.Name = Name;
	Out.Split = Split;
	Out.CenterLat = CenterLat;
	Out.CenterLon = CenterLon;
	Out.CellM = CellM;
	Out.Width = Size;
	Out.Height = Size;
	Out.Crs = Crs;
	Out.OriginEasting = OriginEasting + Col0 * CellM;
	Out.OriginNorthing = OriginNorthing - Row0 * CellM;
	Out.SourceRow0 = SourceRow0 + Row0;
	Out.SourceCol0 = SourceCol0 + Col0;
	CropLayer(Elevation, Out.Elevation, Width, Row0, Col0, Size);
	CropLayer(LandCover, Out.LandCover, Width, Row0, Col0, Size);
	CropLayer(Canopy, Out.Canopy, Width, Row0, Col0, Size);
	CropLayer(Value, Out.Value, Width, Row0, Col0, Size);
	CropLayer(WaterPoint, Out.WaterPoint, Width, Row0, Col0, Size);
	CropLayer(DipSite, Out.DipSite, Width, Row0, Col0, Size);
	CropLayer(LoadMult, Out.LoadMult, Width, Row0, Col0, Size);
	return Out;
}

void FWildfireTerrain::Rotate90(int32 Times)
{
	Times = ((Times % 4) + 4) % 4;
	if (Times > 0)
	{
		Crs.Reset(); // a rotated map is no longer georeferenced
	}
	for (int32 T = 0; T < Times; ++T)
	{
		// Clockwise: old (r, c) -> new (c, H-1-r); the new map is H wide and W tall.
		const int32 W = Width;
		const int32 H = Height;
		auto Map = [W, H](int32 R, int32 C) { return C * H + (H - 1 - R); };
		Remap(Elevation, W, H, Map);
		Remap(LandCover, W, H, Map);
		Remap(Canopy, W, H, Map);
		Remap(Value, W, H, Map);
		Remap(WaterPoint, W, H, Map);
		Remap(DipSite, W, H, Map);
		Remap(LoadMult, W, H, Map);
		Width = H;
		Height = W;
	}
}

void FWildfireTerrain::FlipEastWest()
{
	Crs.Reset(); // a mirrored map is no longer georeferenced
	const int32 W = Width;
	auto Map = [W](int32 R, int32 C) { return R * W + (W - 1 - C); };
	Remap(Elevation, Width, Height, Map);
	Remap(LandCover, Width, Height, Map);
	Remap(Canopy, Width, Height, Map);
	Remap(Value, Width, Height, Map);
	Remap(WaterPoint, Width, Height, Map);
	Remap(DipSite, Width, Height, Map);
	Remap(LoadMult, Width, Height, Map);
}

void FWildfireTerrain::ExaggerateTerrain(float Factor)
{
	if (Elevation.Num() == 0)
	{
		return;
	}
	double Mean = 0.0;
	for (float E : Elevation)
	{
		Mean += E;
	}
	Mean /= Elevation.Num();
	for (float& E : Elevation)
	{
		E = (float)(Mean + (E - Mean) * Factor);
	}
}

bool FWildfireTerrain::LoadTile(const FString& Directory, FWildfireTerrain& Out, FString& OutError)
{
	FString JsonText;
	const FString MetaPath = FPaths::Combine(Directory, TEXT("tile.json"));
	if (!FFileHelper::LoadFileToString(JsonText, *MetaPath))
	{
		OutError = FString::Printf(TEXT("cannot read %s"), *MetaPath);
		return false;
	}
	TSharedPtr<FJsonObject> Meta;
	if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(JsonText), Meta) || !Meta.IsValid())
	{
		OutError = FString::Printf(TEXT("%s is not valid JSON"), *MetaPath);
		return false;
	}

	Out = FWildfireTerrain();
	Out.TileId = Meta->GetStringField(TEXT("tile_id"));
	Meta->TryGetStringField(TEXT("name"), Out.Name);
	Meta->TryGetStringField(TEXT("split"), Out.Split);
	double CellM = 30.0;
	Meta->TryGetNumberField(TEXT("cell_m"), CellM);
	Out.CellM = (float)CellM;
	const TArray<TSharedPtr<FJsonValue>>* LatLon = nullptr;
	if (Meta->TryGetArrayField(TEXT("center_latlon"), LatLon) && LatLon->Num() == 2)
	{
		Out.CenterLat = (*LatLon)[0]->AsNumber();
		Out.CenterLon = (*LatLon)[1]->AsNumber();
	}
	// GDAL affine transform [cell_w, 0, easting0, 0, -cell_h, northing0] of the source rasters.
	const TArray<TSharedPtr<FJsonValue>>* Transform = nullptr;
	if (Meta->TryGetStringField(TEXT("crs"), Out.Crs) && Meta->TryGetArrayField(TEXT("transform"), Transform) && Transform->Num() == 6)
	{
		Out.OriginEasting = (*Transform)[2]->AsNumber();
		Out.OriginNorthing = (*Transform)[5]->AsNumber();
	}
	else
	{
		Out.Crs.Reset();
	}
	const TArray<TSharedPtr<FJsonValue>>& Shape = Meta->GetArrayField(TEXT("shape"));
	if (Shape.Num() != 2)
	{
		OutError = TEXT("tile.json: shape must be [rows, cols]");
		return false;
	}
	Out.Height = (int32)Shape[0]->AsNumber();
	Out.Width = (int32)Shape[1]->AsNumber();
	const int32 N = Out.Num();

	auto Path = [&Directory](const TCHAR* File) { return FPaths::Combine(Directory, File); };
	if (!ReadRaw(Path(TEXT("elevation.f32.bin")), N, Out.Elevation, OutError)
		|| !ReadRaw(Path(TEXT("landcover.u8.bin")), N, Out.LandCover, OutError))
	{
		return false;
	}
	// Optional layers.
	FString Ignored;
	ReadRaw(Path(TEXT("canopy.f32.bin")), N, Out.Canopy, Ignored);
	ReadRaw(Path(TEXT("value.f32.bin")), N, Out.Value, Ignored);
	ReadRaw(Path(TEXT("water_point.u8.bin")), N, Out.WaterPoint, Ignored);
	ReadRaw(Path(TEXT("dip_site.u8.bin")), N, Out.DipSite, Ignored);
	return true;
}

FWildfireTerrain FWildfireTerrain::MakeSynthetic(int32 Size, int32 Seed)
{
	FWildfireTerrain T;
	T.TileId = FString::Printf(TEXT("synthetic_%d"), Seed);
	T.Name = TEXT("Synthetic Mount-Lebanon-like slope");
	T.Split = TEXT("synthetic");
	T.Width = Size;
	T.Height = Size;
	const int32 N = Size * Size;
	T.Elevation.SetNum(N);
	T.LandCover.SetNum(N);
	T.Canopy.Init(0.f, N);
	T.WaterPoint.Init(0, N);
	T.DipSite.Init(0, N);

	// Terrain: a slope rising eastward from the coast (like Mount Lebanon), with ridges and valleys.
	for (int32 R = 0; R < Size; ++R)
	{
		for (int32 C = 0; C < Size; ++C)
		{
			const float U = C / float(Size);
			const float Base = 350.f + 900.f * U;
			const float Hills = 500.f * (Fbm(C / 38.f, R / 38.f, Seed, 5) - 0.5f);
			const float Ridge = 180.f * FMath::Abs(FMath::Sin((R + 40.f * Fbm(C / 60.f, R / 60.f, Seed + 7, 3)) / 22.f));
			T.Elevation[T.Index(R, C)] = Base + Hills + Ridge;
		}
	}

	// A reservoir in a low spot of the western third (dip site for helicopters, water point for crews).
	const int32 LakeR = FMath::Clamp(int32(Size * (0.25f + 0.5f * Hash01(1, 2, Seed))), 10, Size - 11);
	const int32 LakeC = FMath::Clamp(int32(Size * 0.15f), 8, Size - 9);
	const float LakeRadius = FMath::Max(4.f, Size / 28.f);

	// Village centres.
	TArray<FIntPoint> Villages;
	for (int32 V = 0; V < FMath::Max(3, Size / 40); ++V)
	{
		Villages.Add(FIntPoint(int32(Size * (0.1f + 0.8f * Hash01(V, 11, Seed))), int32(Size * (0.1f + 0.8f * Hash01(V, 13, Seed)))));
	}

	for (int32 R = 0; R < Size; ++R)
	{
		for (int32 C = 0; C < Size; ++C)
		{
			const int32 I = T.Index(R, C);
			const float Elev = T.Elevation[I];
			const float Veg = Fbm(C / 18.f, R / 18.f, Seed + 31, 4);
			int32 Cover = CoverGrass;
			if (FVector2D::Distance(FVector2D(C, R), FVector2D(LakeC, LakeR)) < LakeRadius)
			{
				Cover = CoverWater;
				T.Elevation[I] = 300.f;
			}
			else if (Veg > 0.56f && Elev > 500.f)
			{
				Cover = CoverTree;
			}
			else if (Veg > 0.44f)
			{
				Cover = CoverShrub;
			}
			else if (Elev < 700.f && Veg < 0.32f)
			{
				Cover = CoverCrop;
			}
			else if (Veg < 0.22f && Elev > 1100.f)
			{
				Cover = CoverBare;
			}
			for (const FIntPoint& V : Villages)
			{
				const float Radius = 3.f + 2.f * Hash01(V.X, V.Y, Seed);
				if (Cover != CoverWater && FVector2D::Distance(FVector2D(C, R), FVector2D(V.Y, V.X)) < Radius)
				{
					Cover = CoverBuilt;
				}
			}
			T.LandCover[I] = (uint8)Cover;
			T.Canopy[I] = Cover == CoverTree ? 0.35f + 0.3f * Veg : (Cover == CoverShrub ? 0.4f : 0.f);
		}
	}

	// Water points: the reservoir shore and every village centre (hydrant); dip sites: the reservoir.
	for (int32 R = 1; R < Size - 1; ++R)
	{
		for (int32 C = 1; C < Size - 1; ++C)
		{
			const int32 I = T.Index(R, C);
			if (T.LandCover[I] == CoverWater)
			{
				T.DipSite[I] = 1;
				for (int32 D = 0; D < 4; ++D)
				{
					const int32 Nr = R + (D == 0 ? -1 : D == 1 ? 1 : 0);
					const int32 Nc = C + (D == 2 ? -1 : D == 3 ? 1 : 0);
					if (T.LandCover[T.Index(Nr, Nc)] != CoverWater)
					{
						T.WaterPoint[T.Index(Nr, Nc)] = 1;
					}
				}
			}
		}
	}
	for (const FIntPoint& V : Villages)
	{
		if (T.InBounds(V.X, V.Y))
		{
			T.WaterPoint[T.Index(V.X, V.Y)] = 1;
		}
	}
	return T;
}

FWildfireTerrain FWildfireTerrain::MakeUniform(int32 Width, int32 Height, int32 LandCoverCode, float TanSlopeNorth)
{
	FWildfireTerrain T;
	T.TileId = TEXT("uniform");
	T.Name = TEXT("Uniform test plane");
	T.Split = TEXT("synthetic");
	T.Width = Width;
	T.Height = Height;
	const int32 N = Width * Height;
	T.Elevation.SetNum(N);
	for (int32 R = 0; R < Height; ++R)
	{
		for (int32 C = 0; C < Width; ++C)
		{
			// Rows grow southward, so the ground rises toward row 0.
			T.Elevation[T.Index(R, C)] = 500.f + (Height - 1 - R) * T.CellM * TanSlopeNorth;
		}
	}
	T.LandCover.Init((uint8)LandCoverCode, N);
	T.Canopy.Init(LandCoverCode == CoverTree ? 0.6f : 0.f, N);
	return T;
}

namespace Wildfire
{
	FString DefaultTilesDirectory()
	{
		return FPaths::Combine(FPaths::ProjectDir(), TEXT("Data"), TEXT("Tiles"));
	}

	TArray<FWildfireTileInfo> ListTiles(const FString& TilesDirectory)
	{
		TArray<FWildfireTileInfo> Tiles;
		TArray<FString> Folders;
		IFileManager::Get().FindFiles(Folders, *FPaths::Combine(TilesDirectory, TEXT("*")), false, true);
		Folders.Sort();
		for (const FString& Folder : Folders)
		{
			const FString Directory = FPaths::Combine(TilesDirectory, Folder);
			FString JsonText;
			if (!FFileHelper::LoadFileToString(JsonText, *FPaths::Combine(Directory, TEXT("tile.json"))))
			{
				continue;
			}
			TSharedPtr<FJsonObject> Meta;
			if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(JsonText), Meta) || !Meta.IsValid())
			{
				UE_LOG(LogWildfireSim, Warning, TEXT("Skipping %s: tile.json is not valid JSON"), *Directory);
				continue;
			}
			FWildfireTileInfo Info;
			Info.TileId = Meta->GetStringField(TEXT("tile_id"));
			Meta->TryGetStringField(TEXT("name"), Info.Name);
			Meta->TryGetStringField(TEXT("split"), Info.Split);
			Info.Directory = Directory;
			Tiles.Add(Info);
		}
		return Tiles;
	}
}
