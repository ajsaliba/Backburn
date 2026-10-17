// FWildfireVisualCatalog — what every real-world object looks like, read from Content/Visuals/objects.json.
//
// VIEW ONLY: the physics never reads it. The design follows VisibleSim's split between a simulated block
// (BuildingBlock) and its look (GlBlock + one shared .obj mesh per robot type): our simulated things live in
// Private/Core, and this catalog says how to draw each kind of them. Every object (a pine, a village house, the
// AB 212 helicopter, the 4x4 engine, the quadcopter) is an assembly of shapes at true size in metres, so adding or
// changing an object is a data edit, not a code change. tests/test_ue_visuals.py checks the file.
#pragma once

#include "CoreMinimal.h"

// One shape of an object. Size is in the shape's own axes before Rotation (a cylinder's length is its z).
struct FWildfirePartSpec
{
	FString Shape;  // key of the catalog's "shapes" table, or a full asset path (/Game/...) of a real mesh
	bool bHasColor = false;  // false: keep the mesh's own materials (for imported assets)
	FLinearColor Color = FLinearColor::White;
	FVector CenterM = FVector::ZeroVector;  // x forward, y right, z up, from the object's ground point
	FVector SizeM = FVector::OneVector;
	FRotator Rotation = FRotator::ZeroRotator;
	FName Group;  // optional: moving sub-assembly (rotor, bucket); CenterM is then relative to the group pivot
};

// A sub-assembly of a unit that moves on its own (a rotor spins about SpinAxis).
struct FWildfireGroupSpec
{
	FName Name;
	FVector PivotM = FVector::ZeroVector;
	EAxis::Type SpinAxis = EAxis::None;
	float SpinRpm = 0.f;
};

struct FWildfireObjectSpec
{
	FName Name;
	FName Burned;  // object that replaces it when its cell burns (None: it disappears)
	TArray<FWildfirePartSpec> Parts;
	TArray<FWildfireGroupSpec> Groups;
};

// How a unit type (heli / crew / drone) is drawn.
struct FWildfireUnitSpec
{
	FName Object;
	float LengthM = 1.f;  // true length of the model
	float DisplayLengthM = 1.f;  // drawn length (enlarged so a 17 m helicopter shows on a 3.84 km map)
	float HeightAboveGroundM = 0.f;
	float CruisePitchDeg = 0.f;  // nose attitude while moving
};

struct FWildfirePopulationEntry
{
	FName Object;
	float Weight = 1.f;
	float MinScale = 1.f;
	float MaxScale = 1.f;
};

// One ESA WorldCover class: ground colour, flame height and the objects standing on each cell.
struct FWildfireLandCoverSpec
{
	FString Name;
	FLinearColor GroundColor = FLinearColor::Gray;
	float FlameHeightM = 5.f;
	int32 ObjectsPerCell = 0;
	TArray<FWildfirePopulationEntry> Objects;
	float TotalWeight = 0.f;
};

struct FWildfireTerrainSpec
{
	int32 VerticesPerCell = 4;  // fine squares per 30 m cell side (4 -> 7.5 m)
	float EdgeJitterCells = 0.5f;  // how far colour boundaries are bent by noise (in cells)
	float EdgeSoftnessCells = 0.3f;  // width of the colour fade at a boundary (Gaussian radius, in cells)
	float DetailNoise = 0.07f;  // fine brightness mottle (±)
	float ColorVariation = 0.15f;
	FLinearColor Burning, Burned, Wet, Firebreak;
	float WetBlend = 0.6f;
};

struct FWildfireFireSpec
{
	int32 TonguesPerCell = 3;
	FLinearColor OuterColor, CoreColor, SmokeColor, LightColor;
	float LeanPerMps = 1.f / 3.f;
	float MinLean = 0.3f, MaxLean = 2.5f;
	int32 SmokeColumns = 16;
	int32 PuffsPerColumn = 8;
	float SmokeTopM = 650.f;
	int32 LightCount = 6;
	float LightHeightM = 250.f;
	float LightCandela = 6.0e5f;
	float LightRadiusM = 3000.f;
};

struct FWildfireVisualCatalog
{
	TMap<FString, FString> Shapes;  // shape name -> engine mesh path
	TMap<FName, FWildfireObjectSpec> Objects;
	TMap<FString, FWildfireUnitSpec> Units;  // keyed by the contract's unit type names: heli, crew, drone
	TMap<int32, FWildfireLandCoverSpec> LandCover;
	FWildfireLandCoverSpec DefaultLandCover;
	FWildfireTerrainSpec Terrain;
	FWildfireFireSpec Fire;

	const FWildfireLandCoverSpec& Cover(int32 Code) const;
	const FWildfireObjectSpec* FindObject(FName Name) const { return Objects.Find(Name); }
	// Mesh asset path of a part's shape (a catalog shape name or already a path).
	FString MeshPath(const FString& Shape) const;

	// Reads and checks the file; on error returns false with a message (every object reference must resolve).
	static bool LoadFromFile(const FString& Path, FWildfireVisualCatalog& Out, FString& Error);
};
