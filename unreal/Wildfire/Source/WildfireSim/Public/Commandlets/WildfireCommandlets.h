// Headless entry points (no window, no rendering):
//
//   UnrealEditor-Cmd.exe Wildfire.uproject -run=WildfireServer -port=7777
//       Python training server: every TCP connection is one environment on its own thread.
//
//   UnrealEditor-Cmd.exe Wildfire.uproject -run=WildfireEval -episodes=20 -split=val
//       [-commanders=nearest_flames,protect_assets] [-tile=bentael_01] [-seed=1000] [-record] [-benchmark]
//       Runs the baselines on the same seeds, prints mean +- 95% CI and writes
//       Saved/Eval/<run_id>/{episodes.csv, summary.csv, run.json} (config hash, seeds, git commit).

#pragma once

#include "Commandlets/Commandlet.h"
#include "CoreMinimal.h"
#include "WildfireCommandlets.generated.h"

UCLASS()
class WILDFIRESIM_API UWildfireServerCommandlet : public UCommandlet
{
	GENERATED_BODY()

public:
	UWildfireServerCommandlet();
	virtual int32 Main(const FString& Params) override;
};

UCLASS()
class WILDFIRESIM_API UWildfireEvalCommandlet : public UCommandlet
{
	GENERATED_BODY()

public:
	UWildfireEvalCommandlet();
	virtual int32 Main(const FString& Params) override;
};
