#include "WildfireMeshKit.h"

#include "Engine/StaticMesh.h"
#include "MeshDescription.h"
#include "StaticMeshAttributes.h"

namespace
{
	/** Colours are written as sRGB hex (like an artist's palette); the materials decode them. */
	FLinearColor Hex(const TCHAR* Code)
	{
		return FLinearColor::FromSRGBColor(FColor::FromHex(Code));
	}
}

// ------------------------------------------------------------------------------------- builder

void FWildfireMeshBuilder::AddRawTriangle(const FVector& A, const FVector& B, const FVector& C, const FLinearColor& Color,
	FVector2f UvA, FVector2f UvB, FVector2f UvC)
{
	// Unreal's front face is the side where cross(B - A, C - A) points AWAY from the viewer, so the
	// visible side's normal is the opposite of that cross product.
	const FVector3f N = FVector3f(-FVector::CrossProduct(B - A, C - A).GetSafeNormal());
	const uint32 Base = Positions.Num();
	Positions.Append({FVector3f(A), FVector3f(B), FVector3f(C)});
	Normals.Append({N, N, N});
	const FVector4f Col(Color.R, Color.G, Color.B, Color.A);
	Colors.Append({Col, Col, Col});
	Uvs.Append({UvA, UvB, UvC});
	Indices.Append({Base, Base + 1, Base + 2});
}

void FWildfireMeshBuilder::AddTriangle(FVector A, FVector B, FVector C, const FLinearColor& Color, const FVector& Inside,
	FVector2f UvA, FVector2f UvB, FVector2f UvC)
{
	// The front (visible) side must face away from the solid: cross(B - A, C - A) must point INTO it.
	const FVector Cross = FVector::CrossProduct(B - A, C - A);
	if (FVector::DotProduct(Cross, (A + B + C) / 3.0 - Inside) > 0.0)
	{
		Swap(B, C);
		Swap(UvB, UvC);
	}
	AddRawTriangle(A, B, C, Color, UvA, UvB, UvC);
}

void FWildfireMeshBuilder::AddBox(const FVector& Center, const FVector& Half, const FLinearColor& Color, const FRotator& Rotation)
{
	const FTransform T(Rotation, Center);
	FVector P[8];
	for (int32 I = 0; I < 8; ++I)
	{
		P[I] = T.TransformPosition(FVector((I & 1) ? Half.X : -Half.X, (I & 2) ? Half.Y : -Half.Y, (I & 4) ? Half.Z : -Half.Z));
	}
	const int32 Faces[6][4] = {{0, 1, 3, 2}, {4, 6, 7, 5}, {0, 4, 5, 1}, {2, 3, 7, 6}, {0, 2, 6, 4}, {1, 5, 7, 3}};
	for (const auto& F : Faces)
	{
		AddTriangle(P[F[0]], P[F[1]], P[F[2]], Color, Center);
		AddTriangle(P[F[0]], P[F[2]], P[F[3]], Color, Center);
	}
}

void FWildfireMeshBuilder::AddCylinder(const FVector& Base, float Radius, float TopRadius, float Height, int32 Sides,
	const FLinearColor& Color, const FRotator& Rotation)
{
	const FTransform T(Rotation, Base);
	const FVector Inside = T.TransformPosition(FVector(0, 0, Height * 0.5f));
	const FVector Bottom = T.TransformPosition(FVector::ZeroVector);
	const FVector Top = T.TransformPosition(FVector(0, 0, Height));
	Sides = FMath::Max(3, Sides);
	for (int32 S = 0; S < Sides; ++S)
	{
		const float A0 = 2.f * PI * S / Sides;
		const float A1 = 2.f * PI * (S + 1) / Sides;
		const FVector B0 = T.TransformPosition(FVector(FMath::Cos(A0) * Radius, FMath::Sin(A0) * Radius, 0));
		const FVector B1 = T.TransformPosition(FVector(FMath::Cos(A1) * Radius, FMath::Sin(A1) * Radius, 0));
		const FVector T0 = T.TransformPosition(FVector(FMath::Cos(A0) * TopRadius, FMath::Sin(A0) * TopRadius, Height));
		const FVector T1 = T.TransformPosition(FVector(FMath::Cos(A1) * TopRadius, FMath::Sin(A1) * TopRadius, Height));
		AddTriangle(B0, B1, T1, Color, Inside);
		if (TopRadius > 0.f)
		{
			AddTriangle(B0, T1, T0, Color, Inside);
			AddTriangle(Top, T0, T1, Color, Inside);
		}
		AddTriangle(Bottom, B1, B0, Color, Inside);
	}
}

