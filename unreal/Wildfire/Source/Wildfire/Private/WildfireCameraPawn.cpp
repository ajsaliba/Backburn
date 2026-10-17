#include "WildfireCameraPawn.h"

#include "Camera/CameraComponent.h"
#include "EngineUtils.h"
#include "EnhancedInputComponent.h"
#include "EnhancedInputSubsystems.h"
#include "Engine/LocalPlayer.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/SpringArmComponent.h"
#include "InputAction.h"
#include "InputMappingContext.h"
#include "InputModifiers.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "WildfireSkyComponent.h"
#include "WildfireVisualSettings.h"
#include "WildfireWorld.h"

namespace
{
	UInputAction* MakeAction(UObject* Outer, const TCHAR* Name, EInputActionValueType Type)
	{
		UInputAction* A = NewObject<UInputAction>(Outer, Name);
		A->ValueType = Type;
		return A;
	}

	/** Map a key to a 2D action as one signed axis: X or Y (swizzled), optionally negated. */
	void MapAxis(UInputMappingContext* Ctx, UInputAction* Action, FKey Key, bool bY, bool bNegate)
	{
		FEnhancedActionKeyMapping& M = Ctx->MapKey(Action, Key);
		if (bY)
		{
			UInputModifierSwizzleAxis* Swizzle = NewObject<UInputModifierSwizzleAxis>(Ctx);
			Swizzle->Order = EInputAxisSwizzle::YXZ;
			M.Modifiers.Add(Swizzle);
		}
		if (bNegate)
		{
			M.Modifiers.Add(NewObject<UInputModifierNegate>(Ctx));
		}
	}
}

AWildfireCameraPawn::AWildfireCameraPawn()
{
	PrimaryActorTick.bCanEverTick = true;
	Pivot = CreateDefaultSubobject<USceneComponent>(TEXT("Pivot"));
	SetRootComponent(Pivot);
	Arm = CreateDefaultSubobject<USpringArmComponent>(TEXT("Arm"));
	Arm->SetupAttachment(Pivot);
	Arm->bDoCollisionTest = false;
	Arm->bUsePawnControlRotation = false;
	Arm->bEnableCameraLag = true;
	Arm->CameraLagSpeed = 8.f;
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(Arm);
	Camera->SetFieldOfView(55.f);
	// A command view must be sharp everywhere: no depth-of-field blur (focal distance 0 disables it).
	Camera->PostProcessSettings.bOverride_DepthOfFieldFocalDistance = true;
	Camera->PostProcessSettings.DepthOfFieldFocalDistance = 0.f;
	// ...and no motion blur: following a helicopter at fast playback smeared the whole ground.
	Camera->PostProcessSettings.bOverride_MotionBlurAmount = true;
	Camera->PostProcessSettings.MotionBlurAmount = 0.f;
}

void AWildfireCameraPawn::BeginPlay()
{
	Super::BeginPlay();
	// Auto-exposure range set here, on the camera, so a post-process volume in the level cannot clamp
	// it: the template's limits left the moonlit night view pitch black. With the extended luminance
	// range (DefaultEngine.ini) these values are EV100.
	const UWildfireVisualSettings* V = UWildfireVisualSettings::Get();
	FPostProcessSettings& PP = Camera->PostProcessSettings;
	PP.bOverride_AutoExposureMethod = true;
	PP.AutoExposureMethod = EAutoExposureMethod::AEM_Histogram;
	PP.bOverride_AutoExposureMinBrightness = true;
	PP.AutoExposureMinBrightness = V->ExposureMinEV100;
	PP.bOverride_AutoExposureMaxBrightness = true;
	PP.AutoExposureMaxBrightness = V->ExposureMaxEV100;
	PP.bOverride_AutoExposureBias = true;
	PP.AutoExposureBias = 0.f;
	if (AWildfireWorld* W = FindWorldActor())
	{
		W->OnViewRebuilt.AddUObject(this, &AWildfireCameraPawn::OnViewRebuilt);
		OnViewRebuilt();
	}
}

AWildfireWorld* AWildfireCameraPawn::FindWorldActor()
{
	if (!WorldActor.IsValid())
	{
		for (TActorIterator<AWildfireWorld> It(GetWorld()); It; ++It)
		{
			WorldActor = *It;
			break;
		}
	}
	return WorldActor.Get();
}

