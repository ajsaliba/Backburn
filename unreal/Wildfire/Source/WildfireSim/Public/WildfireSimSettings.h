// Project Settings > Wildfire > Simulation. Saved in Config/DefaultGame.ini, so a change is one
// reviewable line in git. Log every change of a number in PROJECT.md §16 (rule: no silent decisions).

#pragma once

#include "CoreMinimal.h"
#include "Commanders/WildfireCommanders.h"
#include "Engine/DeveloperSettings.h"
#include "WildfireConfig.h"
#include "WildfireSimSettings.generated.h"

UCLASS(Config = Game, DefaultConfig, meta = (DisplayName = "Simulation"))
class WILDFIRESIM_API UWildfireSimSettings : public UDeveloperSettings
{
	GENERATED_BODY()

public:
	UWildfireSimSettings();

	virtual FName GetCategoryName() const override { return TEXT("Wildfire"); }

	/** Every physics, unit, scenario and reward number. */
	UPROPERTY(Config, EditAnywhere, Category = "Model", meta = (ShowOnlyInnerProperties))
	FWildfireConfig Model;

	/** Tile shown when the simulator starts (folder in Data/Tiles). Empty = a random training tile; "synthetic" = generated. */
	UPROPERTY(Config, EditAnywhere, Category = "Viewer")
	FString StartTile = TEXT("chouf_01");

	UPROPERTY(Config, EditAnywhere, Category = "Viewer")
	int32 StartSeed = 7;

	/** Who commands at start-up. */
	UPROPERTY(Config, EditAnywhere, Category = "Viewer")
	EWildfireCommander StartCommander = EWildfireCommander::NearestFlames;

	/** Real-time playback speed: simulated minutes per real second. */
	UPROPERTY(Config, EditAnywhere, Category = "Viewer", meta = (ClampMin = "0.1", ClampMax = "120"))
	float SimMinutesPerSecond = 2.f;

	/** Write every episode played in the viewer to Saved/Episodes (the §10.2 file). */
	UPROPERTY(Config, EditAnywhere, Category = "Viewer")
	bool bRecordEpisodes = true;

	/** Listen for a Python commander (RL agent) on 127.0.0.1 while the viewer runs. */
	UPROPERTY(Config, EditAnywhere, Category = "Bridge")
	bool bBridgeInViewer = true;

	/** TCP port of the bridge (localhost only). */
	UPROPERTY(Config, EditAnywhere, Category = "Bridge")
	int32 BridgePort = 7777;

	static const UWildfireSimSettings* Get() { return GetDefault<UWildfireSimSettings>(); }
};
