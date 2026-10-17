#include "WildfireUnitVisual.h"

#include "Components/StaticMeshComponent.h"
#include "WildfireCoreModule.h"
#include "WildfireShapeLibrary.h"
#include "WildfireSimActor.h"
#include "WildfireVisualCatalog.h"

namespace
{
constexpr double kCmPerM = 100.0;

// Spin about one of the object's axes, as a rotation rate in degrees per second.
FRotator AxisSpin(EAxis::Type Axis, float Rpm)
{
	const float DegPerSecond = Rpm * 6.f;  // 1 rpm = 360° / 60 s
	switch (Axis)
	{
	case EAxis::X: return FRotator(0.f, 0.f, DegPerSecond);
	case EAxis::Y: return FRotator(DegPerSecond, 0.f, 0.f);
	case EAxis::Z: return FRotator(0.f, DegPerSecond, 0.f);
	default: return FRotator::ZeroRotator;
	}
}
}  // namespace

UWildfireUnitVisual* UWildfireUnitVisual::Create(AWildfireSimActor* Owner, USceneComponent* Parent, wf::UnitType Type,
                                                 const FWildfireVisualCatalog& Catalog, UWildfireShapeLibrary* Shapes, bool bTrueSize)
{
	const FString Key = UTF8_TO_TCHAR(wf::kUnitTypeNames[static_cast<size_t>(Type)]);
	const FWildfireUnitSpec* Spec = Catalog.Units.Find(Key);
	if (Spec == nullptr)
	{
		UE_LOG(LogWildfire, Error, TEXT("Visual catalog has no entry for unit type '%s'"), *Key);
		return nullptr;
	}
	// The one place that maps a simulated unit type to its visual class.
	UWildfireUnitVisual* Visual = nullptr;
	switch (Type)
	{
	case wf::UnitType::Heli: Visual = NewObject<UWildfireHelicopterVisual>(Owner); break;
	case wf::UnitType::Crew: Visual = NewObject<UWildfireEngineVisual>(Owner); break;
	case wf::UnitType::Drone: Visual = NewObject<UWildfireDroneVisual>(Owner); break;
	}
	if (Visual == nullptr)
	{
		return nullptr;
	}
	Visual->SetupAttachment(Parent);
	Visual->RegisterComponent();
	Visual->Build(*Spec, Catalog, Shapes, bTrueSize);
	return Visual;
}

void UWildfireUnitVisual::Build(const FWildfireUnitSpec& Spec, const FWildfireVisualCatalog& Catalog, UWildfireShapeLibrary* Shapes, bool bTrueSize)
{
	LengthM = Spec.LengthM;
	HeightAboveGroundM = Spec.HeightAboveGroundM;
	CruisePitchDeg = Spec.CruisePitchDeg;
	Scale = bTrueSize ? 1.f : Spec.DisplayLengthM / Spec.LengthM;
	SetWorldScale3D(FVector(Scale));  // the whole model is scaled once; parts stay in true metres

	const FWildfireObjectSpec* Object = Catalog.FindObject(Spec.Object);
	if (Object == nullptr)
	{
		return;  // the catalog loader already rejected unknown objects
	}
	// A hub per group (rotor, bucket): its parts are attached to it, so turning the hub turns them together.
	TMap<FName, USceneComponent*> Hubs;
	for (const FWildfireGroupSpec& G : Object->Groups)
	{
		USceneComponent* Hub = NewObject<USceneComponent>(GetOwner());
		Hub->SetupAttachment(this);
		Hub->SetRelativeLocation(G.PivotM * kCmPerM);
		Hub->RegisterComponent();
		Hubs.Add(G.Name, Hub);
		Pieces.Add(Hub);
		if (G.SpinAxis != EAxis::None && G.SpinRpm != 0.f)
		{
			Spinners.Add(Hub);
			SpinRate.Add(AxisSpin(G.SpinAxis, G.SpinRpm));
		}
	}
	for (const FWildfirePartSpec& P : Object->Parts)
	{
		UStaticMeshComponent* Part = NewObject<UStaticMeshComponent>(GetOwner());
		Part->SetStaticMesh(Shapes->Mesh(Catalog, P));
		USceneComponent* const* Hub = Hubs.Find(P.Group);
		Part->SetupAttachment(Hub != nullptr ? *Hub : this);
		Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Part->SetRelativeLocation(P.CenterM * kCmPerM);
		Part->SetRelativeRotation(P.Rotation);
		Part->SetRelativeScale3D(P.SizeM);  // the engine's basic shapes are 1 m across and centred
		if (UMaterialInterface* Paint = Shapes->Paint(P))
		{
			Part->SetMaterial(0, Paint);
		}
		Part->RegisterComponent();
		Pieces.Add(Part);
	}
}

