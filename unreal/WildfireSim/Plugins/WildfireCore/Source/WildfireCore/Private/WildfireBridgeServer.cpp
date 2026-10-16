#include "WildfireBridgeServer.h"

#include "Common/TcpSocketBuilder.h"
#include "Interfaces/IPv4/IPv4Address.h"
#include "Interfaces/IPv4/IPv4Endpoint.h"
#include "Sockets.h"
#include "SocketSubsystem.h"
#include "WildfireCoreModule.h"

bool FWildfireBridgeServer::Start(int32 Port)
{
	Stop();
	// Loopback only: the bridge is for a Python process on the same machine, never the network.
	const FIPv4Endpoint Endpoint(FIPv4Address(127, 0, 0, 1), static_cast<uint16>(Port));
	Listener = FTcpSocketBuilder(TEXT("WildfireBridgeListener")).AsReusable().AsNonBlocking().BoundToEndpoint(Endpoint).Listening(1).Build();
	if (Listener == nullptr)
	{
		UE_LOG(LogWildfire, Error, TEXT("Bridge: could not listen on 127.0.0.1:%d (port in use?)"), Port);
		return false;
	}
	BoundPort = Port;
	UE_LOG(LogWildfire, Log, TEXT("Bridge: listening on 127.0.0.1:%d"), Port);
	return true;
}

void FWildfireBridgeServer::CloseClient()
{
	if (Client != nullptr)
	{
		Client->Close();
		ISocketSubsystem::Get(PLATFORM_SOCKETSUBSYSTEM)->DestroySocket(Client);
		Client = nullptr;
	}
	Reader = wf::MessageReader();
	Session.ClearCloseRequest();
}

void FWildfireBridgeServer::Stop()
{
	CloseClient();
	if (Listener != nullptr)
	{
		Listener->Close();
		ISocketSubsystem::Get(PLATFORM_SOCKETSUBSYSTEM)->DestroySocket(Listener);
		Listener = nullptr;
	}
}

bool FWildfireBridgeServer::SendAll(const std::string& Bytes)
{
	int32 Sent = 0;
	const int32 Total = static_cast<int32>(Bytes.size());
	while (Sent < Total)
	{
		int32 Now = 0;
		if (!Client->Send(reinterpret_cast<const uint8*>(Bytes.data()) + Sent, Total - Sent, Now) || Now <= 0)
		{
			return false;
		}
		Sent += Now;
	}
	return true;
}

TArray<FString> FWildfireBridgeServer::Poll(int32 MaxRequests)
{
	TArray<FString> Handled;
	if (Listener == nullptr)
	{
		return Handled;
	}
	if (Client == nullptr)
	{
		bool bPending = false;
		if (Listener->HasPendingConnection(bPending) && bPending)
		{
			Client = Listener->Accept(TEXT("WildfireBridgeClient"));
			if (Client != nullptr)
			{
				Client->SetNonBlocking(false);  // replies (~1 MB) are sent with blocking writes
				Client->SetNoDelay(true);
				int32 Actual = 0;
				Client->SetSendBufferSize(4 * 1024 * 1024, Actual);
				Client->SetReceiveBufferSize(4 * 1024 * 1024, Actual);
				UE_LOG(LogWildfire, Log, TEXT("Bridge: Python client connected"));
			}
		}
		return Handled;
	}

	// Read whatever has arrived (never blocks: only the bytes HasPendingData reports).
	uint32 Pending = 0;
	TArray<uint8> Buffer;
	while (Client->HasPendingData(Pending) && Pending > 0)
	{
		Buffer.SetNumUninitialized(static_cast<int32>(FMath::Min<uint32>(Pending, 1u << 20)));
		int32 Read = 0;
		if (!Client->Recv(Buffer.GetData(), Buffer.Num(), Read) || Read <= 0)
		{
			break;
		}
		Reader.Append(reinterpret_cast<const char*>(Buffer.GetData()), static_cast<size_t>(Read));
	}
	if (Client->GetConnectionState() != SCS_Connected)
	{
		UE_LOG(LogWildfire, Log, TEXT("Bridge: Python client disconnected"));
		CloseClient();
		return Handled;
	}

	std::string Header, Payload, ReplyHeader, ReplyPayload;
	while (Handled.Num() < MaxRequests && Reader.Pop(Header, Payload))
	{
		const std::string Cmd = Session.Handle(Header, Payload, ReplyHeader, ReplyPayload);
		Handled.Add(UTF8_TO_TCHAR(Cmd.c_str()));
		if (!SendAll(wf::EncodeMessage(ReplyHeader, ReplyPayload)))
		{
			UE_LOG(LogWildfire, Warning, TEXT("Bridge: send failed, dropping client"));
			CloseClient();
			break;
		}
		if (Session.CloseRequested())
		{
			CloseClient();  // "close" ends this client; the listener stays up for the next one
			break;
		}
	}
	return Handled;
}