void FWildfireMeshBuilder::AddEllipsoid(const FVector& Center, const FVector& Radii, int32 Segments, int32 Rings, const FLinearColor& Color)
{
	Segments = FMath::Max(3, Segments);
	Rings = FMath::Max(2, Rings);
	auto Point = [&](int32 Ring, int32 Seg)
	{
		const float Phi = PI * Ring / Rings;
		const float Theta = 2.f * PI * Seg / Segments;
		return Center + FVector(FMath::Sin(Phi) * FMath::Cos(Theta) * Radii.X, FMath::Sin(Phi) * FMath::Sin(Theta) * Radii.Y, FMath::Cos(Phi) * Radii.Z);
	};
	for (int32 R = 0; R < Rings; ++R)
	{
		for (int32 S = 0; S < Segments; ++S)
		{
			const FVector P00 = Point(R, S), P01 = Point(R, S + 1), P10 = Point(R + 1, S), P11 = Point(R + 1, S + 1);
			if (R > 0)
			{
				AddTriangle(P00, P01, P11, Color, Center);
			}
			if (R < Rings - 1)
			{
				AddTriangle(P00, P11, P10, Color, Center);
			}
		}
	}
}

void FWildfireMeshBuilder::AddCard(const FVector& A, const FVector& B, const FVector& C, const FVector& D, const FLinearColor& Color)
{
	const FVector2f UvA(0, 1), UvB(1, 1), UvC(1, 0), UvD(0, 0);
	// Both windings, so the card is visible from either side even with a one-sided material.
	AddRawTriangle(A, B, C, Color, UvA, UvB, UvC);
	AddRawTriangle(A, C, D, Color, UvA, UvC, UvD);
	AddRawTriangle(A, C, B, Color, UvA, UvC, UvB);
	AddRawTriangle(A, D, C, Color, UvA, UvD, UvC);
}

UStaticMesh* FWildfireMeshBuilder::Build(UObject* Outer, FName Name, UMaterialInterface* Material) const
{
	FMeshDescription Description;
	FStaticMeshAttributes Attributes(Description);
	Attributes.Register();

	TVertexAttributesRef<FVector3f> VertexPositions = Attributes.GetVertexPositions();
	TVertexInstanceAttributesRef<FVector3f> InstanceNormals = Attributes.GetVertexInstanceNormals();
	TVertexInstanceAttributesRef<FVector4f> InstanceColors = Attributes.GetVertexInstanceColors();
	TVertexInstanceAttributesRef<FVector2f> InstanceUvs = Attributes.GetVertexInstanceUVs();
	InstanceUvs.SetNumChannels(1);

	const FPolygonGroupID Group = Description.CreatePolygonGroup();
	Attributes.GetPolygonGroupMaterialSlotNames()[Group] = TEXT("Main");

	Description.ReserveNewVertices(Positions.Num());
	Description.ReserveNewVertexInstances(Positions.Num());
	Description.ReserveNewTriangles(Indices.Num() / 3);
	TArray<FVertexInstanceID> Instances;
	Instances.Reserve(Positions.Num());
	for (int32 I = 0; I < Positions.Num(); ++I)
	{
		const FVertexID V = Description.CreateVertex();
		VertexPositions[V] = Positions[I];
		const FVertexInstanceID VI = Description.CreateVertexInstance(V);
		InstanceNormals[VI] = Normals[I];
		InstanceColors[VI] = Colors[I];
		InstanceUvs.Set(VI, 0, Uvs[I]);
		Instances.Add(VI);
	}
	for (int32 I = 0; I + 2 < Indices.Num(); I += 3)
	{
		Description.CreateTriangle(Group, {Instances[Indices[I]], Instances[Indices[I + 1]], Instances[Indices[I + 2]]});
	}

	UStaticMesh* Mesh = NewObject<UStaticMesh>(Outer, Name, RF_Transient);
	Mesh->GetStaticMaterials().Add(FStaticMaterial(Material, TEXT("Main"), TEXT("Main")));
	UStaticMesh::FBuildMeshDescriptionsParams Params;
	Params.bMarkPackageDirty = false;
	Params.bBuildSimpleCollision = false;
	Params.bCommitMeshDescription = false;
	Params.bFastBuild = true;
	Mesh->BuildFromMeshDescriptions({&Description}, Params);
	return Mesh;
}