const AWildfireSimActor* UWildfireUnitVisual::Sim() const { return Cast<AWildfireSimActor>(GetOwner()); }

FRotator UWildfireUnitVisual::Attitude(double XMeters, double YMeters, float InYawDeg, bool bMoving) const
{
	return FRotator(bMoving ? CruisePitchDeg : 0.f, InYawDeg, 0.f);
}

void UWildfireUnitVisual::Apply(const wf::UnitSnapshot& A, const wf::UnitSnapshot& B, float Alpha, float DeltaSeconds, bool bShow, bool bAnimate)
{
	const double X = FMath::Lerp(A.x, B.x, static_cast<double>(Alpha));
	const double Y = FMath::Lerp(A.y, B.y, static_cast<double>(Alpha));
	// Face the direction of travel (kept when the unit stops).
	const double DX = B.x - A.x, DY = B.y - A.y;
	const bool bMoving = DX * DX + DY * DY > 1.0;
	if (bMoving)
	{
		YawDeg = FMath::RadiansToDegrees(static_cast<float>(FMath::Atan2(DY, DX)));
	}
	SetVisibility(bShow, true);
	if (const AWildfireSimActor* S = Sim())
	{
		SetWorldLocationAndRotation(S->SimToWorld(X, Y, HeightAboveGroundM), Attitude(X, Y, YawDeg, bMoving));
	}
	if (bAnimate && IsPowered(A, bMoving))
	{
		for (int32 K = 0; K < Spinners.Num(); ++K)
		{
			Spinners[K]->AddLocalRotation(SpinRate[K] * DeltaSeconds);
		}
	}
}

void UWildfireUnitVisual::DestroyVisual()
{
	for (USceneComponent* Piece : Pieces)
	{
		if (Piece != nullptr)
		{
			Piece->DestroyComponent();
		}
	}
	Pieces.Reset();
	Spinners.Reset();
	SpinRate.Reset();
	DestroyComponent();
}

// ---------------------------------------------------------------- per-type behaviour
bool UWildfireHelicopterVisual::IsPowered(const wf::UnitSnapshot& S, bool bMoving) const
{
	// Parked at the base (idle, not moving) or grounded at night: rotors stop.
	return S.status != wf::UnitStatus::Grounded && (bMoving || S.status != wf::UnitStatus::Idle);
}

bool UWildfireDroneVisual::IsPowered(const wf::UnitSnapshot& S, bool bMoving) const { return S.status != wf::UnitStatus::Grounded; }

FRotator UWildfireEngineVisual::Attitude(double XMeters, double YMeters, float InYawDeg, bool bMoving) const
{
	// Tilt the body with the drawn ground: compare the terrain height under the front and back wheels (pitch) and
	// under the left and right sides (roll). Uses the drawn length so the enlarged model does not sink into slopes.
	const AWildfireSimActor* S = Sim();
	if (S == nullptr)
	{
		return FRotator(0.f, InYawDeg, 0.f);
	}
	const double Yaw = FMath::DegreesToRadians(static_cast<double>(InYawDeg));
	const double HalfL = 0.4 * DrawnLengthM(), HalfW = 0.15 * DrawnLengthM();
	const double FX = FMath::Cos(Yaw), FY = FMath::Sin(Yaw);  // forward in map metres (x east, y south)
	const double RX = -FY, RY = FX;  // right
	auto Z = [&](double DX, double DY) { return S->SimToWorld(XMeters + DX, YMeters + DY, 0.0).Z / kCmPerM; };
	const double Pitch = FMath::RadiansToDegrees(FMath::Atan2(Z(HalfL * FX, HalfL * FY) - Z(-HalfL * FX, -HalfL * FY), 2.0 * HalfL));
	const double Roll = -FMath::RadiansToDegrees(FMath::Atan2(Z(HalfW * RX, HalfW * RY) - Z(-HalfW * RX, -HalfW * RY), 2.0 * HalfW));
	return FRotator(static_cast<float>(Pitch), InYawDeg, static_cast<float>(Roll));
}