void AWildfireCameraPawn::OnViewRebuilt()
{
	if (AWildfireWorld* W = FindWorldActor())
	{
		float Distance = 2600.f;
		FParse::Value(FCommandLine::Get(), TEXT("WildfireCamDist="), Distance);
		FollowSlot = -1;
		FocusOn(W->FireCenter(), Distance);
		DistanceM = Distance; // start framed, no zoom-in animation
		SetActorLocation(PivotTarget);
		int32 Follow = 0; // -WildfireFollow=1..6: start following a unit slot
		if (FParse::Value(FCommandLine::Get(), TEXT("WildfireFollow="), Follow) && Follow >= 1)
		{
			FollowSlot = Follow - 1;
		}
	}
}

void AWildfireCameraPawn::FocusOn(const FVector& Target, float InDistanceM)
{
	PivotTarget = Target;
	TargetDistanceM = InDistanceM;
}

void AWildfireCameraPawn::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	UEnhancedInputComponent* Input = Cast<UEnhancedInputComponent>(PlayerInputComponent);
	if (!Input)
	{
		return;
	}

	Mapping = NewObject<UInputMappingContext>(this, TEXT("IMC_Camera"));
	UInputAction* Move = MakeAction(this, TEXT("IA_CameraMove"), EInputActionValueType::Axis2D);
	UInputAction* Zoom = MakeAction(this, TEXT("IA_CameraZoom"), EInputActionValueType::Axis1D);
	UInputAction* Rotate = MakeAction(this, TEXT("IA_CameraRotate"), EInputActionValueType::Axis1D);
	UInputAction* Orbit = MakeAction(this, TEXT("IA_CameraOrbit"), EInputActionValueType::Boolean);
	UInputAction* Pan = MakeAction(this, TEXT("IA_CameraPan"), EInputActionValueType::Boolean);
	UInputAction* Focus = MakeAction(this, TEXT("IA_CameraFocusFire"), EInputActionValueType::Boolean);
	UInputAction* Stop = MakeAction(this, TEXT("IA_CameraStopFollow"), EInputActionValueType::Boolean);
	Actions = {Move, Zoom, Rotate, Orbit, Pan, Focus, Stop};

	MapAxis(Mapping, Move, EKeys::W, true, false);
	MapAxis(Mapping, Move, EKeys::S, true, true);
	MapAxis(Mapping, Move, EKeys::D, false, false);
	MapAxis(Mapping, Move, EKeys::A, false, true);
	MapAxis(Mapping, Move, EKeys::Up, true, false);
	MapAxis(Mapping, Move, EKeys::Down, true, true);
	MapAxis(Mapping, Move, EKeys::Right, false, false);
	MapAxis(Mapping, Move, EKeys::Left, false, true);
	Mapping->MapKey(Zoom, EKeys::MouseWheelAxis);
	Mapping->MapKey(Rotate, EKeys::E);
	Mapping->MapKey(Rotate, EKeys::Q).Modifiers.Add(NewObject<UInputModifierNegate>(Mapping));
	Mapping->MapKey(Orbit, EKeys::RightMouseButton);
	Mapping->MapKey(Pan, EKeys::MiddleMouseButton);
	Mapping->MapKey(Focus, EKeys::F);
	Mapping->MapKey(Stop, EKeys::Escape);

	Input->BindAction(Move, ETriggerEvent::Triggered, this, &AWildfireCameraPawn::OnMove);
	Input->BindAction(Zoom, ETriggerEvent::Triggered, this, &AWildfireCameraPawn::OnZoom);
	Input->BindAction(Rotate, ETriggerEvent::Triggered, this, &AWildfireCameraPawn::OnRotate);
	Input->BindAction(Orbit, ETriggerEvent::Started, this, &AWildfireCameraPawn::OnOrbitPressed);
	Input->BindAction(Orbit, ETriggerEvent::Completed, this, &AWildfireCameraPawn::OnOrbitReleased);
	Input->BindAction(Pan, ETriggerEvent::Started, this, &AWildfireCameraPawn::OnPanPressed);
	Input->BindAction(Pan, ETriggerEvent::Completed, this, &AWildfireCameraPawn::OnPanReleased);
	Input->BindAction(Focus, ETriggerEvent::Started, this, &AWildfireCameraPawn::OnFocusFire);
	Input->BindAction(Stop, ETriggerEvent::Started, this, &AWildfireCameraPawn::OnStopFollow);

	// Number keys follow unit slots 1..6.
	const FKey Numbers[6] = {EKeys::One, EKeys::Two, EKeys::Three, EKeys::Four, EKeys::Five, EKeys::Six};
	for (int32 Slot = 0; Slot < 6; ++Slot)
	{
		UInputAction* FollowAction = MakeAction(this, *FString::Printf(TEXT("IA_CameraFollow%d"), Slot + 1), EInputActionValueType::Boolean);
		Actions.Add(FollowAction);
		Mapping->MapKey(FollowAction, Numbers[Slot]);
		Input->BindAction(FollowAction, ETriggerEvent::Started, this, &AWildfireCameraPawn::OnFollow, Slot);
	}

	if (APlayerController* PC = Cast<APlayerController>(GetController()))
	{
		if (UEnhancedInputLocalPlayerSubsystem* Sub = ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(PC->GetLocalPlayer()))
		{
			Sub->AddMappingContext(Mapping, 0);
		}
	}
}

