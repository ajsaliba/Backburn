#include "WildfireUnitActor.h"

#include "Components/StaticMeshComponent.h"
#include "Components/TextRenderComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "WildfireSimSubsystem.h"
#include "WildfireViewFrame.h"

namespace
{
	constexpr float CruiseM = 160.f;       // transit altitude above ground
	constexpr float WorkM = 35.f;          // bucket work altitude (drop / dip)
	constexpr float CableM = 25.f;         // Bambi bucket long line
	constexpr float DroneM = 80.f;
	constexpr float DropSeconds = 2.5f;    // on-screen length of a drop
	constexpr float SpraySeconds = 1.2f;

	UStaticMeshComponent* MakeMesh(AActor* Owner, USceneComponent* Parent, const TCHAR* Name)
	{
		UStaticMeshComponent* C = Owner->CreateDefaultSubobject<UStaticMeshComponent>(Name);
		C->SetupAttachment(Parent);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetMobility(EComponentMobility::Movable);
		return C;
	}
}

AWildfireUnitActor::AWildfireUnitActor()
{
	PrimaryActorTick.bCanEverTick = true;
	Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	SetRootComponent(Root);
	Body = MakeMesh(this, Root, TEXT("Body"));
	Rotor = MakeMesh(this, Body, TEXT("Rotor"));
	Cable = MakeMesh(this, Root, TEXT("Cable"));
	Bucket = MakeMesh(this, Root, TEXT("Bucket"));
	Curtain = MakeMesh(this, Root, TEXT("Curtain"));
	Spray = MakeMesh(this, Root, TEXT("Spray"));
	Curtain->SetCastShadow(false);
	Spray->SetCastShadow(false);
	Label = CreateDefaultSubobject<UTextRenderComponent>(TEXT("Label"));
	Label->SetupAttachment(Root);
	Label->SetHorizontalAlignment(EHTA_Center);
	Label->SetVerticalAlignment(EVRTA_TextBottom);
	Label->SetWorldSize(500.f);
	Label->SetCastShadow(false);
}

void AWildfireUnitActor::Init(int32 InSlot, EUnitType InType, const FString& InId, const FWildfireUnitMeshes& Meshes, const FWildfireViewFrame* InFrame)
{
	Slot = InSlot;
	Type = InType;
	Id = InId;
	Frame = InFrame;
	Label->SetText(FText::FromString(Id));

	switch (Type)
	{
	case EUnitType::Heli:
		Body->SetStaticMesh(Meshes.Helicopter);
		Rotor->SetStaticMesh(Meshes.MainRotor);
		Rotor->SetRelativeLocation(FVector(30, 0, 425));
		Cable->SetStaticMesh(Meshes.Cable);
		Bucket->SetStaticMesh(Meshes.Bucket);
		break;
	case EUnitType::Crew:
		Body->SetStaticMesh(Meshes.Truck);
		Rotor->SetVisibility(false);
		Cable->SetVisibility(false);
		Bucket->SetVisibility(false);
		break;
	case EUnitType::Drone:
		Body->SetStaticMesh(Meshes.Drone);
		Rotor->SetVisibility(false);
		Cable->SetVisibility(false);
		Bucket->SetVisibility(false);
		break;
	}
	Curtain->SetStaticMesh(Meshes.Curtain);
	Spray->SetStaticMesh(Meshes.Cable);
	if (Meshes.WaterMaterial)
	{
		WaterMid = UMaterialInstanceDynamic::Create(Meshes.WaterMaterial, this);
		Curtain->SetMaterial(0, WaterMid);
		Spray->SetMaterial(0, WaterMid);
	}
	Curtain->SetVisibility(false);
	Spray->SetVisibility(false);
}

void AWildfireUnitActor::PlayDrop(const FVector& Landing)
{
	DropTime = 0.f;
	DropTarget = Landing;
}

