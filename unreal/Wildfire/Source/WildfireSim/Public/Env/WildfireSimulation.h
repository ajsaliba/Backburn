// The environment the commander plays in (§5.5, §5.6), with the same API as the Gymnasium env:
//
//   Reset(request)  -> observation
//   Step(action)    -> observation, reward, terminated, truncated, info
//
// A decision lasts 5 physics minutes. The real-time viewer needs the minutes one by one, so Step is
// also available in pieces: ApplyAction(), then AdvanceMinute() x 5, then FinishDecision().
//
// Time: Now = minutes since the alarm (the first decision is at Now = 0). The fire was lit
// AlarmDelayMin earlier and has already been spreading; nobody fights it before the alarm.

#pragma once

#include "CoreMinimal.h"
#include "Env/WildfireScenario.h"
#include "Fire/FireGrid.h"
#include "Map/WildfireTerrain.h"
#include "Units/WildfireUnits.h"
#include "WildfireConfig.h"
#include "WildfireContract.h"
#include "WildfireSimulation.generated.h"

/** env.step's info dictionary (§5.6), plus the cutoff metrics of decision D10. */
USTRUCT(BlueprintType)
struct WILDFIRESIM_API FWildfireInfo
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category = "Wildfire") float BurnedHa = 0.f;
	UPROPERTY(BlueprintReadOnly, Category = "Wildfire") float ValueLost = 0.f;
	UPROPERTY(BlueprintReadOnly, Category = "Wildfire") float WaterUsedL = 0.f;
	UPROPERTY(BlueprintReadOnly, Category = "Wildfire") float FlightMin = 0.f;
	UPROPERTY(BlueprintReadOnly, Category = "Wildfire") float CrewMin = 0.f;
	UPROPERTY(BlueprintReadOnly, Category = "Wildfire") bool bFireOut = false;
	UPROPERTY(BlueprintReadOnly, Category = "Wildfire") int32 CrewsCaught = 0;
	UPROPERTY(BlueprintReadOnly, Category = "Wildfire") int32 SpotFires = 0;
	UPROPERTY(BlueprintReadOnly, Category = "Wildfire") float BurningHa = 0.f;
	/** D10: still burning at the 6 h cutoff (reported, never in the training reward). */
	UPROPERTY(BlueprintReadOnly, Category = "Wildfire") float BurningAtCutoffHa = 0.f;
	UPROPERTY(BlueprintReadOnly, Category = "Wildfire") float ValueAtRiskAtCutoff = 0.f;
	UPROPERTY(BlueprintReadOnly, Category = "Wildfire") double EpisodeReturn = 0.0;
};

/** What Step returns. */
struct WILDFIRESIM_API FWildfireStepResult
{
	double Reward = 0.0;
	bool bTerminated = false; // no cell burning (and no fire still to start)
	bool bTruncated = false;  // 6 h limit with fire still burning: bootstrap, never "terminated"
	FWildfireInfo Info;
	// The reward's parts for this decision, in value units (for the HUD and debugging).
	double ValueLostTerm = 0.0;
	double CrewTerm = 0.0;
	double FlightTerm = 0.0;
	double FireOutTerm = 0.0;
};

/** float32 grid [14, 128, 128] + status vector + flat action mask, exactly as the Python env. */
struct WILDFIRESIM_API FWildfireObservation
{
	TArray<float> Grid;
	TArray<float> Vec;
	TArray<uint8> Mask;
};

class WILDFIRESIM_API FWildfireSimulation
{
public:
	explicit FWildfireSimulation(const FWildfireConfig& InConfig);
	~FWildfireSimulation();
	// The fire grid points into this object's terrain and config: never copy or move it.
	FWildfireSimulation(const FWildfireSimulation&) = delete;
	FWildfireSimulation& operator=(const FWildfireSimulation&) = delete;

	// ---- Gymnasium-style API
	bool Reset(const FWildfireScenarioRequest& Request, FString& OutError);
	FWildfireStepResult Step(const TArray<int32>& Action);
	void BuildObservation(FWildfireObservation& Out) const;

	// ---- the same, in pieces (real-time viewer)
	/** Give every unit its (sector, mode); illegal choices are replaced by a legal mode. */
	void ApplyAction(const TArray<int32>& Action);
	/** One physics minute: ignitions, weather, unit scripts, fire, safety. */
	void AdvanceMinute();
	/** Close the decision: reward, termination/truncation, info, threat map. */
	FWildfireStepResult FinishDecision();
	bool IsDecisionComplete() const { return MinutesIntoDecision >= Wildfire::DecisionEveryMin || IsFireOut(); }

