#include "WildfireConfig.h"

#include "Misc/SecureHash.h"

namespace
{
	FFuelModelParams MakeFuel(const TCHAR* Key, const TCHAR* Description, EFuelCategory Category, float L1, float L10,
		float L100, float LLive, float Sav1, float SavLive, float Depth, float Mx, float Waf)
	{
		FFuelModelParams F;
		F.Key = Key;
		F.Description = Description;
		F.Category = Category;
		F.Load1h = L1;
		F.Load10h = L10;
		F.Load100h = L100;
		F.LoadLive = LLive;
		F.Sav1h = Sav1;
		F.SavLive = SavLive;
		F.DepthFt = Depth;
		F.MxDeadPct = Mx;
		F.WindAdjustment = Waf;
		return F;
	}

	FLandCoverRule MakeCover(int32 Code, const TCHAR* Name, const TCHAR* Fuel, float Value, float Routing,
		const TCHAR* SparseFuel = TEXT(""), float SparseBelow = 0.f, float LoadMult = 1.f)
	{
		FLandCoverRule R;
		R.Code = Code;
		R.Name = Name;
		R.FuelModel = Fuel[0] ? FName(Fuel) : NAME_None;
		R.SparseFuelModel = SparseFuel[0] ? FName(SparseFuel) : NAME_None;
		R.SparseCanopyBelow = SparseBelow;
		R.LoadMultiplier = LoadMult;
		R.Value = Value;
		R.RoutingSpeedFactor = Routing;
		return R;
	}

	FMoistureClass MakeMoisture(const TCHAR* Name, float D1, float D10, float D100, float Live)
	{
		FMoistureClass M;
		M.Name = Name;
		M.Dead1hPct = D1;
		M.Dead10hPct = D10;
		M.Dead100hPct = D100;
		M.LivePct = Live;
		return M;
	}
}

FFireConfig::FFireConfig()
{
	// Anderson (1982) standard fuel models (configs/fire.yaml). Loads t/ac, SAV 1/ft, depth ft, Mx %, WAF.
	FuelModels = {
		MakeFuel(TEXT("FM1"), TEXT("short grass (dry Lebanese grassland / fallow)"), EFuelCategory::Grass,
			0.74f, 0.f, 0.f, 0.f, 3500.f, 1500.f, 1.0f, 12.f, 0.36f),
		MakeFuel(TEXT("FM2"), TEXT("timber, grass and understory (open pine)"), EFuelCategory::Forest,
			2.0f, 1.0f, 0.5f, 0.5f, 3000.f, 1500.f, 1.0f, 15.f, 0.2f),
		MakeFuel(TEXT("FM4"), TEXT("chaparral / dense maquis"), EFuelCategory::Shrub,
			5.01f, 4.01f, 2.0f, 5.01f, 2000.f, 1500.f, 6.0f, 20.f, 0.55f),
		MakeFuel(TEXT("FM6"), TEXT("dormant brush / garrigue"), EFuelCategory::Shrub,
			1.5f, 2.5f, 2.0f, 0.f, 1750.f, 1500.f, 2.5f, 25.f, 0.44f),
		MakeFuel(TEXT("FM8"), TEXT("closed timber litter (village / urban interface, low spread, D6)"), EFuelCategory::Village,
			1.5f, 1.0f, 2.5f, 0.f, 2000.f, 1500.f, 0.2f, 30.f, 0.2f),
		MakeFuel(TEXT("FM9"), TEXT("hardwood litter (spare)"), EFuelCategory::Village,
			2.92f, 0.41f, 0.15f, 0.f, 2500.f, 1500.f, 0.2f, 25.f, 0.2f),
		MakeFuel(TEXT("FM10"), TEXT("timber litter and understory (pine/oak forest)"), EFuelCategory::Forest,
			3.01f, 2.0f, 5.01f, 2.0f, 2000.f, 1500.f, 1.0f, 25.f, 0.2f),
	};

	// ESA WorldCover -> fuel (PROJECT.md §5.8 mapping), value weights (§5.2) and truck speed factors (units.yaml).
	LandCover = {
		MakeCover(10, TEXT("tree cover"), TEXT("FM10"), 1.f, 0.35f, TEXT("FM2"), 0.3f),
		MakeCover(20, TEXT("shrubland (maquis)"), TEXT("FM4"), 0.5f, 0.5f),
		MakeCover(30, TEXT("grassland"), TEXT("FM1"), 0.3f, 1.0f),
		MakeCover(40, TEXT("cropland (low grass)"), TEXT("FM1"), 20.f, 0.9f, TEXT(""), 0.f, 0.7f),
		MakeCover(50, TEXT("built-up (village, burnable D6)"), TEXT("FM8"), 100.f, 0.6f),
		MakeCover(60, TEXT("bare / sparse"), TEXT(""), 0.f, 0.8f),
		MakeCover(70, TEXT("snow and ice"), TEXT(""), 0.f, 0.2f),
		MakeCover(80, TEXT("permanent water"), TEXT(""), 0.f, 0.f),
		MakeCover(90, TEXT("herbaceous wetland"), TEXT(""), 0.f, 0.f),
		MakeCover(95, TEXT("mangroves"), TEXT(""), 0.f, 0.f),
		MakeCover(100, TEXT("moss and lichen"), TEXT(""), 0.f, 0.8f),
	};

	LoadMultipliers = {0.7f, 0.85f, 1.0f, 1.15f, 1.3f};

	// Scott & Burgan (2005) D1..D4 with L1..L4, plus an extra "extreme" class for very-dry afternoons.
	MoistureClasses = {
		MakeMoisture(TEXT("extreme"), 2.f, 3.f, 4.f, 60.f),
		MakeMoisture(TEXT("very_dry"), 3.f, 4.f, 5.f, 60.f),
		MakeMoisture(TEXT("dry"), 6.f, 7.f, 8.f, 90.f),
		MakeMoisture(TEXT("moderate"), 9.f, 10.f, 11.f, 120.f),
		MakeMoisture(TEXT("humid"), 12.f, 13.f, 14.f, 150.f),
	};
}

