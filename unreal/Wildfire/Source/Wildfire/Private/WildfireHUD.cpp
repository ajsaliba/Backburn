#include "WildfireHUD.h"

#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "SWildfireHud.h"
#include "Widgets/SWeakWidget.h"
#include "WildfirePlayerController.h"

void AWildfireHUD::BeginPlay()
{
	Super::BeginPlay();
	if (GEngine && GEngine->GameViewport)
	{
		Overlay = SNew(SWildfireHud).Controller(Cast<AWildfirePlayerController>(GetOwningPlayerController()));
		GEngine->GameViewport->AddViewportWidgetContent(SNew(SWeakWidget).PossiblyNullContent(Overlay.ToSharedRef()), 10);
	}
}

void AWildfireHUD::EndPlay(const EEndPlayReason::Type Reason)
{
	if (Overlay.IsValid() && GEngine && GEngine->GameViewport)
	{
		GEngine->GameViewport->RemoveAllViewportWidgets();
	}
	Overlay.Reset();
	Super::EndPlay(Reason);
}