// ------------------------------------------------------------------------------------- catalogue

namespace WildfireMeshKit
{
	UStaticMesh* AleppoPine(UObject* Outer, UMaterialInterface* Material)
	{
		// Pinus brutia / halepensis: ~12 m, a bare lower trunk and an irregular umbrella crown.
		FWildfireMeshBuilder B;
		const FLinearColor Bark = Hex(TEXT("5B4636"));
		const FLinearColor Needles = Hex(TEXT("3F5B2B"));
		const FLinearColor NeedlesDark = Hex(TEXT("33492A"));
		B.AddCylinder(FVector(0, 0, 0), 22.f, 12.f, 820.f, 6, Bark);
		B.AddCylinder(FVector(0, 0, 600), 9.f, 5.f, 260.f, 5, Bark, FRotator(35, 20, 0));
		B.AddEllipsoid(FVector(0, 0, 930), FVector(330, 300, 170), 8, 5, Needles);
		B.AddEllipsoid(FVector(140, 90, 1030), FVector(210, 190, 130), 7, 4, NeedlesDark);
		B.AddEllipsoid(FVector(-120, -80, 820), FVector(220, 200, 120), 7, 4, Needles);
		return B.Build(Outer, TEXT("SM_AleppoPine"), Material);
	}

	UStaticMesh* LebanonCedar(UObject* Outer, UMaterialInterface* Material)
	{
		// Cedrus libani: ~18 m, massive trunk, wide flat horizontal tiers (the flag's tree).
		FWildfireMeshBuilder B;
		const FLinearColor Bark = Hex(TEXT("4E3C30"));
		const FLinearColor Foliage = Hex(TEXT("2F4B33"));
		B.AddCylinder(FVector(0, 0, 0), 45.f, 18.f, 1500.f, 7, Bark);
		const float Tiers[4][3] = {{520.f, 500.f, 110.f}, {820.f, 420.f, 100.f}, {1120.f, 320.f, 90.f}, {1420.f, 200.f, 80.f}};
		for (const auto& T : Tiers)
		{
			B.AddCylinder(FVector(0, 0, T[0]), T[1], T[1] * 0.75f, T[2], 9, Foliage);
		}
		B.AddCylinder(FVector(0, 0, 1500), 90.f, 0.f, 260.f, 7, Foliage);
		return B.Build(Outer, TEXT("SM_LebanonCedar"), Material);
	}

	UStaticMesh* Oak(UObject* Outer, UMaterialInterface* Material)
	{
		// Quercus calliprinos (kermes oak): ~7 m, rounded dense crown.
		FWildfireMeshBuilder B;
		B.AddCylinder(FVector(0, 0, 0), 20.f, 12.f, 380.f, 6, Hex(TEXT("5A4A3A")));
		B.AddEllipsoid(FVector(0, 0, 500), FVector(300, 280, 230), 8, 5, Hex(TEXT("4D6A33")));
		B.AddEllipsoid(FVector(90, -60, 600), FVector(170, 160, 140), 6, 4, Hex(TEXT("587538")));
		return B.Build(Outer, TEXT("SM_Oak"), Material);
	}

