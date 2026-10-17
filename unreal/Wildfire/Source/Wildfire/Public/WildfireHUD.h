// Heads-up display: adds the Slate overlay (SWildfireHud) to the game viewport.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "WildfireHUD.generated.h"

class SWidget;

UCLASS()
class WILDFIRE_API AWildfireHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

private:
	TSharedPtr<SWidget> Overlay;
};
