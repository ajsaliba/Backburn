#include "WildfirePlayerController.h"

#include "EngineUtils.h"
#include "EnhancedInputComponent.h"
#include "EnhancedInputSubsystems.h"
#include "Engine/LocalPlayer.h"
#include "InputAction.h"
#include "InputMappingContext.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Wildfire.h"
#include "WildfireSimSubsystem.h"

namespace
{
	const float Speeds[] = {0.5f, 1.f, 2.f, 5.f, 10.f, 20.f, 60.f};

	const EWildfireCommander CommanderCycle[] = {
		EWildfireCommander::NearestFlames, EWildfireCommander::HeadFireFirst, EWildfireCommander::ProtectAssets,
		EWildfireCommander::DoNothing, EWildfireCommander::Random, EWildfireCommander::External};
}

AWildfirePlayerController::AWildfirePlayerController()
{
	bShowMouseCursor = true;
	bEnableClickEvents = true;
	DefaultMouseCursor = EMouseCursor::Crosshairs;
}

void AWildfirePlayerController::BeginPlay()
{
	Super::BeginPlay();
	FInputModeGameAndUI Mode;
	Mode.SetHideCursorDuringCapture(false);
	Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	SetInputMode(Mode);
	bShowHelp = !FParse::Param(FCommandLine::Get(), TEXT("WildfireNoHelp"));
}

AWildfireWorld* AWildfirePlayerController::GetWorldActor()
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

UWildfireSimSubsystem* AWildfirePlayerController::GetSim() const
{
	return GetWorld() ? GetWorld()->GetSubsystem<UWildfireSimSubsystem>() : nullptr;
}

void AWildfirePlayerController::SetupInputComponent()
{
	Super::SetupInputComponent();
	UEnhancedInputComponent* Input = Cast<UEnhancedInputComponent>(InputComponent);
	if (!Input)
	{
		UE_LOG(LogWildfire, Error, TEXT("Enhanced Input is not the default input component"));
		return;
	}
	Mapping = NewObject<UInputMappingContext>(this, TEXT("IMC_Simulation"));

	// One digital action per command, mapped to its key(s) and bound to a method.
	auto Bind = [&](const TCHAR* Name, TArray<FKey> Keys, void (AWildfirePlayerController::*Method)())
	{
		UInputAction* A = NewObject<UInputAction>(this, Name);
		A->ValueType = EInputActionValueType::Boolean;
		for (const FKey& K : Keys)
		{
			Mapping->MapKey(A, K);
		}
		Input->BindAction(A, ETriggerEvent::Started, this, Method);
		Actions.Add(A);
	};
	Bind(TEXT("IA_Pause"), {EKeys::SpaceBar}, &AWildfirePlayerController::TogglePause);
	Bind(TEXT("IA_Faster"), {EKeys::Equals, EKeys::Add}, &AWildfirePlayerController::Faster);
	Bind(TEXT("IA_Slower"), {EKeys::Hyphen, EKeys::Subtract}, &AWildfirePlayerController::Slower);
	Bind(TEXT("IA_Step"), {EKeys::N}, &AWildfirePlayerController::StepDecision);
	Bind(TEXT("IA_Restart"), {EKeys::R}, &AWildfirePlayerController::RestartNewSeed);
	Bind(TEXT("IA_Commander"), {EKeys::C}, &AWildfirePlayerController::NextCommander);
	Bind(TEXT("IA_Threat"), {EKeys::T}, &AWildfirePlayerController::ToggleThreat);
	Bind(TEXT("IA_Sectors"), {EKeys::G}, &AWildfirePlayerController::ToggleSectors);
	Bind(TEXT("IA_WindShift"), {EKeys::X}, &AWildfirePlayerController::ShiftWind);
	Bind(TEXT("IA_Save"), {EKeys::P}, &AWildfirePlayerController::SaveEpisode);
	Bind(TEXT("IA_Help"), {EKeys::H}, &AWildfirePlayerController::ToggleHelp);
	Bind(TEXT("IA_Click"), {EKeys::LeftMouseButton}, &AWildfirePlayerController::OnClick);

	if (UEnhancedInputLocalPlayerSubsystem* Sub = ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(GetLocalPlayer()))
	{
		Sub->AddMappingContext(Mapping, 1);
	}
}