	UStaticMesh* MaquisShrub(UObject* Outer, UMaterialInterface* Material)
	{
		// Maquis / garrigue clump: 1-2 m of dense evergreen shrubs.
		FWildfireMeshBuilder B;
		B.AddEllipsoid(FVector(0, 0, 70), FVector(120, 100, 80), 7, 4, Hex(TEXT("5C6E3B")));
		B.AddEllipsoid(FVector(80, 60, 55), FVector(80, 75, 60), 6, 3, Hex(TEXT("6B7A42")));
		B.AddEllipsoid(FVector(-70, 50, 45), FVector(70, 65, 50), 6, 3, Hex(TEXT("54663A")));
		return B.Build(Outer, TEXT("SM_MaquisShrub"), Material);
	}

	UStaticMesh* VillageHouse(UObject* Outer, UMaterialInterface* Material)
	{
		// Mountain-village house: two floors of limestone, flat concrete roof with a parapet and a water tank.
		FWildfireMeshBuilder B;
		const FLinearColor Stone = Hex(TEXT("CDBB9C"));
		const FLinearColor Roof = Hex(TEXT("A39886"));
		B.AddBox(FVector(0, 0, 300), FVector(500, 400, 300), Stone);
		B.AddBox(FVector(0, 0, 615), FVector(510, 410, 15), Roof);
		B.AddBox(FVector(0, 405, 660), FVector(510, 8, 35), Roof);
		B.AddBox(FVector(0, -405, 660), FVector(510, 8, 35), Roof);
		B.AddCylinder(FVector(250, 150, 630), 60.f, 60.f, 130.f, 8, Hex(TEXT("2B2B2B")));
		// Windows and door (dark insets on two faces).
		for (int32 W = -1; W <= 1; ++W)
		{
			B.AddBox(FVector(W * 280.f, -402, 420), FVector(55, 4, 70), Hex(TEXT("3B342C")));
			B.AddBox(FVector(W * 280.f, -402, 160), FVector(55, 4, 70), Hex(TEXT("3B342C")));
		}
		B.AddBox(FVector(502, 0, 120), FVector(4, 70, 120), Hex(TEXT("5A3C28")));
		return B.Build(Outer, TEXT("SM_VillageHouse"), Material);
	}

	UStaticMesh* FlameCards(UObject* Outer, UMaterialInterface* Material)
	{
		// Three crossed vertical cards, 3 m wide x 4 m tall; the material draws the flame.
		FWildfireMeshBuilder B;
		for (int32 K = 0; K < 3; ++K)
		{
			const float A = PI * K / 3.f;
			const FVector D(FMath::Cos(A) * 150.f, FMath::Sin(A) * 150.f, 0.f);
			B.AddCard(-D, D, D + FVector(0, 0, 400), -D + FVector(0, 0, 400), FLinearColor::White);
		}
		return B.Build(Outer, TEXT("SM_FlameCards"), Material);
	}

	UStaticMesh* SmokePuff(UObject* Outer, UMaterialInterface* Material)
	{
		// Three vertical cards + one horizontal card, 1 m: reads as a soft puff from any angle.
		FWildfireMeshBuilder B;
		for (int32 K = 0; K < 3; ++K)
		{
			const float A = PI * K / 3.f;
			const FVector D(FMath::Cos(A) * 50.f, FMath::Sin(A) * 50.f, 0.f);
			B.AddCard(-D - FVector(0, 0, 50), D - FVector(0, 0, 50), D + FVector(0, 0, 50), -D + FVector(0, 0, 50), FLinearColor::White);
		}
		B.AddCard(FVector(-50, -50, 0), FVector(50, -50, 0), FVector(50, 50, 0), FVector(-50, 50, 0), FLinearColor::White);
		return B.Build(Outer, TEXT("SM_SmokePuff"), Material);
	}