void AWildfireCameraPawn::OnMove(const FInputActionValue& Value)
{
	const FVector2D V = Value.Get<FVector2D>();
	const FRotator Heading(0, Yaw, 0);
	const float Speed = DistanceM * 0.9f * 100.f; // cm/s, faster when zoomed out
	const float Dt = GetWorld()->GetDeltaSeconds();
	PivotTarget += (Heading.Vector() * V.Y + FRotationMatrix(Heading).GetScaledAxis(EAxis::Y) * V.X) * Speed * Dt;
	FollowSlot = -1;
}

void AWildfireCameraPawn::OnZoom(const FInputActionValue& Value)
{
	TargetDistanceM = FMath::Clamp(TargetDistanceM * (1.f - 0.12f * Value.Get<float>()), 40.f, 20000.f);
}

void AWildfireCameraPawn::OnRotate(const FInputActionValue& Value)
{
	Yaw += Value.Get<float>() * 70.f * GetWorld()->GetDeltaSeconds();
}

void AWildfireCameraPawn::DragBy(const FVector2D& V)
{
	if (bOrbiting)
	{
		Yaw += V.X * 0.25f;
		Pitch = FMath::Clamp(Pitch - V.Y * 0.25f, -89.f, -5.f);
	}
	else if (bPanning)
	{
		// Grab-the-map panning: the ground follows the cursor. Scale grows with the zoom.
		const FRotator Heading(0, Yaw, 0);
		const float Scale = DistanceM * 0.12f;
		PivotTarget -= (FRotationMatrix(Heading).GetScaledAxis(EAxis::Y) * V.X - Heading.Vector() * V.Y) * Scale;
		FollowSlot = -1;
	}
}

void AWildfireCameraPawn::OnFocusFire()
{
	if (AWildfireWorld* W = FindWorldActor())
	{
		FollowSlot = -1;
		FocusOn(W->FireCenter(), FMath::Min(TargetDistanceM, 3000.f));
	}
}

void AWildfireCameraPawn::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	// Orbit / pan from the cursor movement while the button is held (works with a visible cursor).
	if (APlayerController* PC = Cast<APlayerController>(GetController()))
	{
		float X = 0.f, Y = 0.f;
		if (PC->GetMousePosition(X, Y))
		{
			const FVector2D Mouse(X, Y);
			if ((bOrbiting || bPanning) && bHadMouse)
			{
				DragBy(Mouse - LastMouse);
			}
			LastMouse = Mouse;
			bHadMouse = true;
		}
	}
	AWildfireWorld* W = FindWorldActor();
	if (W && W->GetSky())
	{
		// Night reads as night (darker than day) while auto-exposure keeps the ground visible.
		Camera->PostProcessSettings.AutoExposureBias = FMath::Lerp(UWildfireVisualSettings::Get()->NightExposureBias, 0.f, W->GetSky()->Daylight());
	}
	if (W && FollowSlot >= 0)
	{
		PivotTarget = W->UnitLocation(FollowSlot);
		TargetDistanceM = FMath::Min(TargetDistanceM, 400.f);
	}
	// Keep the pivot on the ground (or on the followed unit).
	if (W && W->Frame().IsValid() && FollowSlot < 0)
	{
		PivotTarget.Z = W->Frame().SurfaceZ(FWildfireViewFrame::ToSimM(PivotTarget));
	}
	// Free camera eases to its target; a followed unit is locked on (aircraft cover ~2 km per real
	// second at fast playback, any easing or arm lag would leave them out of frame).
	const bool bFollowing = FollowSlot >= 0;
	Arm->bEnableCameraLag = !bFollowing;
	SetActorLocation(bFollowing ? PivotTarget : FMath::VInterpTo(GetActorLocation(), PivotTarget, DeltaSeconds, 6.f));
	DistanceM = FMath::FInterpTo(DistanceM, TargetDistanceM, DeltaSeconds, 6.f);
	Arm->TargetArmLength = DistanceM * 100.f;
	Arm->SetWorldRotation(FRotator(Pitch, Yaw, 0));
}