void AWildfireUnitActor::PlaySpray(const FVector& Target)
{
	SprayTime = 0.f;
	SprayTarget = Target;
}

void AWildfireUnitActor::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const UWildfireSimSubsystem* SimSub = GetWorld()->GetSubsystem<UWildfireSimSubsystem>();
	if (!SimSub || !SimSub->HasEpisode() || !Frame || !Frame->IsValid())
	{
		return;
	}
	const FWildfireSimulation& Sim = *SimSub->GetSimulation();
	if (!Sim.GetUnits().IsValidIndex(Slot))
	{
		return;
	}
	const FWildfireUnit& U = *Sim.GetUnits()[Slot];
	const FVector2D Pos = SimSub->UnitPositionM(Slot);

	// Heading follows the motion (smoothed), banking into turns for aircraft.
	const FVector2D Delta = Pos - LastPos;
	float TargetYaw = Yaw;
	if (Delta.SizeSquared() > 0.25f)
	{
		TargetYaw = FMath::RadiansToDegrees(FMath::Atan2(Delta.Y, Delta.X)); // world yaw: 0 = +X (east), 90 = +Y (south)
	}
	const float YawStep = FMath::FindDeltaAngleDegrees(Yaw, TargetYaw);
	Yaw += FMath::Clamp(YawStep, -90.f * DeltaSeconds, 90.f * DeltaSeconds);
	Bank = FMath::FInterpTo(Bank, FMath::Clamp(YawStep * 0.6f, -25.f, 25.f), DeltaSeconds, 2.f);
	const float Speed = Delta.Size() / FMath::Max(DeltaSeconds, 1e-3f);
	LastPos = Pos;

	FLinearColor LabelColor = FLinearColor::White;
	switch (Type)
	{
	case EUnitType::Heli:
	{
		const float Wanted = !U.bAirborne ? 0.f : (U.Status == EUnitStatus::Working || U.Status == EUnitStatus::Refilling) ? WorkM : CruiseM;
		Altitude = FMath::FInterpTo(Altitude, Wanted, DeltaSeconds, 1.2f);
		const FVector Location = Frame->ToWorld(Pos, Altitude);
		SetActorLocationAndRotation(Location, FRotator(-FMath::Clamp(Speed * 0.002f, 0.f, 8.f), Yaw, U.bAirborne ? Bank : 0.f));
		const bool bRotorTurning = U.bAirborne || (U.Status == EUnitStatus::Idle && U.TurnoutLeft > 0.f); // also during start-up
		RotorAngle += (bRotorTurning ? 1440.f : 0.f) * DeltaSeconds;
		Rotor->SetRelativeRotation(FRotator(0, RotorAngle, 0));
		// The bucket hangs on its long line while airborne and is empty-light when it has no water.
		const bool bLine = U.bAirborne && Altitude > 8.f;
		Cable->SetVisibility(bLine);
		Bucket->SetVisibility(bLine);
		const float Line = FMath::Min(CableM, FMath::Max(0.f, Altitude - 2.f));
		Cable->SetWorldLocationAndRotation(Location, FRotator::ZeroRotator);
		Cable->SetWorldScale3D(FVector(1, 1, Line));
		Bucket->SetWorldLocationAndRotation(Location - FVector(0, 0, Line * 100.f), FRotator(0, Yaw, 0));
		LabelColor = U.Status == EUnitStatus::Grounded ? FLinearColor(0.6f, 0.6f, 0.7f) : FLinearColor(0.55f, 0.85f, 1.f);
		break;
	}
	case EUnitType::Crew:
	{
		// Follow the terrain: pitch from the ground slope along the heading.
		const FVector2D Dir(FMath::Cos(FMath::DegreesToRadians(Yaw)), FMath::Sin(FMath::DegreesToRadians(Yaw)));
		const float Front = Frame->SurfaceZ(Pos + Dir * 3.f);
		const float Back = Frame->SurfaceZ(Pos - Dir * 3.f);
		const float Pitch = FMath::RadiansToDegrees(FMath::Atan2(Front - Back, 600.f));
		SetActorLocationAndRotation(Frame->ToWorld(Pos, 0.f), FRotator(Pitch, Yaw, 0));
		LabelColor = U.Status == EUnitStatus::Grounded ? FLinearColor(1.f, 0.15f, 0.1f) : FLinearColor(1.f, 0.75f, 0.3f);
		break;
	}
	case EUnitType::Drone:
	{
		const bool bFlying = U.Status == EUnitStatus::Traveling || U.Status == EUnitStatus::Working;
		Altitude = FMath::FInterpTo(Altitude, bFlying ? DroneM : 0.f, DeltaSeconds, 1.5f);
		SetActorLocationAndRotation(Frame->ToWorld(Pos, Altitude), FRotator(0, Yaw, 0));
		LabelColor = FLinearColor(0.75f, 1.f, 0.6f);
		break;
	}
	}

	// Falling water: a curtain from the bucket to the ground that shrinks as it empties.
	if (DropTime >= 0.f)
	{
		DropTime += DeltaSeconds;
		const float A = DropTime / DropSeconds;
		if (A >= 1.f)
		{
			DropTime = -1.f;
			Curtain->SetVisibility(false);
		}
		else
		{
			const FVector Top = Bucket->GetComponentLocation() - FVector(0, 0, 120);
			const float Fall = FMath::Max(100.f, Top.Z - DropTarget.Z);
			Curtain->SetVisibility(true);
			Curtain->SetWorldLocationAndRotation(FVector(DropTarget.X, DropTarget.Y, Top.Z), FRotator::ZeroRotator);
			Curtain->SetWorldScale3D(FVector(0.4f + 0.8f * A, 0.4f + 0.8f * A, Fall));
			if (WaterMid)
			{
				WaterMid->SetScalarParameterValue(TEXT("Opacity"), 0.65f * (1.f - A));
			}
		}
	}

	// Hose stream: a thin line from the truck to the target cell.
	if (SprayTime >= 0.f)
	{
		SprayTime += DeltaSeconds;
		if (SprayTime >= SpraySeconds)
		{
			SprayTime = -1.f;
			Spray->SetVisibility(false);
		}
		else
		{
			const FVector From = GetActorLocation() + FVector(0, 0, 250);
			const FVector To = SprayTarget + FVector(0, 0, 100);
			const FVector Dir = To - From;
			Spray->SetVisibility(true);
			// The cable mesh hangs along -Z: point -Z at the target and stretch it.
			Spray->SetWorldLocationAndRotation(From, FRotationMatrix::MakeFromZ(-Dir).Rotator());
			Spray->SetWorldScale3D(FVector(4.f, 4.f, Dir.Size() / 100.f));
			if (WaterMid)
			{
				WaterMid->SetScalarParameterValue(TEXT("Opacity"), 0.8f);
			}
		}
	}

	// Label: face the camera, readable at any zoom.
	FString Text = Id;
	if (!U.bAvailable && Type == EUnitType::Crew)
	{
		Text += TEXT("  CAUGHT");
	}
	Label->SetText(FText::FromString(Text));
	Label->SetTextRenderColor(LabelColor.ToFColor(true));
	if (APlayerController* PC = UGameplayStatics::GetPlayerController(this, 0))
	{
		FVector CamLoc;
		FRotator CamRot;
		PC->GetPlayerViewPoint(CamLoc, CamRot);
		const FVector LabelLoc = GetActorLocation() + FVector(0, 0, Type == EUnitType::Heli ? 700.f : 600.f);
		const float Distance = FVector::Distance(CamLoc, LabelLoc);
		Label->SetWorldLocation(LabelLoc);
		Label->SetWorldRotation((CamLoc - LabelLoc).Rotation());
		Label->SetWorldSize(FMath::Clamp(Distance * 0.018f, 250.f, 6000.f));
	}
}
