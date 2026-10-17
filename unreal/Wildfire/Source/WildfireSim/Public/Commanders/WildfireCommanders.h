// Commanders: who decides the (sector, mode) of every unit each decision.
//
// Baselines 1-5 of §7 (weakest -> strongest), using exactly the agent's interface: they see the
// simulation and return a MultiDiscrete action. Baseline 6 (rolling optimisation) and the learned
// PPO commander run in Python and drive this simulator through the bridge (EWildfireCommander::External).

#pragma once

#include "CoreMinimal.h"
#include "WildfireCommanders.generated.h"

class FWildfireSimulation;

UENUM(BlueprintType)
enum class EWildfireCommander : uint8
{
	DoNothing UMETA(DisplayName = "1 - Do nothing"),
	Random UMETA(DisplayName = "2 - Random"),
	NearestFlames UMETA(DisplayName = "3 - Nearest flames"),
	HeadFireFirst UMETA(DisplayName = "4 - Head fire first"),
	ProtectAssets UMETA(DisplayName = "5 - Protect assets first"),
	External UMETA(DisplayName = "External (Python / RL bridge)"),
	Manual UMETA(DisplayName = "Manual (orders from the HUD)"),
};

class WILDFIRESIM_API IWildfireCommander
{
public:
	virtual ~IWildfireCommander() = default;
	virtual FString Name() const = 0;
	virtual void Reset(int32 Seed) {}
	/** One MultiDiscrete action: [sector, mode] per unit slot. */
	virtual TArray<int32> Act(const FWildfireSimulation& Sim) = 0;
};

namespace Wildfire
{
	/** A built-in baseline; nullptr for External and Manual. */
	WILDFIRESIM_API TUniquePtr<IWildfireCommander> MakeCommander(EWildfireCommander Kind);

	/** Name used in episode files ("nearest_flames", ...). */
	WILDFIRESIM_API FString CommanderId(EWildfireCommander Kind);
}
