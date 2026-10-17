#include "WildfireGameMode.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/PostProcessVolume.h"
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
	ASkyAtmosphere* Atmosphere = World->SpawnActor<ASkyAtmosphere>(FVector::ZeroVector, FRotator::ZeroRotator, Params);
	if (Atmosphere != nullptr && Atmosphere->GetComponent() != nullptr)
	{
		// The sun here is a few lux (not ~100,000), and the sky's brightness scales with it, so the sky came out
		// far darker than the ground it lights. This factor brings the sky back to a daylight blue.
		Atmosphere->GetComponent()->SetSkyLuminanceFactor(FLinearColor(SkyLuminanceFactor, SkyLuminanceFactor, SkyLuminanceFactor));
	}
	ASkyLight* Sky = World->SpawnActor<ASkyLight>(FVector::ZeroVector, FRotator::ZeroRotator, Params);
	if (Sky != nullptr && Sky->GetLightComponent() != nullptr)
	{
		Sky->GetRootComponent()->SetMobility(EComponentMobility::Movable);
		Sky->GetLightComponent()->SetIntensity(1.5f);
		Sky->GetLightComponent()->RecaptureSky();
	}

	// Fixed camera exposure. DefaultEngine.ini turns auto-exposure off, and without a fixed value the lit scene
	// is several stops too bright: the tonemapper then washes every colour (forest, fire, burned ground) to white.
	// An unbound post-process volume applies everywhere; -WildfireExposure=<EV> overrides the bias.
	APostProcessVolume* Post = World->SpawnActor<APostProcessVolume>(FVector::ZeroVector, FRotator::ZeroRotator, Params);
	if (Post != nullptr)
	{
		float ExposureBias = DefaultExposureBias;
		FParse::Value(FCommandLine::Get(), TEXT("WildfireExposure="), ExposureBias);
		Post->bUnbound = true;
		FPostProcessSettings& S = Post->Settings;
		S.bOverride_AutoExposureMethod = true;
		S.AutoExposureMethod = EAutoExposureMethod::AEM_Manual;
		S.bOverride_AutoExposureApplyPhysicalCameraExposure = true;
		S.AutoExposureApplyPhysicalCameraExposure = false;  // exposure = 2^bias, independent of camera settings
		S.bOverride_AutoExposureBias = true;
		S.AutoExposureBias = ExposureBias;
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
			if (FParse::Param(Cmd, TEXT("WildfireFixedSun")))
			{
				Sim->bDayNightCycle = false;  // fixed afternoon sun (key L toggles)
			}
			if (FParse::Param(Cmd, TEXT("WildfireTrueSize")))
			{
				Sim->bTrueSizeUnits = true;  // units at true size instead of the catalog's display length
			}
			Sim->FinishSpawning(Origin);
		}
	}
	Super::StartPlay();
}
