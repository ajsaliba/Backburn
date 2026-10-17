#include "WildfireFireVisual.h"

#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Math/RandomStream.h"
#include "ProceduralMeshComponent.h"
#include "WfContract.h"
#include "WildfireSimActor.h"

namespace
{
constexpr double kCmPerM = 100.0;

// A 4-sided pyramid (both windings: visible from every side) with its apex at Apex.
void AddPyramid(TArray<FVector>& V, TArray<int32>& T, const FVector& Base, float HalfW, const FVector& Apex)
{
	const int32 B = V.Num();
	V.Append({Base + FVector(-HalfW, -HalfW, 0), Base + FVector(HalfW, -HalfW, 0), Base + FVector(HalfW, HalfW, 0), Base + FVector(-HalfW, HalfW, 0), Apex});
	for (int32 K = 0; K < 4; ++K)
	{
		const int32 A = B + K, C = B + (K + 1) % 4;
		T.Append({A, C, B + 4, A, B + 4, C});
	}
}
}  // namespace

FWildfireWind FWildfireWind::FromCompass(double FromDeg, double InSpeedMps)
{
	FWildfireWind W;
	const double To = FMath::DegreesToRadians(FromDeg + 180.0);  // compass direction the wind blows to
	W.BlowsTo = FVector(FMath::Sin(To), -FMath::Cos(To), 0.0);  // north = -y on the map
	W.SpeedMps = static_cast<float>(InSpeedMps);
	return W;
}

void UWildfireFireVisual::Init(const FWildfireFireSpec& InSpec, UMaterialInterface* Glow, UMaterialInterface* Smoke, UStaticMesh* Puff)
{
	Spec = InSpec;
	auto Tinted = [this](UMaterialInterface* Material, const FLinearColor& Color) -> UMaterialInterface* {
		if (Material == nullptr)
		{
			return nullptr;
		}
		UMaterialInstanceDynamic* Mid = UMaterialInstanceDynamic::Create(Material, this);
		Mid->SetVectorParameterValue(TEXT("Color"), Color);
		return Mid;
	};
	// Additive glow: colours add light (above 1 -> bloom), so flames never darken what is behind them.
	OuterMaterial = Tinted(Glow, Spec.OuterColor);
	CoreMaterial = Tinted(Glow, Spec.CoreColor);
	Flames = NewObject<UProceduralMeshComponent>(GetOwner());
	Flames->SetupAttachment(this);
	Flames->SetCastShadow(false);
	Flames->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Flames->RegisterComponent();

	UMaterialInterface* SmokeTint = Tinted(Smoke, Spec.SmokeColor);
	for (int32 K = 0; K < Spec.SmokeColumns * Spec.PuffsPerColumn; ++K)
	{
		UStaticMeshComponent* P = NewObject<UStaticMeshComponent>(GetOwner());
		P->SetStaticMesh(Puff);
		P->SetupAttachment(this);
		P->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		P->SetCastShadow(false);
		P->SetMaterial(0, SmokeTint);
		P->SetVisibility(false);
		P->RegisterComponent();
		Puffs.Add(P);
	}
	for (int32 K = 0; K < Spec.LightCount; ++K)
	{
		UPointLightComponent* L = NewObject<UPointLightComponent>(GetOwner());
		L->SetupAttachment(this);
		L->SetIntensityUnits(ELightUnits::Candelas);
		L->SetLightColor(Spec.LightColor);
		L->SetAttenuationRadius(Spec.LightRadiusM * kCmPerM);
		L->SetCastShadows(false);
		L->SetVisibility(false);
		L->RegisterComponent();
		Lights.Add(L);
	}
}

void UWildfireFireVisual::Clear()
{
	Flames->ClearAllMeshSections();
	for (UStaticMeshComponent* P : Puffs)
	{
		P->SetVisibility(false);
	}
	for (UPointLightComponent* L : Lights)
	{
		L->SetVisibility(false);
	}
}

