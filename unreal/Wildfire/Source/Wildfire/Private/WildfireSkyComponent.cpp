#include "WildfireSkyComponent.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/SkyLight.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "Materials/MaterialParameterCollection.h"
#include "Materials/MaterialParameterCollectionInstance.h"
#include "SunPosition.h"
#include "WildfireSimSubsystem.h"
#include "WildfireVisualSettings.h"

UWildfireSkyComponent::UWildfireSkyComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
}

void UWildfireSkyComponent::BeginPlay()
{
	Super::BeginPlay();
	EnsureSky();
}

void UWildfireSkyComponent::EnsureSky()
{
	UWorld* World = GetWorld();
	bool bHasAtmosphere = false;
	// Use whatever the level has (a SunSky actor keeps its lights as components, not separate actors).
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		if (!Sun)
		{
			Sun = It->FindComponentByClass<UDirectionalLightComponent>();
		}
		if (!SkyLight)
		{
			SkyLight = It->FindComponentByClass<USkyLightComponent>();
		}
		bHasAtmosphere |= It->FindComponentByClass<USkyAtmosphereComponent>() != nullptr;
	}

	// The template's star sphere is sized for a small scene: grow it to enclose the whole region
	// (the terrain is ~8 km across and helibases sit up to 25 km away), centred on the window.
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		if (It->GetActorNameOrLabel().Contains(TEXT("StarSky")))
		{
			if (USceneComponent* RootComp = It->GetRootComponent())
			{
				RootComp->SetMobility(EComponentMobility::Movable); // the template placed it as Static
			}
			const float Radius = FMath::Max(1.f, It->GetComponentsBoundingBox(true).GetExtent().GetMax());
			It->SetActorScale3D(It->GetActorScale3D() * (6.0e6f / Radius));
			UE_LOG(LogTemp, Verbose, TEXT("Star sphere %s: radius %.0f m -> 60 km"), *It->GetActorNameOrLabel(), Radius / 100.f);
			It->SetActorLocation(FVector(192000.0, 192000.0, 0.0));
			for (UActorComponent* C : It->GetComponents())
			{
				if (UPrimitiveComponent* P = Cast<UPrimitiveComponent>(C))
				{
					P->SetCastShadow(false);
				}
			}
		}
	}

	FActorSpawnParameters Params;
	Params.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	if (!Sun)
	{
		Sun = Cast<UDirectionalLightComponent>(World->SpawnActor<ADirectionalLight>(FVector::ZeroVector, FRotator(-45, 0, 0), Params)->GetLightComponent());
	}
	Sun->SetMobility(EComponentMobility::Movable);
	Sun->SetAtmosphereSunLight(true);
	Sun->SetAtmosphereSunLightIndex(0);
	Sun->SetIntensity(UWildfireVisualSettings::Get()->SunLux);
	Sun->ForwardShadingPriority = 1; // the sun, not the moon, is the main light for translucency and fog

	// A dim, cool second light for moonlight (atmosphere light index 1).
	Moon = Cast<UDirectionalLightComponent>(World->SpawnActor<ADirectionalLight>(FVector::ZeroVector, FRotator(-30, 180, 0), Params)->GetLightComponent());
	Moon->SetMobility(EComponentMobility::Movable);
	Moon->SetAtmosphereSunLight(true);
	Moon->SetAtmosphereSunLightIndex(1);
	Moon->SetLightColor(FLinearColor(0.55f, 0.65f, 1.f));
	Moon->SetIntensity(0.f);
	Moon->SetCastShadows(false);
	Moon->ForwardShadingPriority = 0;
	Sun->MarkRenderStateDirty();

	if (!bHasAtmosphere)
	{
		AActor* Sky = World->SpawnActor<AActor>(AActor::StaticClass(), FTransform::Identity, Params);
		USkyAtmosphereComponent* Atmosphere = NewObject<USkyAtmosphereComponent>(Sky, TEXT("SkyAtmosphere"));
		Sky->SetRootComponent(Atmosphere);
		Atmosphere->RegisterComponent();
		AExponentialHeightFog* Fog = World->SpawnActor<AExponentialHeightFog>(FVector::ZeroVector, FRotator::ZeroRotator, Params);
		Fog->GetComponent()->SetFogDensity(0.004f);
	}
	if (!SkyLight)
	{
		SkyLight = World->SpawnActor<ASkyLight>(FVector(0, 0, 50000), FRotator::ZeroRotator, Params)->GetLightComponent();
	}
	// Height fog tuned for a landscape seen across kilometres (the template's is for a small scene):
	// a thin haze that starts 2 km out and thins with altitude, like a dry autumn afternoon.
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		if (UExponentialHeightFogComponent* Fog = It->FindComponentByClass<UExponentialHeightFogComponent>())
		{
			Fog->SetMobility(EComponentMobility::Movable);
			Fog->SetWorldLocation(FVector(192000.0, 192000.0, 0.0));
			Fog->SetFogDensity(0.0015f);
			Fog->SetFogHeightFalloff(0.06f);
			Fog->SetStartDistance(200000.f);
			Fog->SetFogMaxOpacity(0.7f);
			Fog->SetVolumetricFog(false);
		}
	}
	UE_LOG(LogTemp, Verbose, TEXT("Sky: sun light %s on %s, sky light %s, atmosphere %s"), *GetNameSafe(Sun), *GetNameSafe(Sun->GetOwner()),
		*GetNameSafe(SkyLight), bHasAtmosphere ? TEXT("yes") : TEXT("spawned"));
	SkyLight->SetMobility(EComponentMobility::Movable);
	SkyLight->SetRealTimeCapture(true);
	SkyLight->RecaptureSky();
}

