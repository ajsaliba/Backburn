// Runs one episode in real time for the viewer (one per game world).
//
// Each frame it advances the simulation by SimMinutesPerSecond x DeltaTime minutes; at each decision
// it asks the active commander (a baseline, the manual HUD orders, or a Python agent through the
// live bridge) for an action. Visual actors never touch the physics: they read the simulation and
// listen to the events below.

#pragma once

#include "CoreMinimal.h"
#include "Commanders/WildfireCommanders.h"
#include "Env/EpisodeRecorder.h"
#include "Env/WildfireScenario.h"
#include "Env/WildfireSimulation.h"
#include "Subsystems/WorldSubsystem.h"
#include "WildfireSimSubsystem.generated.h"

class FWildfireBridgeServer;
struct FWildfireLiveQueue;
struct FWildfireLiveRequest;

DECLARE_MULTICAST_DELEGATE(FOnWildfireEpisodeStarted);
DECLARE_MULTICAST_DELEGATE_OneParam(FOnWildfireMinute, const TArray<int32>& /*ChangedCells*/);
DECLARE_MULTICAST_DELEGATE_OneParam(FOnWildfireDecision, const FWildfireStepResult&);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FOnWildfireEpisodeEnded, const FWildfireInfo&, Info);

UCLASS()
class WILDFIRESIM_API UWildfireSimSubsystem : public UTickableWorldSubsystem
{
	GENERATED_BODY()

public:
	UWildfireSimSubsystem();
	virtual ~UWildfireSimSubsystem() override;

	// ---- UWorldSubsystem
	virtual bool ShouldCreateSubsystem(UObject* Outer) const override;
	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;

	// ---- episode control (HUD, Blueprints)
	UFUNCTION(BlueprintCallable, Category = "Wildfire")
	bool StartEpisode(const FWildfireScenarioRequest& Request);

	/** Same scenario request, another seed. */
	UFUNCTION(BlueprintCallable, Category = "Wildfire")
	bool RestartWithSeed(int32 Seed);

	UFUNCTION(BlueprintCallable, Category = "Wildfire")
	void SetCommander(EWildfireCommander Kind);

	UFUNCTION(BlueprintPure, Category = "Wildfire")
	EWildfireCommander GetCommander() const { return CommanderKind; }

	UFUNCTION(BlueprintCallable, Category = "Wildfire")
	void SetPaused(bool bInPaused) { bPaused = bInPaused; }

	UFUNCTION(BlueprintPure, Category = "Wildfire")
	bool IsPaused() const { return bPaused; }

	UFUNCTION(BlueprintCallable, Category = "Wildfire")
	void SetSpeed(float MinutesPerSecond);

	UFUNCTION(BlueprintPure, Category = "Wildfire")
	float GetSpeed() const { return MinutesPerSecond; }

	/** While paused: play exactly one decision (5 minutes). */
	UFUNCTION(BlueprintCallable, Category = "Wildfire")
	void StepOneDecision();

	/** Live "inject surprise": start a fire in a window cell. */
	UFUNCTION(BlueprintCallable, Category = "Wildfire")
	bool IgniteCell(int32 Row, int32 Col);

	UFUNCTION(BlueprintCallable, Category = "Wildfire")
	void SetWind(float SpeedMps, float FromDeg);

	UFUNCTION(BlueprintCallable, Category = "Wildfire")
	void ShiftWind(float DeltaDeg);

	/** Manual commander: the order a unit slot gets at the next decision. */
	UFUNCTION(BlueprintCallable, Category = "Wildfire")
	void SetManualOrder(int32 Slot, int32 Sector, int32 Mode);

	/** Write the recorded episode (§10.2) to Saved/Episodes; returns the path. */
	UFUNCTION(BlueprintCallable, Category = "Wildfire")
	FString SaveEpisode();

	// ---- reading
	const FWildfireSimulation* GetSimulation() const { return Sim.Get(); }
	bool HasEpisode() const { return Sim.IsValid() && Sim->IsReady(); }
	/** Fraction of the current minute already shown, for smooth unit motion. */
	float MinuteAlpha() const { return Accumulator; }
	/** Unit position interpolated between the last two minutes (metres, window frame). */
	FVector2D UnitPositionM(int32 Slot) const;
	const FWildfireStepResult& LastDecision() const { return LastResult; }
	const FWildfireScenarioRequest& CurrentRequest() const { return Request; }
	bool IsWaitingForExternal() const;
	int32 BridgeClients() const;
	const FString& LastSavedEpisode() const { return LastSavedPath; }
	const TArray<int32>& ManualAction() const { return Manual; }

	FOnWildfireEpisodeStarted OnEpisodeStarted;
	FOnWildfireMinute OnMinute;
	FOnWildfireDecision OnDecision;

	UPROPERTY(BlueprintAssignable, Category = "Wildfire")
	FOnWildfireEpisodeEnded OnEpisodeEnded;

private:
	void PlayMinute();
	void BeginDecisionIfNeeded();
	void EndDecision();
	void ProcessBridgeRequests();
	void ReplyExternalStep(const FWildfireStepResult& Result);
	void SnapshotUnits(bool bResetPrevious);

	TUniquePtr<FWildfireSimulation> Sim;
	TUniquePtr<IWildfireCommander> Commander;
	EWildfireCommander CommanderKind = EWildfireCommander::NearestFlames;
	FWildfireScenarioRequest Request;
	FEpisodeRecorder Recorder;
	FWildfireStepResult LastResult;
	FString LastSavedPath;
	TArray<int32> Manual;

	bool bPaused = false;
	float MinutesPerSecond = 2.f;
	float Accumulator = 0.f;
	bool bDecisionOpen = false;
	int32 StepRequests = 0; // decisions to play while paused

	TArray<FVector2D> PrevPos;
	TArray<FVector2D> CurrPos;

	// Live bridge (Python commander watching on screen).
	TSharedPtr<FWildfireBridgeServer> Bridge;
	TSharedPtr<FWildfireLiveQueue, ESPMode::ThreadSafe> LiveQueue;
	TSharedPtr<FWildfireLiveRequest, ESPMode::ThreadSafe> PendingStep;
	bool bExternalActionReady = false;
	TArray<int32> ExternalAction;
	FString ExternalRecordPolicy;
};