int32 FFireConfig::FindFuelModel(FName Key) const
{
	return FuelModels.IndexOfByPredicate([Key](const FFuelModelParams& F) { return F.Key == Key; });
}

const FLandCoverRule* FFireConfig::FindLandCover(int32 Code) const
{
	return LandCover.FindByPredicate([Code](const FLandCoverRule& R) { return R.Code == Code; });
}

float FFireConfig::BurnMinutes(EFuelCategory Category) const
{
	switch (Category)
	{
	case EFuelCategory::Grass: return BurnMinGrass;
	case EFuelCategory::Shrub: return BurnMinShrub;
	case EFuelCategory::Forest: return BurnMinForest;
	case EFuelCategory::Village: return BurnMinVillage;
	default: return 0.f;
	}
}

float FFireConfig::ExtinguishLitres(EFuelCategory Category) const
{
	switch (Category)
	{
	case EFuelCategory::Grass: return Water.ExtinguishGrassL;
	case EFuelCategory::Shrub: return Water.ExtinguishShrubL;
	case EFuelCategory::Forest: return Water.ExtinguishForestL;
	case EFuelCategory::Village: return Water.ExtinguishVillageL;
	default: return TNumericLimits<float>::Max();
	}
}

float FCrewConfig::LineRate(EFuelCategory Category) const
{
	switch (Category)
	{
	case EFuelCategory::Grass: return LineRateGrass;
	case EFuelCategory::Shrub: return LineRateShrub;
	case EFuelCategory::Forest: return LineRateForest;
	case EFuelCategory::Village: return LineRateVillage;
	default: return 0.f;
	}
}

FScenarioConfig::FScenarioConfig()
{
	ExtraFireDelaysMin = {0.f, 10.f, 20.f};

	FWindDirectionMode SeaBreeze;
	SeaBreeze.Weight = 0.6f;
	SeaBreeze.MeanDeg = 250.f;
	SeaBreeze.StdDeg = 30.f;
	FWindDirectionMode Easterly;
	Easterly.Weight = 0.4f;
	Easterly.MeanDeg = 90.f;
	Easterly.StdDeg = 35.f;
	WindDirections = {SeaBreeze, Easterly};
}

FString FWildfireConfig::Hash() const
{
	FString Text;
	FWildfireConfig::StaticStruct()->ExportText(Text, this, nullptr, nullptr, PPF_None, nullptr);
	FTCHARToUTF8 Utf8(*Text);
	FSHAHash Sha;
	FSHA1::HashBuffer(Utf8.Get(), Utf8.Length(), Sha.Hash);
	return Sha.ToString().Left(12).ToLower();
}
