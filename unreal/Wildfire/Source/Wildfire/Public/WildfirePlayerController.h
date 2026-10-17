// Simulation controls (keyboard, via Enhanced Input) and the mouse:
//   Space pause · +/- speed · N one decision · R new seed · C next commander
//   T threat map · G sector grid · X wind shift (+60 deg) · P save episode · H help
//   Ctrl + left click: start a fire in the cell under the cursor ("inject surprise", §9 P1)
// The cell under the cursor is described in the HUD (state, fuel, ROS, threat, lat/lon).

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "WildfireWorld.h"
#include "WildfirePlayerController.generated.h"

class UInputAction;
class UInputMappingContext;
class UWildfireSimSubsystem;

UCLASS()
class WILDFIRE_API AWildfirePlayerController : public APlayerController
{
	GENERATED_BODY()

public:
	AWildfirePlayerController();

	virtual void BeginPlay() override;
	virtual void SetupInputComponent() override;
	virtual void PlayerTick(float DeltaTime) override;

	const FWildfireHoverInfo& Hover() const { return HoverInfo; }
	bool IsHelpVisible() const { return bShowHelp; }
	AWildfireWorld* GetWorldActor();
	UWildfireSimSubsystem* GetSim() const;

	// Also called by the HUD buttons.
	void TogglePause();
	void Faster();
	void Slower();
	void StepDecision();
	void RestartNewSeed();
	void NextCommander();
	void ToggleThreat();
	void ToggleSectors();
	void ShiftWind();
	void SaveEpisode();
	void ToggleHelp() { bShowHelp = !bShowHelp; }

private:
	void OnClick();

	UPROPERTY(Transient) TObjectPtr<UInputMappingContext> Mapping;
	UPROPERTY(Transient) TArray<TObjectPtr<UInputAction>> Actions;
	TWeakObjectPtr<AWildfireWorld> WorldActor;
	FWildfireHoverInfo HoverInfo;
	bool bShowHelp = true;
};