void AWildfirePlayerController::PlayerTick(float DeltaTime)
{
	Super::PlayerTick(DeltaTime);
	HoverInfo = FWildfireHoverInfo();
	FHitResult Hit;
	if (AWildfireWorld* W = GetWorldActor(); W && GetHitResultUnderCursor(ECC_Visibility, false, Hit))
	{
		HoverInfo = W->Describe(Hit.Location);
	}
}

void AWildfirePlayerController::OnClick()
{
	if (!IsInputKeyDown(EKeys::LeftControl) && !IsInputKeyDown(EKeys::RightControl))
	{
		return;
	}
	if (UWildfireSimSubsystem* Sim = GetSim(); Sim && HoverInfo.bValid)
	{
		const bool bLit = Sim->IgniteCell(HoverInfo.Row, HoverInfo.Col);
		UE_LOG(LogWildfire, Log, TEXT("Ignite cell %d,%d: %s"), HoverInfo.Row, HoverInfo.Col, bLit ? TEXT("burning") : TEXT("cannot burn"));
	}
}

void AWildfirePlayerController::TogglePause()
{
	if (UWildfireSimSubsystem* Sim = GetSim())
	{
		Sim->SetPaused(!Sim->IsPaused());
	}
}

void AWildfirePlayerController::Faster()
{
	if (UWildfireSimSubsystem* Sim = GetSim())
	{
		for (float S : Speeds)
		{
			if (S > Sim->GetSpeed() + 1e-3f)
			{
				Sim->SetSpeed(S);
				return;
			}
		}
	}
}

void AWildfirePlayerController::Slower()
{
	if (UWildfireSimSubsystem* Sim = GetSim())
	{
		for (int32 I = UE_ARRAY_COUNT(Speeds) - 1; I >= 0; --I)
		{
			if (Speeds[I] < Sim->GetSpeed() - 1e-3f)
			{
				Sim->SetSpeed(Speeds[I]);
				return;
			}
		}
	}
}

void AWildfirePlayerController::StepDecision()
{
	if (UWildfireSimSubsystem* Sim = GetSim())
	{
		Sim->SetPaused(true);
		Sim->StepOneDecision();
	}
}

void AWildfirePlayerController::RestartNewSeed()
{
	if (UWildfireSimSubsystem* Sim = GetSim())
	{
		Sim->RestartWithSeed(Sim->CurrentRequest().Seed + 1);
	}
}

void AWildfirePlayerController::NextCommander()
{
	if (UWildfireSimSubsystem* Sim = GetSim())
	{
		int32 Index = 0;
		for (int32 I = 0; I < UE_ARRAY_COUNT(CommanderCycle); ++I)
		{
			if (CommanderCycle[I] == Sim->GetCommander())
			{
				Index = I;
			}
		}
		Sim->SetCommander(CommanderCycle[(Index + 1) % UE_ARRAY_COUNT(CommanderCycle)]);
	}
}

void AWildfirePlayerController::ToggleThreat()
{
	if (AWildfireWorld* W = GetWorldActor())
	{
		W->ToggleThreat();
	}
}

void AWildfirePlayerController::ToggleSectors()
{
	if (AWildfireWorld* W = GetWorldActor())
	{
		W->ToggleSectors();
	}
}

void AWildfirePlayerController::ShiftWind()
{
	if (UWildfireSimSubsystem* Sim = GetSim())
	{
		Sim->ShiftWind(60.f);
	}
}

void AWildfirePlayerController::SaveEpisode()
{
	if (UWildfireSimSubsystem* Sim = GetSim())
	{
		const FString Path = Sim->SaveEpisode();
		UE_LOG(LogWildfire, Display, TEXT("Episode saved to %s"), *Path);
	}
}
