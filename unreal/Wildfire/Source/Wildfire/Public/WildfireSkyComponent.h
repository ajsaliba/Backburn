// Sun and moon from the simulated clock: USunPositionFunctionLibrary (SunPosition plugin) gives the
// real solar elevation and azimuth for the tile's latitude/longitude, so a 17:30 fire really is lit
// by a low western sun and helicopters are grounded in actual darkness.
// Drives the level's lights (e.g. the SunPosition plugin's SunSky actor in L_Wildfire); spawns a
// physical sky only if the level has none.

#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "WildfireSkyComponent.generated.h"

class UDirectionalLightComponent;
class USkyLightComponent;

UCLASS()
class WILDFIRE_API UWildfireSkyComponent : public UActorComponent
{
	GENERATED_BODY()

public:
	UWildfireSkyComponent();

	virtual void BeginPlay() override;
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;

	/** Current sun elevation, degrees (negative = night). */
	float SunElevationDeg() const { return SunElevation; }
	/** 0 at night, 1 in daylight (smooth over sun elevations -4..6 degrees: twilight). */
	float Daylight() const;

private:
	void EnsureSky();

	UPROPERTY(Transient) TObjectPtr<UDirectionalLightComponent> Sun;
	UPROPERTY(Transient) TObjectPtr<UDirectionalLightComponent> Moon;
	UPROPERTY(Transient) TObjectPtr<USkyLightComponent> SkyLight;

	float SunElevation = 45.f;
	float LastCaptureHour = -100.f;
};
