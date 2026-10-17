#include "WildfireVisualCatalog.h"

#include <string>

#include "Misc/FileHelper.h"
#include "WfJson.h"

namespace
{
FString Str(const wf::Json& J) { return UTF8_TO_TCHAR(J.AsString().c_str()); }

FVector Vec3(const wf::Json& J, const FVector& Fallback)
{
	if (!J.IsArray() || J.size() != 3)
	{
		return Fallback;
	}
	return FVector(J[0].AsDouble(), J[1].AsDouble(), J[2].AsDouble());
}

// [r, g, b] or [r, g, b, a], linear.
FLinearColor Color(const wf::Json& J, const FLinearColor& Fallback = FLinearColor::White)
{
	if (!J.IsArray() || J.size() < 3)
	{
		return Fallback;
	}
	const float A = J.size() > 3 ? static_cast<float>(J[3].AsDouble()) : 1.f;
	return FLinearColor(static_cast<float>(J[0].AsDouble()), static_cast<float>(J[1].AsDouble()), static_cast<float>(J[2].AsDouble()), A);
}

float Num(const wf::Json& J, float Fallback) { return static_cast<float>(J.AsDouble(Fallback)); }

EAxis::Type Axis(const std::string& Name)
{
	if (Name == "x") return EAxis::X;
	if (Name == "y") return EAxis::Y;
	if (Name == "z") return EAxis::Z;
	return EAxis::None;
}

FWildfireLandCoverSpec ParseCover(const wf::Json& J)
{
	FWildfireLandCoverSpec C;
	C.Name = Str(J["name"]);
	C.GroundColor = Color(J["ground_color"], FLinearColor::Gray);
	C.FlameHeightM = Num(J["flame_height_m"], 5.f);
	C.ObjectsPerCell = J["objects_per_cell"].AsInt(0);
	for (const wf::Json& E : J["objects"].items())
	{
		FWildfirePopulationEntry P;
		P.Object = FName(*Str(E["object"]));
		P.Weight = Num(E["weight"], 1.f);
		P.MinScale = Num(E["scale"][0], 1.f);
		P.MaxScale = Num(E["scale"][1], P.MinScale);
		C.TotalWeight += P.Weight;
		C.Objects.Add(P);
	}
	return C;
}
}  // namespace

const FWildfireLandCoverSpec& FWildfireVisualCatalog::Cover(int32 Code) const
{
	const FWildfireLandCoverSpec* Found = LandCover.Find(Code);
	return Found != nullptr ? *Found : DefaultLandCover;
}

FString FWildfireVisualCatalog::MeshPath(const FString& Shape) const
{
	const FString* Found = Shapes.Find(Shape);
	return Found != nullptr ? *Found : Shape;
}