	UStaticMesh* HelicopterBody(UObject* Outer, UMaterialInterface* Material)
	{
		// Bell / Agusta AB 212 (Lebanese Air Force firefighting): ~12.9 m fuselage, X = forward.
		FWildfireMeshBuilder B;
		const FLinearColor Body = Hex(TEXT("6B6A45"));
		const FLinearColor Dark = Hex(TEXT("3A3A2C"));
		const FLinearColor Glass = Hex(TEXT("2C3A44"));
		B.AddEllipsoid(FVector(120, 0, 200), FVector(360, 135, 140), 10, 6, Body);
		B.AddEllipsoid(FVector(370, 0, 210), FVector(150, 115, 105), 8, 5, Glass);
		B.AddBox(FVector(30, 0, 335), FVector(150, 55, 40), Dark); // engine housing
		B.AddCylinder(FVector(-200, 0, 240), 55.f, 22.f, 720.f, 8, Body, FRotator(90, 0, 0)); // tail boom: pitch +90 turns +Z into -X
		B.AddBox(FVector(-900, 0, 330), FVector(45, 8, 120), Body, FRotator(0, 0, 0)); // vertical fin
		B.AddBox(FVector(-520, 0, 245), FVector(25, 120, 6), Body); // stabiliser
		for (int32 S = -1; S <= 1; S += 2)
		{
			B.AddBox(FVector(80, S * 125.f, 18), FVector(230, 7, 7), Dark); // skid
			B.AddBox(FVector(200, S * 110.f, 60), FVector(7, 7, 45), Dark);
			B.AddBox(FVector(-60, S * 110.f, 60), FVector(7, 7, 45), Dark);
		}
		B.AddCylinder(FVector(-910, 18, 360), 120.f, 120.f, 4.f, 10, Dark, FRotator(0, 0, 90)); // tail rotor disc
		B.AddCylinder(FVector(30, 0, 370), 18.f, 14.f, 50.f, 6, Dark); // mast
		return B.Build(Outer, TEXT("SM_AB212"), Material);
	}

	UStaticMesh* RotorDisc(UObject* Outer, UMaterialInterface* Material, float RadiusCm, int32 Blades)
	{
		FWildfireMeshBuilder B;
		const FLinearColor Blade = Hex(TEXT("262626"));
		B.AddCylinder(FVector(0, 0, -10), 30.f, 25.f, 20.f, 8, Blade);
		for (int32 K = 0; K < Blades; ++K)
		{
			const float Yaw = 360.f * K / Blades;
			const FRotator R(0, Yaw, 0);
			B.AddBox(R.RotateVector(FVector(RadiusCm * 0.5f, 0, 0)), FVector(RadiusCm * 0.5f, RadiusCm * 0.035f, 2.5f), Blade, R);
		}
		return B.Build(Outer, *FString::Printf(TEXT("SM_Rotor_%d"), Blades), Material);
	}

	UStaticMesh* BambiBucket(UObject* Outer, UMaterialInterface* Material)
	{
		// ~700 L Bambi bucket: orange frustum, ~1.2 m tall, pivot at the top (cable attachment).
		FWildfireMeshBuilder B;
		B.AddCylinder(FVector(0, 0, -120), 55.f, 75.f, 120.f, 10, Hex(TEXT("E2621B")));
		B.AddCylinder(FVector(0, 0, -128), 30.f, 30.f, 8.f, 8, Hex(TEXT("222222")));
		return B.Build(Outer, TEXT("SM_BambiBucket"), Material);
	}

