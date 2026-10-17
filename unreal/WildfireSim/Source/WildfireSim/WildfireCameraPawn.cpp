#include "WildfireCameraPawn.h"

#include "Camera/CameraComponent.h"
#include "Components/SceneComponent.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "InputCoreTypes.h"
#include "WildfireSimActor.h"

AWildfireCameraPawn::AWildfireCameraPawn()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	Camera->SetupAttachment(RootComponent);
	Camera->SetFieldOfView(60.f);
	AutoPossessPlayer = EAutoReceiveInput::Player0;
}

AWildfireSimActor* AWildfireCameraPawn::FindSim()
{
	if (Sim == nullptr)
	{
		for (TActorIterator<AWildfireSimActor> It(GetWorld()); It; ++It)
		{
			Sim = *It;
			break;
		}
	}
	return Sim;
}

void AWildfireCameraPawn::HandleControls(float DeltaSeconds)
{
	APlayerController* PC = Cast<APlayerController>(GetController());
	if (PC == nullptr)
	{
		return;
	}
	const float Pan = Distance * 0.8f * DeltaSeconds;
	const FVector Forward = FRotator(0.f, Yaw, 0.f).Vector();
	const FVector Right = FRotator(0.f, Yaw + 90.f, 0.f).Vector();
	if (PC->IsInputKeyDown(EKeys::W)) Focus += Forward * Pan;
	if (PC->IsInputKeyDown(EKeys::S)) Focus -= Forward * Pan;
	if (PC->IsInputKeyDown(EKeys::D)) Focus += Right * Pan;
	if (PC->IsInputKeyDown(EKeys::A)) Focus -= Right * Pan;
	if (PC->IsInputKeyDown(EKeys::Q)) Yaw -= 60.f * DeltaSeconds;
	if (PC->IsInputKeyDown(EKeys::E)) Yaw += 60.f * DeltaSeconds;
	if (PC->IsInputKeyDown(EKeys::R)) Pitch += 40.f * DeltaSeconds;
	if (PC->IsInputKeyDown(EKeys::F)) Pitch -= 40.f * DeltaSeconds;
	if (PC->IsInputKeyDown(EKeys::Z)) Distance *= 1.f - 1.2f * DeltaSeconds;
	if (PC->IsInputKeyDown(EKeys::X)) Distance *= 1.f + 1.2f * DeltaSeconds;
	if (PC->WasInputKeyJustPressed(EKeys::MouseScrollUp)) Distance *= 0.85f;
	if (PC->WasInputKeyJustPressed(EKeys::MouseScrollDown)) Distance *= 1.15f;
	if (PC->IsInputKeyDown(EKeys::RightMouseButton))
	{
		float DX = 0.f, DY = 0.f;
		PC->GetInputMouseDelta(DX, DY);
		Yaw += DX * 2.f;
		Pitch += DY * 2.f;
	}
	if (PC->WasInputKeyJustPressed(EKeys::T))
	{
		Pitch = -89.f;
		Yaw = 0.f;
	}
	Pitch = FMath::Clamp(Pitch, -89.f, -5.f);
	Distance = FMath::Clamp(Distance, 5000.f, 2000000.f);

	if (AWildfireSimActor* S = FindSim())
	{
		if (PC->WasInputKeyJustPressed(EKeys::SpaceBar)) S->TogglePause();
		if (PC->WasInputKeyJustPressed(EKeys::Add) || PC->WasInputKeyJustPressed(EKeys::Equals)) S->ScaleSpeed(2.f);
		if (PC->WasInputKeyJustPressed(EKeys::Subtract) || PC->WasInputKeyJustPressed(EKeys::Hyphen)) S->ScaleSpeed(0.5f);
		if (PC->WasInputKeyJustPressed(EKeys::N)) S->NextScenario();
		if (PC->WasInputKeyJustPressed(EKeys::B)) S->RestartScenario();
		if (PC->WasInputKeyJustPressed(EKeys::P)) S->TogglePolicy();
		if (PC->WasInputKeyJustPressed(EKeys::L)) S->ToggleDayNight();
	}
}

void AWildfireCameraPawn::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!bFocusSet)
	{
		if (AWildfireSimActor* S = FindSim())
		{
			if (S->GetHudData().bReady)
			{
				Focus = S->GetMapCenterWorld();
				Distance = S->GetMapSizeWorld() * 1.1f;
				bFocusSet = true;
			}
		}
	}
	HandleControls(DeltaSeconds);
	const FRotator View(Pitch, Yaw, 0.f);
	SetActorLocationAndRotation(Focus - View.Vector() * Distance, View);
}
