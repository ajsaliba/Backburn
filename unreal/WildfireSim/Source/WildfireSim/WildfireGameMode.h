// Game mode: builds the whole scene from code (no binary .umap or assets needed): the simulator actor
// (unless the level already has one), a sun, a sky atmosphere and a sky light; the orbit camera pawn; the HUD.
// Command-line switches for the spawned simulator:
//   -WildfireBridge [-WildfirePort=7777]   Bridge mode (Python drives through src/ue_bridge)
//   -WildfireSpeed=20                      minutes shown per second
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
};
