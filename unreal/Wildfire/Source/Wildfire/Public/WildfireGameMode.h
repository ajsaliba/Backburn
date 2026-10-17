// Game mode of the simulator level: camera pawn, controller, HUD, the world view, and the first
// episode (tile and seed from Project Settings > Wildfire, map shown as it is: no map variation).
//
// Command line:
//   -WildfireTile=bentael_01 -WildfireSeed=12 -WildfireHour=16.5 -WildfireCommander=protect_assets
//   -WildfireWind=9 -WildfireWindFrom=90 -WildfireMoisture=1   force the weather (1 very dry .. 3 moderate)
//   -WildfireSpeed=10                      simulated minutes per second
//   -WildfireShots=4 -WildfireShotEvery=20 automated screenshots (Saved/Screenshots/wildfire_NN.png),
//   -WildfireCamDist=1800                   then quit; used for visual checks without a person at the screen

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "WildfireGameMode.generated.h"

UCLASS()
class WILDFIRE_API AWildfireGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AWildfireGameMode();
	virtual void StartPlay() override;

private:
	void TakeShot();

	FTimerHandle ShotTimer;
	int32 ShotsWanted = 0;
	int32 ShotsTaken = 0;
};
