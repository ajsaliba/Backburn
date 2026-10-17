// Procedural low-poly meshes, built once at start-up as real UStaticMesh objects (so they can be
// drawn by instanced components like any asset). Each shape is a few primitives with vertex colours;
// sizes are true to scale in centimetres (e.g. an AB 212 is ~17 m long with its rotor).
//
// Replace any of them with an artist asset in Project Settings > Wildfire > Visuals > Meshes.

#pragma once

#include "CoreMinimal.h"

class UMaterialInterface;
class UStaticMesh;

/** Collects triangles, then builds a static mesh. Triangles are flat-shaded and face outward. */
class WILDFIRE_API FWildfireMeshBuilder
{
public:
	/** Box centred at Center with half-size Half, rotated by Rotation. */
	void AddBox(const FVector& Center, const FVector& Half, const FLinearColor& Color, const FRotator& Rotation = FRotator::ZeroRotator);

	/** Cylinder / cone / frustum standing on Base (along +Z before Rotation). TopRadius 0 = cone. */
	void AddCylinder(const FVector& Base, float Radius, float TopRadius, float Height, int32 Sides, const FLinearColor& Color,
		const FRotator& Rotation = FRotator::ZeroRotator);

	/** Ellipsoid (low-poly sphere) centred at Center with radii Radii. */
	void AddEllipsoid(const FVector& Center, const FVector& Radii, int32 Segments, int32 Rings, const FLinearColor& Color);

	/** Two-sided quad A-B-C-D with UVs (0,1)(1,1)(1,0)(0,0), used for flame and smoke cards. */
	void AddCard(const FVector& A, const FVector& B, const FVector& C, const FVector& D, const FLinearColor& Color);

	/** Bake into a transient static mesh using one material. */
	UStaticMesh* Build(UObject* Outer, FName Name, UMaterialInterface* Material) const;

	int32 NumTriangles() const { return Indices.Num() / 3; }

private:
	/** One triangle; flipped if needed so its normal points away from Inside. */
	void AddTriangle(FVector A, FVector B, FVector C, const FLinearColor& Color, const FVector& Inside,
		FVector2f UvA = FVector2f::ZeroVector, FVector2f UvB = FVector2f::ZeroVector, FVector2f UvC = FVector2f::ZeroVector);
	void AddRawTriangle(const FVector& A, const FVector& B, const FVector& C, const FLinearColor& Color,
		FVector2f UvA, FVector2f UvB, FVector2f UvC);

	TArray<FVector3f> Positions;
	TArray<FVector3f> Normals;
	TArray<FVector4f> Colors;
	TArray<FVector2f> Uvs;
	TArray<uint32> Indices;
};

/** The catalogue of procedural shapes used by the viewer. */
namespace WildfireMeshKit
{
	WILDFIRE_API UStaticMesh* AleppoPine(UObject* Outer, UMaterialInterface* Material);
	WILDFIRE_API UStaticMesh* LebanonCedar(UObject* Outer, UMaterialInterface* Material);
	WILDFIRE_API UStaticMesh* Oak(UObject* Outer, UMaterialInterface* Material);
	WILDFIRE_API UStaticMesh* MaquisShrub(UObject* Outer, UMaterialInterface* Material);
	WILDFIRE_API UStaticMesh* VillageHouse(UObject* Outer, UMaterialInterface* Material);
	WILDFIRE_API UStaticMesh* FlameCards(UObject* Outer, UMaterialInterface* Material);
	WILDFIRE_API UStaticMesh* SmokePuff(UObject* Outer, UMaterialInterface* Material);
	WILDFIRE_API UStaticMesh* HelicopterBody(UObject* Outer, UMaterialInterface* Material);
	WILDFIRE_API UStaticMesh* RotorDisc(UObject* Outer, UMaterialInterface* Material, float RadiusCm, int32 Blades);
	WILDFIRE_API UStaticMesh* BambiBucket(UObject* Outer, UMaterialInterface* Material);
	WILDFIRE_API UStaticMesh* EngineTruck(UObject* Outer, UMaterialInterface* Material);
	WILDFIRE_API UStaticMesh* Quadcopter(UObject* Outer, UMaterialInterface* Material);
	WILDFIRE_API UStaticMesh* WaterCurtain(UObject* Outer, UMaterialInterface* Material);
	WILDFIRE_API UStaticMesh* Beacon(UObject* Outer, UMaterialInterface* Material);
	WILDFIRE_API UStaticMesh* Cable(UObject* Outer, UMaterialInterface* Material);
}
