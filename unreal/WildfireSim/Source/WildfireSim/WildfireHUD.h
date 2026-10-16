// HUD: episode clock, wind arrow, damage, demo/bridge status, unit labels (id, status, order, water) drawn
// next to each unit, and markers for drops / sprays / spot fires / firebreaks / caught crews.
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"

#include "WildfireHUD.generated.h"

class AWildfireSimActor;

UCLASS()
class WILDFIRESIM_API AWildfireHUD : public AHUD
{
	GENERATED_BODY()

public:
	virtual void DrawHUD() override;

private:
	UPROPERTY(Transient)
	TObjectPtr<AWildfireSimActor> Sim;
};
