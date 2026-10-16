// TCP side of the Python bridge inside Unreal: listens on 127.0.0.1:<port>, accepts one Python client,
// feeds bytes to wf::MessageReader and answers through the same wf::BridgeSession that the headless
// wf_core_server uses — so Unreal and the tests run literally the same request handler.
//
// Polled from the game thread (AWildfireSimActor::Tick): no extra threads, the simulation is never touched
// concurrently. Reads are non-blocking (only what HasPendingData reports); replies are sent in full.
#pragma once

#include "CoreMinimal.h"

#include "WfProtocol.h"

class FSocket;

class FWildfireBridgeServer
{
public:
	explicit FWildfireBridgeServer(wf::BridgeSession& InSession) : Session(InSession) {}
	~FWildfireBridgeServer() { Stop(); }

	bool Start(int32 Port);
	void Stop();

	// Handle every complete request that has arrived; returns the commands handled this call ("reset", "step"...).
	// MaxRequests bounds the work per frame so rendering stays responsive while Python trains.
	TArray<FString> Poll(int32 MaxRequests);

	bool IsListening() const { return Listener != nullptr; }
	bool HasClient() const { return Client != nullptr; }
	int32 GetPort() const { return BoundPort; }

private:
	void CloseClient();
	bool SendAll(const std::string& Bytes);

	wf::BridgeSession& Session;
	wf::MessageReader Reader;
	FSocket* Listener = nullptr;
	FSocket* Client = nullptr;
	int32 BoundPort = 0;
};
