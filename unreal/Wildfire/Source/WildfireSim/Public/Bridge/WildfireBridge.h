// The bridge between this simulator and Python (Gymnasium / Stable-Baselines3), over localhost TCP.
//
// Framing: every message is a 4-byte little-endian length followed by that many bytes.
// The client sends JSON requests; the server answers with one JSON message, and when the JSON has
// "binary": N it is followed by one binary message of N bytes holding the observation:
//     float32 grid[14 * 128 * 128] | float32 vec[85] | uint8 mask[sum(nvec)]
//
// Requests: hello | reset {seed, tile, split, start_hour, wind_speed, wind_from, moisture,
//           ignition:[row,col], num_fires, alarm_delay, variation, allow_test, record}
//           | step {action:[...]} | save_episode {dir} | close
//
// Two kinds of server use the same protocol:
//   * headless (UWildfireServerCommandlet): every connection gets its own simulation and thread,
//     so ~10 Python workers can share one process;
//   * live (the viewer): the connection drives the simulation you are watching, and "step" replies
//     after the 5 minutes have been played on screen.
// Only 127.0.0.1 is bound: nothing is exposed to the network.

#pragma once

#include "CoreMinimal.h"
#include "Dom/JsonObject.h"
#include "Env/EpisodeRecorder.h"
#include "Env/WildfireSimulation.h"
#include "HAL/Runnable.h"

class FSocket;
class FTcpListener;
class FRunnableThread;
struct FIPv4Endpoint;

namespace Wildfire::Bridge
{
	/** JSON request -> scenario request (missing keys = sample). */
	WILDFIRESIM_API FWildfireScenarioRequest ParseReset(const TSharedPtr<FJsonObject>& Json);

	/** The info dictionary of env.step. */
	WILDFIRESIM_API TSharedRef<FJsonObject> InfoJson(const FWildfireSimulation& Sim, const FWildfireStepResult* Step);

	/** Observation bytes in the documented layout. */
	WILDFIRESIM_API void ObservationBytes(const FWildfireSimulation& Sim, TArray<uint8>& Out);

	/** The resolved scenario (answer part of "reset"). */
	WILDFIRESIM_API TSharedRef<FJsonObject> ScenarioJson(const FWildfireScenario& Scenario);

	/** {"ok": false, "error": Message}. */
	WILDFIRESIM_API FString ErrorReply(const FString& Message);

	/** The reply to a finished "step", with the observation bytes in OutBinary. */
	WILDFIRESIM_API FString StepReply(const FWildfireSimulation& Sim, const FWildfireStepResult& Result, TArray<uint8>& OutBinary);

	/** The reply to a "reset", with the observation bytes in OutBinary. */
	WILDFIRESIM_API FString ResetReply(const FWildfireSimulation& Sim, TArray<uint8>& OutBinary);

	/** Contract description (answer to "hello"). */
	WILDFIRESIM_API TSharedRef<FJsonObject> HelloJson(const FWildfireSimulation& Sim);

	WILDFIRESIM_API FString ToString(const TSharedRef<FJsonObject>& Json);
}

/** Answers one request. Implementations: a private simulation (headless) or the viewer's simulation (live). */
class WILDFIRESIM_API IWildfireBridgeHandler
{
public:
	virtual ~IWildfireBridgeHandler() = default;
	/** Returns the JSON reply; OutBinary is sent after it when not empty. Called on the connection thread. */
	virtual FString Handle(const TSharedPtr<FJsonObject>& Request, TArray<uint8>& OutBinary) = 0;
};

/** Headless handler: owns one simulation, runs on the connection's thread. */
class WILDFIRESIM_API FWildfireHeadlessSession final : public IWildfireBridgeHandler
{
public:
	explicit FWildfireHeadlessSession(const FWildfireConfig& Config);
	virtual FString Handle(const TSharedPtr<FJsonObject>& Request, TArray<uint8>& OutBinary) override;

private:
	FWildfireSimulation Sim;
	FEpisodeRecorder Recorder;
};

/** The TCP server: accepts connections and gives each one a thread and a handler. */
class WILDFIRESIM_API FWildfireBridgeServer
{
public:
	using FHandlerFactory = TFunction<TSharedPtr<IWildfireBridgeHandler>()>;

	FWildfireBridgeServer(int32 InPort, FHandlerFactory InFactory);
	~FWildfireBridgeServer();

	bool Start();
	void Stop();
	bool IsRunning() const { return Listener.IsValid(); }
	int32 GetPort() const { return Port; }
	int32 NumConnections() const;

private:
	class FConnection;
	bool OnAccepted(FSocket* Socket, const FIPv4Endpoint& Endpoint);

	int32 Port = 7777;
	FHandlerFactory Factory;
	TUniquePtr<FTcpListener> Listener;
	mutable FCriticalSection Lock;
	TArray<TSharedPtr<FConnection>> Connections;
};