void UWildfireFireVisual::Update(const AWildfireSimActor& Sim, TArrayView<const uint8> State, TArrayView<const uint8> LandCover, uint8 BurningState,
                                 const FWildfireWind& Wind, double NowSeconds, TFunctionRef<float(int32)> FlameHeight)
{
	const FVector Origin = Sim.GetActorLocation();
	const float Lean = FMath::Clamp(Wind.SpeedMps * Spec.LeanPerMps, Spec.MinLean, Spec.MaxLean);
	const double Cell = wf::kCellSizeM;

	// Flames per burning cell: a few tongues at fixed random spots, each flickering on its own.
	TArray<FVector> OuterV, CoreV;
	TArray<int32> OuterT, CoreT;
	int32 Count[wf::kNumSectors] = {0};
	double SumX[wf::kNumSectors] = {0}, SumY[wf::kNumSectors] = {0};
	for (int32 I = 0; I < State.Num(); ++I)
	{
		if (State[I] != BurningState)
		{
			continue;
		}
		const int32 Row = I / wf::kMapCells, Col = I % wf::kMapCells;
		const double X = (Col + 0.5) * Cell, Y = (Row + 0.5) * Cell;
		const float Fuel = I < LandCover.Num() ? FlameHeight(LandCover[I]) : 5.f;
		FRandomStream CellRng(I);
		for (int32 K = 0; K < Spec.TonguesPerCell; ++K)
		{
			const double TX = X + CellRng.FRandRange(-0.35f, 0.35f) * Cell;
			const double TY = Y + CellRng.FRandRange(-0.35f, 0.35f) * Cell;
			const float Flicker = 0.5f + 0.5f * FMath::Sin(static_cast<float>(NowSeconds * CellRng.FRandRange(5.f, 9.f) + CellRng.FRandRange(0.f, 6.3f)));
			const float H = Fuel * CellRng.FRandRange(0.6f, 1.1f) * (0.75f + 0.5f * Flicker);
			const float HalfW = FMath::Min(0.3f * H, 0.15f * static_cast<float>(Cell)) * kCmPerM;
			const FVector Base = Sim.SimToWorld(TX, TY, 0.0) - Origin;
			const FVector Tilt = Wind.BlowsTo * (0.35f * Lean * H * kCmPerM);
			AddPyramid(OuterV, OuterT, Base, HalfW, Base + FVector(0, 0, H * kCmPerM) + Tilt);
			AddPyramid(CoreV, CoreT, Base, 0.5f * HalfW, Base + FVector(0, 0, 0.55f * H * kCmPerM) + 0.55f * Tilt);
		}
		const int32 S = wf::SectorOfCell(Row, Col);
		++Count[S];
		SumX[S] += X;
		SumY[S] += Y;
	}
	Flames->ClearAllMeshSections();
	if (OuterV.Num() > 0)
	{
		const TArray<FVector> NoNormals;
		const TArray<FVector2D> NoUV;
		const TArray<FLinearColor> NoColors;
		const TArray<FProcMeshTangent> NoTangents;
		Flames->CreateMeshSection_LinearColor(0, OuterV, OuterT, NoNormals, NoUV, NoColors, NoTangents, false);
		Flames->CreateMeshSection_LinearColor(1, CoreV, CoreT, NoNormals, NoUV, NoColors, NoTangents, false);
		Flames->SetMaterial(0, OuterMaterial);
		Flames->SetMaterial(1, CoreMaterial);
	}

	// Sectors with fire, largest first.
	TArray<int32> Burning;
	for (int32 S = 0; S < wf::kNumSectors; ++S)
	{
		if (Count[S] > 0)
		{
			Burning.Add(S);
		}
	}
	Burning.Sort([&](int32 A, int32 B) { return Count[A] > Count[B]; });

	// Smoke: puffs rise, grow and drift downwind; each column loops every ~25 s.
	const int32 PerColumn = FMath::Max(1, Spec.PuffsPerColumn);
	int32 Used = 0;
	for (int32 K = 0; K < Burning.Num() && Used + PerColumn <= Puffs.Num(); ++K)
	{
		const int32 S = Burning[K];
		const double CX = SumX[S] / Count[S], CY = SumY[S] / Count[S];
		const float Strength = FMath::Sqrt(FMath::Min(Count[S], 60) / 60.f);
		for (int32 P = 0; P < PerColumn; ++P)
		{
			const float Phase = FMath::Frac(static_cast<float>(P) / PerColumn + static_cast<float>(NowSeconds) * 0.04f + S * 0.13f);
			const float Height = 20.f + Phase * Spec.SmokeTopM * (0.5f + 0.5f * Strength);
			const FVector Drift = Wind.BlowsTo * Height * Lean;
			const float Diameter = 2.f * (25.f + 190.f * Phase) * (0.5f + Strength);
			UStaticMeshComponent* Puff = Puffs[Used++];
			Puff->SetWorldLocation(Sim.SimToWorld(CX + Drift.X, CY + Drift.Y, Height));
			Puff->SetWorldScale3D(FVector(Diameter));
			Puff->SetVisibility(true);
		}
	}
	for (int32 K = Used; K < Puffs.Num(); ++K)
	{
		Puffs[K]->SetVisibility(false);
	}

	// Light: one flickering orange point light high above each of the largest burning sectors.
	for (int32 K = 0; K < Lights.Num(); ++K)
	{
		UPointLightComponent* L = Lights[K];
		if (K >= Burning.Num())
		{
			L->SetVisibility(false);
			continue;
		}
		const int32 S = Burning[K];
		const float Flicker = 0.85f + 0.15f * FMath::Sin(static_cast<float>(NowSeconds * 11.0 + K * 2.1));
		L->SetWorldLocation(Sim.SimToWorld(SumX[S] / Count[S], SumY[S] / Count[S], Spec.LightHeightM));
		L->SetIntensity(Spec.LightCandela * FMath::Min(1.f, Count[S] / 20.f) * Flicker);
		L->SetVisibility(true);
	}
}