bool FWildfireVisualCatalog::LoadFromFile(const FString& Path, FWildfireVisualCatalog& Out, FString& Error)
{
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *Path))
	{
		Error = FString::Printf(TEXT("cannot read %s"), *Path);
		return false;
	}
	const FTCHARToUTF8 Utf8(*Text);
	wf::Json Root;
	std::string ParseError;
	if (!wf::Json::Parse(std::string(Utf8.Get(), Utf8.Length()), Root, ParseError))
	{
		Error = FString::Printf(TEXT("%s: %s"), *Path, UTF8_TO_TCHAR(ParseError.c_str()));
		return false;
	}
	if (Root["schema"].AsInt() != 1)
	{
		Error = FString::Printf(TEXT("%s: unknown schema %d (expected 1)"), *Path, Root["schema"].AsInt());
		return false;
	}
	Out = FWildfireVisualCatalog();

	for (const auto& [ShapeName, ShapePath] : Root["shapes"].members())
	{
		Out.Shapes.Add(UTF8_TO_TCHAR(ShapeName.c_str()), Str(ShapePath));
	}

	for (const auto& [Name, J] : Root["objects"].members())
	{
		FWildfireObjectSpec O;
		O.Name = FName(UTF8_TO_TCHAR(Name.c_str()));
		O.Burned = J.Has("burned") ? FName(*Str(J["burned"])) : NAME_None;
		for (const wf::Json& P : J["parts"].items())
		{
			FWildfirePartSpec Part;
			Part.Shape = Str(P["shape"]);
			Part.bHasColor = P.Has("color");
			Part.Color = Color(P["color"]);
			Part.CenterM = Vec3(P["center_m"], FVector::ZeroVector);
			Part.SizeM = Vec3(P["size_m"], FVector::OneVector);
			const FVector R = Vec3(P["rotation_deg"], FVector::ZeroVector);
			Part.Rotation = FRotator(R.X, R.Y, R.Z);  // [pitch, yaw, roll]
			Part.Group = P.Has("group") ? FName(*Str(P["group"])) : NAME_None;
			O.Parts.Add(Part);
		}
		for (const auto& [GroupName, G] : J["groups"].members())
		{
			FWildfireGroupSpec Group;
			Group.Name = FName(UTF8_TO_TCHAR(GroupName.c_str()));
			Group.PivotM = Vec3(G["pivot_m"], FVector::ZeroVector);
			Group.SpinAxis = Axis(G["spin_axis"].AsString());
			Group.SpinRpm = Num(G["spin_rpm"], 0.f);
			O.Groups.Add(Group);
		}
		Out.Objects.Add(O.Name, O);
	}

	for (const auto& [Type, J] : Root["units"].members())
	{
		FWildfireUnitSpec U;
		U.Object = FName(*Str(J["object"]));
		U.LengthM = FMath::Max(0.01f, Num(J["length_m"], 1.f));
		U.DisplayLengthM = FMath::Max(U.LengthM, Num(J["display_length_m"], U.LengthM));
		U.HeightAboveGroundM = Num(J["height_above_ground_m"], 0.f);
		U.CruisePitchDeg = Num(J["cruise_pitch_deg"], 0.f);
		Out.Units.Add(UTF8_TO_TCHAR(Type.c_str()), U);
	}

	for (const auto& [Code, J] : Root["land_cover"].members())
	{
		if (Code == "default")
		{
			Out.DefaultLandCover = ParseCover(J);
		}
		else
		{
			Out.LandCover.Add(FCString::Atoi(UTF8_TO_TCHAR(Code.c_str())), ParseCover(J));
		}
	}

	const wf::Json& T = Root["terrain"];
	Out.Terrain.VerticesPerCell = T["vertices_per_cell"].AsInt(4);
	Out.Terrain.EdgeJitterCells = Num(T["edge_jitter_cells"], 0.5f);
	Out.Terrain.EdgeSoftnessCells = Num(T["edge_softness_cells"], 0.3f);
	Out.Terrain.DetailNoise = Num(T["detail_noise"], 0.07f);
	Out.Terrain.ColorVariation = Num(T["color_variation"], 0.15f);
	Out.Terrain.Burning = Color(T["burning_color"]);
	Out.Terrain.Burned = Color(T["burned_color"]);
	Out.Terrain.Wet = Color(T["wet_color"]);
	Out.Terrain.WetBlend = Num(T["wet_blend"], 0.6f);
	Out.Terrain.Firebreak = Color(T["firebreak_color"]);

	const wf::Json& F = Root["fire"];
	FWildfireFireSpec& FireSpec = Out.Fire;
	FireSpec.TonguesPerCell = F["tongues_per_cell"].AsInt(3);
	FireSpec.OuterColor = Color(F["outer_color"]);
	FireSpec.CoreColor = Color(F["core_color"]);
	FireSpec.LeanPerMps = Num(F["lean_per_mps"], 1.f / 3.f);
	FireSpec.MinLean = Num(F["lean_range"][0], 0.3f);
	FireSpec.MaxLean = Num(F["lean_range"][1], 2.5f);
	FireSpec.SmokeColor = Color(F["smoke_color"]);
	FireSpec.SmokeColumns = F["smoke_columns"].AsInt(16);
	FireSpec.PuffsPerColumn = F["puffs_per_column"].AsInt(8);
	FireSpec.SmokeTopM = Num(F["smoke_top_m"], 650.f);
	FireSpec.LightCount = F["light_count"].AsInt(6);
	FireSpec.LightHeightM = Num(F["light_height_m"], 250.f);
	FireSpec.LightColor = Color(F["light_color"]);
	FireSpec.LightCandela = Num(F["light_candela"], 6.0e5f);
	FireSpec.LightRadiusM = Num(F["light_radius_m"], 3000.f);

	// Every reference must resolve, so a typo shows up at load time and not as a missing tree.
	auto Check = [&](FName Object, const FString& Where) {
		if (Object != NAME_None && !Out.Objects.Contains(Object))
		{
			Error = FString::Printf(TEXT("%s: %s refers to unknown object '%s'"), *Path, *Where, *Object.ToString());
			return false;
		}
		return true;
	};
	for (const auto& [Name, O] : Out.Objects)
	{
		if (!Check(O.Burned, Name.ToString() + TEXT(".burned")))
		{
			return false;
		}
		for (const FWildfirePartSpec& P : O.Parts)
		{
			if (P.Group != NAME_None && !O.Groups.ContainsByPredicate([&](const FWildfireGroupSpec& G) { return G.Name == P.Group; }))
			{
				Error = FString::Printf(TEXT("%s: %s has a part in unknown group '%s'"), *Path, *Name.ToString(), *P.Group.ToString());
				return false;
			}
		}
	}
	for (const auto& [Type, U] : Out.Units)
	{
		if (!Check(U.Object, TEXT("units.") + Type))
		{
			return false;
		}
	}
	for (const auto& [Code, C] : Out.LandCover)
	{
		for (const FWildfirePopulationEntry& E : C.Objects)
		{
			if (!Check(E.Object, FString::Printf(TEXT("land_cover.%d"), Code)))
			{
				return false;
			}
		}
	}
	return true;
}
