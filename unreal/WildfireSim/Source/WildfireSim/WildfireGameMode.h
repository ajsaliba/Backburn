// Game mode: builds the whole scene from code (no binary .umap or assets needed): the simulator actor
// (unless the level already has one), a sun, a sky atmosphere and a sky light; the orbit camera pawn; the HUD.
// Command-line switches for the spawned simulator:
//   -WildfireBridge [-WildfirePort=7777]   Bridge mode (Python drives through src/ue_bridge)
//   -WildfireSpeed=20                      minutes shown per second
//   -WildfireExposure=-2                   manual exposure bias in EV stops (scene brightness)
//   -WildfireFixedSun                      fixed afternoon sun instead of following the simulated hour
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"

#include "WildfireGameMode.generated.h"

UCLASS()
class WILDFIRESIM_API AWildfireGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AWildfireGameMode();
	virtual void StartPlay() override;

	/** Manual exposure bias in EV stops (negative = darker); the command line -WildfireExposure= overrides it. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire")
	float DefaultExposureBias = -2.f;

	/** Sky brightness multiplier (the low sun intensity otherwise leaves the sky nearly black). View only. */
	UPROPERTY(EditAnywhere, BlueprintReadWrite, Category = "Wildfire")
	float SkyLuminanceFactor = 6.f;
};