	// ---- action space
	const TArray<int32>& ActionNvec() const { return Nvec; }
	/** Flat mask: per slot 64 sector flags then the mode flags (MaskablePPO layout). */
	void ActionMask(TArray<uint8>& Out) const;
	bool IsModeLegal(int32 Slot, int32 Mode) const;

	// ---- live control (viewer "inject surprise")
	bool IgniteCell(int32 Row, int32 Col);
	void SetWind(float SpeedMps, float FromDeg);
	void ShiftWind(float DeltaDeg);

	// ---- state
	const FWildfireConfig& GetConfig() const { return Config; }
	const FWildfireScenario& GetScenario() const { return Scenario; }
	const FWildfireTerrain& GetTerrain() const { return Window; }
	/** The whole source tile (after map variation), for drawing the surroundings. */
	const FWildfireTerrain& GetTile() const { return Tile; }
	const FFireGrid& GetFire() const { return Fire; }
	const TArray<TUniquePtr<FWildfireUnit>>& GetUnits() const { return Units; }
	const TArray<float>& GetThreat() const { return Threat; }
	const TArray<float>& GetArrivalMin() const { return ArrivalMin; }
	float GetNow() const { return Now; }
	float HourOfDay() const;
	bool IsHeliNight() const;
	float WindMps() const { return WindSpeed; }
	float WindFromDeg() const { return WindFrom; }
	int32 CurrentMoistureClass() const;
	int32 DecisionIndex() const { return Decision; }
	const FWildfireInfo& GetInfo() const { return Totals; }
	bool IsFireOut() const;
	bool IsEpisodeOver() const { return bEpisodeOver; }
	bool IsReady() const { return bReady; }
	/** Forecast of the wind one hour ahead, with noise (status vector). */
	void Forecast(float& OutSpeed, float& OutFromDeg) const { OutSpeed = ForecastSpeed; OutFromDeg = ForecastFrom; }

	/** Cells that changed and events that happened during the last AdvanceMinute (viewer, recorder). */
	const TArray<int32>& LastChangedCells() const { return LastChanged; }
	const TArray<FSimEvent>& LastEvents() const { return LastEventsList; }

private:
	void BuildUnits();
	void UpdateWeather();
	void UpdateForecast();
	void RefreshThreat();
	FUnitWorld MakeWorld();
	void CollectMinute(TArray<FSimEvent>& Events, const FUnitWorld& World);

	FWildfireConfig Config;
	TSharedPtr<const FFireCoefficientTable> Table;
	FWildfireScenario Scenario;
	FWildfireTerrain Tile;
	FWildfireTerrain Window;
	FFireGrid Fire;
	TArray<TUniquePtr<FWildfireUnit>> Units;
	TArray<EUnitType> Fleet;
	TArray<int32> Nvec;
	FRandomStream UnitRng;
	FRandomStream WeatherRng;

	TArray<float> Threat;
	TArray<float> ArrivalMin;
	float ThreatComputedAt = 0.f;
	// Short-horizon arrival field recomputed every minute for the unit scripts' safety (LCES):
	// follows spot fires and moisture changes that the decision-time threat map has not seen yet.
	TArray<float> NearArrival;
	TArray<float> NearThreatScratch;
	float NearArrivalAt = 0.f;
	void RefreshNearArrival();
	TArray<float> SeenTime;
	TArray<uint8> KnownState; // what the commander believes (partial observability)

	float Now = 0.f;
	int32 Decision = 0;
	int32 MinutesIntoDecision = 0;
	float WindSpeed = 0.f;
	float WindFrom = 0.f;
	bool bWindShifted = false;
	float ForecastSpeed = 0.f;
	float ForecastFrom = 0.f;
	TArray<float> PendingIgnitionAt; // episode minute of fires still to start (same order as Scenario.Ignitions)

	// Accumulated over the current decision.
	double DecisionValueLost = 0.0;
	double DecisionFlightMin = 0.0;
	int32 DecisionCrewsCaught = 0;

	FWildfireInfo Totals;
	bool bReady = false;
	bool bEpisodeOver = false;
	TArray<int32> LastChanged;
	TArray<FSimEvent> LastEventsList;
	TArray<FSimEvent> InjectedEvents; // from live control, reported with the next minute
};
