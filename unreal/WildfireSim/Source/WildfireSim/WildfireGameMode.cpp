#include "WildfireGameMode.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/SkyLight.h"
#include "EngineUtils.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "WildfireCameraPawn.h"
#include "WildfireHUD.h"
#include "WildfireSimActor.h"

AWildfireGameMode::AWildfireGameMode()
{
	DefaultPawnClass = AWildfireCameraPawn::StaticClass();
	HUDClass = AWildfireHUD::StaticClass();
}

void AWildfireGameMode::StartPlay()
{
	UWorld* World = GetWorld();
	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;

	// Sun from the north-west (matches the hillshade baked into the terrain colours), sky and ambient light.
	ADirectionalLight* Sun = World->SpawnActor<ADirectionalLight>(FVector::ZeroVector, FRotator(-40.f, -45.f, 0.f), Params);
	if (Sun != nullptr)
	{
		Sun->GetRootComponent()->SetMobility(EComponentMobility::Movable);
		UDirectionalLightComponent* SunLight = Cast<UDirectionalLightComponent>(Sun->GetLightComponent());
		if (SunLight != nullptr)
		{
			SunLight->SetIntensity(8.f);
			SunLight->SetAtmosphereSunLight(true);
		}
	}
	World->SpawnActor<ASkyAtmosphere>(FVector::ZeroVector, FRotator::ZeroRotator, Params);
	ASkyLight* Sky = World->SpawnActor<ASkyLight>(FVector::ZeroVector, FRotator::ZeroRotator, Params);
	if (Sky != nullptr && Sky->GetLightComponent() != nullptr)
	{
		Sky->GetRootComponent()->SetMobility(EComponentMobility::Movable);
		Sky->GetLightComponent()->SetIntensity(1.5f);
		Sky->GetLightComponent()->RecaptureSky();
	}

	// The simulator: use one placed in the level if there is one, else spawn it at the origin.
	AWildfireSimActor* Sim = nullptr;
	for (TActorIterator<AWildfireSimActor> It(World); It; ++It)
	{
		Sim = *It;
		break;
	}
	if (Sim == nullptr)
	{
		FTransform Origin = FTransform::Identity;
		Sim = World->SpawnActorDeferred<AWildfireSimActor>(AWildfireSimActor::StaticClass(), Origin);
		if (Sim != nullptr)
		{
			const TCHAR* Cmd = FCommandLine::Get();
			if (FParse::Param(Cmd, TEXT("WildfireBridge")))
			{
				Sim->Mode = EWildfireRunMode::Bridge;
			}
			FParse::Value(Cmd, TEXT("WildfirePort="), Sim->BridgePort);
			FParse::Value(Cmd, TEXT("WildfireSpeed="), Sim->MinutesPerSecond);
			Sim->FinishSpawning(Origin);
		}
	}
	Super::StartPlay();
}