float UWildfireSkyComponent::Daylight() const
{
	return FMath::SmoothStep(-4.f, 6.f, SunElevation);
}

void UWildfireSkyComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	const UWildfireSimSubsystem* SimSub = GetWorld()->GetSubsystem<UWildfireSimSubsystem>();
	if (!SimSub || !SimSub->HasEpisode() || !Sun)
	{
		return;
	}
	const FWildfireSimulation& Sim = *SimSub->GetSimulation();
	const UWildfireVisualSettings* V = UWildfireVisualSettings::Get();

	// Smooth clock: the minute being played, not just the last whole one.
	const float Hour = FMath::Fmod(Sim.HourOfDay() + SimSub->MinuteAlpha() / 60.f, 24.f);
	const int32 H = FMath::FloorToInt(Hour);
	const float MinF = (Hour - H) * 60.f;
	const int32 M = FMath::FloorToInt(MinF);
	const int32 S = FMath::FloorToInt((MinF - M) * 60.f);
	FSunPositionData Data;
	USunPositionFunctionLibrary::GetSunPosition((float)Sim.GetTile().CenterLat, (float)Sim.GetTile().CenterLon, V->TimeZone,
		V->bDaylightSaving, V->SunDate.X, V->SunDate.Y, V->SunDate.Z, H, M, S, Data);
	// The plugin stores elevations as 180 + true elevation (SunPosition.cpp: "Elevation = 180 + ..."),
	// ready to be used as a light pitch. We want the true solar elevation above the horizon.
	SunElevation = Data.CorrectedElevation - 180.f;

	// Light travels from the sun toward the ground. World: X east, Y south, Z up.
	const float El = FMath::DegreesToRadians(SunElevation);
	const float Az = FMath::DegreesToRadians(Data.Azimuth);
	const FVector ToSun(FMath::Sin(Az) * FMath::Cos(El), -FMath::Cos(Az) * FMath::Cos(El), FMath::Sin(El));
	Sun->SetWorldRotation((-ToSun).Rotation());
	Sun->SetIntensity(V->SunLux * Daylight());

	// Fire must read against the noon sun but not blind the night view (auto-exposure adapts).
	if (UMaterialParameterCollection* Mpc = V->ParameterCollection.LoadSynchronous())
	{
		if (UMaterialParameterCollectionInstance* Instance = GetWorld()->GetParameterCollectionInstance(Mpc))
		{
			Instance->SetScalarParameterValue(TEXT("FireGlow"), FMath::Lerp(V->FireGlowNight, V->FireGlowDay, Daylight()));
		}
	}

	// Moon: roughly opposite the sun (a simplification: no lunar phase), only at night.
	if (Moon)
	{
		Moon->SetWorldRotation(ToSun.Rotation() + FRotator(-10, 25, 0));
		Moon->SetIntensity(V->MoonLux * (1.f - FMath::SmoothStep(-10.f, -2.f, SunElevation)));
	}

	// Recapture the sky light now and then (real-time capture also follows the atmosphere).
	if (SkyLight && FMath::Abs(Hour - LastCaptureHour) > 0.1f)
	{
		UE_LOG(LogTemp, Verbose, TEXT("Sun %.2f h: elevation %.1f azimuth %.1f, light forward %s, %.0f lux"), Hour, SunElevation,
			Data.Azimuth, *Sun->GetForwardVector().ToString(), Sun->Intensity);
		LastCaptureHour = Hour;
		SkyLight->RecaptureSky();
	}
}