	UStaticMesh* EngineTruck(UObject* Outer, UMaterialInterface* Material)
	{
		// Light 4x4 wildland engine (~6.5 x 2.3 x 2.9 m): red body, white stripe, 1,500 L tank. X = forward.
		FWildfireMeshBuilder B;
		const FLinearColor Red = Hex(TEXT("B5221C"));
		const FLinearColor White = Hex(TEXT("E8E8E2"));
		const FLinearColor Black = Hex(TEXT("1E1E1E"));
		B.AddBox(FVector(220, 0, 170), FVector(100, 115, 95), Red);            // cab
		B.AddBox(FVector(318, 0, 210), FVector(4, 95, 45), Hex(TEXT("2E3D48"))); // windscreen
		B.AddBox(FVector(-90, 0, 180), FVector(205, 115, 105), Red);           // tank body
		B.AddBox(FVector(-90, 0, 200), FVector(207, 117, 12), White);          // stripe
		B.AddBox(FVector(230, 0, 272), FVector(30, 60, 8), Hex(TEXT("2060E0"))); // light bar
		B.AddBox(FVector(30, 0, 70), FVector(300, 100, 25), Black);            // chassis
		const float WheelX[2] = {200.f, -180.f};
		for (float X : WheelX)
		{
			for (int32 S = -1; S <= 1; S += 2)
			{
				B.AddCylinder(FVector(X, S * 100.f, 55), 55.f, 55.f, 35.f, 10, Black, FRotator(0, 0, S * 90.f));
			}
		}
		B.AddCylinder(FVector(-300, 0, 230), 20.f, 20.f, 60.f, 6, Hex(TEXT("D0D0D0")), FRotator(-90, 0, 0)); // hose reel
		return B.Build(Outer, TEXT("SM_EngineTruck"), Material);
	}

	UStaticMesh* Quadcopter(UObject* Outer, UMaterialInterface* Material)
	{
		// ~1 m thermal-camera quadcopter.
		FWildfireMeshBuilder B;
		const FLinearColor Grey = Hex(TEXT("3C3F44"));
		B.AddBox(FVector(0, 0, 0), FVector(18, 18, 7), Grey);
		B.AddEllipsoid(FVector(16, 0, -10), FVector(6, 6, 6), 6, 3, Hex(TEXT("111111")));
		for (int32 K = 0; K < 4; ++K)
		{
			const FRotator R(0, 45.f + 90.f * K, 0);
			B.AddBox(R.RotateVector(FVector(28, 0, 0)), FVector(28, 2.5f, 2.5f), Grey, R);
			B.AddCylinder(R.RotateVector(FVector(55, 0, 3)), 22.f, 22.f, 1.5f, 10, Hex(TEXT("E07020")));
		}
		return B.Build(Outer, TEXT("SM_Quadcopter"), Material);
	}

	UStaticMesh* WaterCurtain(UObject* Outer, UMaterialInterface* Material)
	{
		// Falling water: an open frustum 1 unit tall (scaled in Z by the fall height), narrow at the top.
		FWildfireMeshBuilder B;
		const int32 Sides = 12;
		for (int32 S = 0; S < Sides; ++S)
		{
			const float A0 = 2.f * PI * S / Sides, A1 = 2.f * PI * (S + 1) / Sides;
			const FVector T0(FMath::Cos(A0) * 60.f, FMath::Sin(A0) * 60.f, 0.f), T1(FMath::Cos(A1) * 60.f, FMath::Sin(A1) * 60.f, 0.f);
			const FVector B0(FMath::Cos(A0) * 420.f, FMath::Sin(A0) * 420.f, -1.f), B1(FMath::Cos(A1) * 420.f, FMath::Sin(A1) * 420.f, -1.f);
			B.AddCard(B0, B1, T1, T0, FLinearColor::White);
		}
		return B.Build(Outer, TEXT("SM_WaterCurtain"), Material);
	}

	UStaticMesh* Beacon(UObject* Outer, UMaterialInterface* Material)
	{
		// Map marker: a 30 m pole with a glowing ball (colour from the marker material instance).
		FWildfireMeshBuilder B;
		B.AddCylinder(FVector(0, 0, 0), 60.f, 40.f, 3000.f, 6, FLinearColor::White);
		B.AddEllipsoid(FVector(0, 0, 3200), FVector(260, 260, 260), 10, 6, FLinearColor::White);
		return B.Build(Outer, TEXT("SM_Beacon"), Material);
	}

	UStaticMesh* Cable(UObject* Outer, UMaterialInterface* Material)
	{
		// 1 m long thin line hanging down from the pivot (scaled in Z to the bucket length).
		FWildfireMeshBuilder B;
		B.AddCylinder(FVector(0, 0, -100), 3.f, 3.f, 100.f, 5, Hex(TEXT("202020")));
		return B.Build(Outer, TEXT("SM_Cable"), Material);
	}
}
