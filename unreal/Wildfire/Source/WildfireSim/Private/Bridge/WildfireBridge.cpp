#include "Bridge/WildfireBridge.h"

#include "Common/TcpListener.h"
#include "HAL/RunnableThread.h"
#include "Interfaces/IPv4/IPv4Address.h"
#include "Interfaces/IPv4/IPv4Endpoint.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "SocketSubsystem.h"
#include "Sockets.h"
#include "WildfireLog.h"

#include <atomic>

namespace
{
	constexpr uint32 MaxMessageBytes = 64u * 1024u * 1024u;

	bool RecvAll(FSocket* Socket, uint8* Data, int32 Size)
	{
		int32 Got = 0;
		while (Got < Size)
		{
			int32 Read = 0;
			if (!Socket->Recv(Data + Got, Size - Got, Read) || Read <= 0)
			{
				return false;
			}
			Got += Read;
		}
		return true;
	}

	bool SendAll(FSocket* Socket, const uint8* Data, int32 Size)
	{
		int32 Done = 0;
		while (Done < Size)
		{
			int32 Sent = 0;
			if (!Socket->Send(Data + Done, Size - Done, Sent) || Sent <= 0)
			{
				return false;
			}
			Done += Sent;
		}
		return true;
	}

	bool SendMessage(FSocket* Socket, const uint8* Data, int32 Size)
	{
		uint8 Header[4];
		const uint32 Len = (uint32)Size;
		Header[0] = Len & 0xFF;
		Header[1] = (Len >> 8) & 0xFF;
		Header[2] = (Len >> 16) & 0xFF;
		Header[3] = (Len >> 24) & 0xFF;
		return SendAll(Socket, Header, 4) && (Size == 0 || SendAll(Socket, Data, Size));
	}

	TArray<TSharedPtr<FJsonValue>> NumberArray(const TArray<int32>& Values)
	{
		TArray<TSharedPtr<FJsonValue>> Out;
		for (int32 V : Values)
		{
			Out.Add(MakeShared<FJsonValueNumber>(V));
		}
		return Out;
	}
}

// --------------------------------------------------------------------------------------- protocol

namespace Wildfire::Bridge
{
	FString ErrorReply(const FString& Message)
	{
		TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
		J->SetBoolField(TEXT("ok"), false);
		J->SetStringField(TEXT("error"), Message);
		return ToString(J);
	}

	FString ResetReply(const FWildfireSimulation& Sim, TArray<uint8>& OutBinary)
	{
		ObservationBytes(Sim, OutBinary);
		TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
		J->SetBoolField(TEXT("ok"), true);
		J->SetNumberField(TEXT("binary"), OutBinary.Num());
		J->SetObjectField(TEXT("info"), InfoJson(Sim, nullptr));
		J->SetObjectField(TEXT("scenario"), ScenarioJson(Sim.GetScenario()));
		return ToString(J);
	}

	FString StepReply(const FWildfireSimulation& Sim, const FWildfireStepResult& R, TArray<uint8>& OutBinary)
	{
		ObservationBytes(Sim, OutBinary);
		TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
		J->SetBoolField(TEXT("ok"), true);
		J->SetNumberField(TEXT("reward"), R.Reward);
		J->SetBoolField(TEXT("terminated"), R.bTerminated);
		J->SetBoolField(TEXT("truncated"), R.bTruncated);
		J->SetNumberField(TEXT("binary"), OutBinary.Num());
		J->SetObjectField(TEXT("info"), InfoJson(Sim, &R));
		return ToString(J);
	}

	TSharedRef<FJsonObject> ScenarioJson(const FWildfireScenario& S)
	{
		TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
		J->SetStringField(TEXT("tile"), S.TileId);
		J->SetStringField(TEXT("split"), S.Split);
		J->SetNumberField(TEXT("seed"), S.Seed);
		J->SetNumberField(TEXT("start_hour"), S.StartHour);
		J->SetNumberField(TEXT("wind_speed"), S.WindSpeedMps);
		J->SetNumberField(TEXT("wind_from"), S.WindFromDeg);
		J->SetNumberField(TEXT("moisture"), S.MoistureClass);
		J->SetBoolField(TEXT("hot_dry_wind"), S.bHotDryWind);
		J->SetNumberField(TEXT("alarm_delay"), S.AlarmDelayMin);
		J->SetNumberField(TEXT("rotation"), S.Rotation);
		J->SetBoolField(TEXT("flip"), S.bFlip);
		J->SetBoolField(TEXT("dip_site_assumed"), S.bDipSiteAssumed);
		TArray<TSharedPtr<FJsonValue>> Ign;
		for (const FIntPoint& P : S.Ignitions)
		{
			Ign.Add(MakeShared<FJsonValueArray>(NumberArray({P.X, P.Y})));
		}
		J->SetArrayField(TEXT("ignitions"), Ign);
		return J;
	}

	FString ToString(const TSharedRef<FJsonObject>& Json)
	{
		FString Out;
		TSharedRef<TJsonWriter<TCHAR, TCondensedJsonPrintPolicy<TCHAR>>> Writer =
			TJsonWriterFactory<TCHAR, TCondensedJsonPrintPolicy<TCHAR>>::Create(&Out);
		FJsonSerializer::Serialize(Json, Writer);
		return Out;
	}

	FWildfireScenarioRequest ParseReset(const TSharedPtr<FJsonObject>& J)
	{
		FWildfireScenarioRequest R;
		double Number = 0.0;
		FString Text;
		if (J->TryGetNumberField(TEXT("seed"), Number)) R.Seed = (int32)Number;
		if (J->TryGetStringField(TEXT("tile"), Text)) R.TileId = Text;
		if (J->TryGetStringField(TEXT("split"), Text)) R.Split = Text;
		if (J->TryGetNumberField(TEXT("start_hour"), Number)) R.StartHour = (float)Number;
		if (J->TryGetNumberField(TEXT("wind_speed"), Number)) R.WindSpeedMps = (float)Number;
		if (J->TryGetNumberField(TEXT("wind_from"), Number)) R.WindFromDeg = (float)Number;
		if (J->TryGetNumberField(TEXT("moisture"), Number)) R.MoistureClass = (int32)Number;
		if (J->TryGetNumberField(TEXT("num_fires"), Number)) R.NumFires = (int32)Number;
		if (J->TryGetNumberField(TEXT("alarm_delay"), Number)) R.AlarmDelayMin = (float)Number;
		if (J->TryGetNumberField(TEXT("variation"), Number)) R.Variation = (int32)Number;
		J->TryGetBoolField(TEXT("allow_test"), R.bAllowTestTiles);
		const TArray<TSharedPtr<FJsonValue>>* Ign = nullptr;
		if (J->TryGetArrayField(TEXT("ignition"), Ign) && Ign->Num() == 2)
		{
			R.IgnitionRowCol = FIntPoint((int32)(*Ign)[0]->AsNumber(), (int32)(*Ign)[1]->AsNumber());
		}
		return R;
	}

	TSharedRef<FJsonObject> InfoJson(const FWildfireSimulation& Sim, const FWildfireStepResult* Step)
	{
		const FWildfireInfo& I = Sim.GetInfo();
		TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
		J->SetNumberField(TEXT("burned_ha"), I.BurnedHa);
		J->SetNumberField(TEXT("value_lost"), I.ValueLost);
		J->SetNumberField(TEXT("water_used_L"), I.WaterUsedL);
		J->SetNumberField(TEXT("flight_min"), I.FlightMin);
		J->SetNumberField(TEXT("crew_min"), I.CrewMin);
		J->SetBoolField(TEXT("fire_out"), I.bFireOut);
		J->SetNumberField(TEXT("crews_caught"), I.CrewsCaught);
		J->SetNumberField(TEXT("spot_fires"), I.SpotFires);
		J->SetNumberField(TEXT("burning_ha"), I.BurningHa);
		J->SetNumberField(TEXT("burning_at_cutoff_ha"), I.BurningAtCutoffHa);
		J->SetNumberField(TEXT("value_at_risk_at_cutoff"), I.ValueAtRiskAtCutoff);
		J->SetNumberField(TEXT("t"), Sim.GetNow());
		J->SetNumberField(TEXT("decision"), Sim.DecisionIndex());
		J->SetNumberField(TEXT("hour"), Sim.HourOfDay());
		if (Step)
		{
			TSharedRef<FJsonObject> Terms = MakeShared<FJsonObject>();
			Terms->SetNumberField(TEXT("value_lost"), Step->ValueLostTerm);
			Terms->SetNumberField(TEXT("crew_caught"), Step->CrewTerm);
			Terms->SetNumberField(TEXT("heli_flight_min"), Step->FlightTerm);
			Terms->SetNumberField(TEXT("fire_out_bonus"), Step->FireOutTerm);
			J->SetObjectField(TEXT("reward_terms"), Terms);
		}
		TArray<TSharedPtr<FJsonValue>> Units;
		for (const TUniquePtr<FWildfireUnit>& U : Sim.GetUnits())
		{
			TSharedRef<FJsonObject> UJ = MakeShared<FJsonObject>();
			UJ->SetStringField(TEXT("id"), U->Id);
			UJ->SetStringField(TEXT("type"), Wildfire::UnitTypeName(U->Type));
			UJ->SetStringField(TEXT("status"), Wildfire::UnitStatusName(U->Status));
			UJ->SetStringField(TEXT("task"), U->TaskLabel());
			UJ->SetNumberField(TEXT("x"), U->Pos.X);
			UJ->SetNumberField(TEXT("y"), U->Pos.Y);
			UJ->SetNumberField(TEXT("water"), U->Water);
			UJ->SetNumberField(TEXT("fuel"), U->Energy);
			UJ->SetBoolField(TEXT("available"), U->bAvailable);
			TArray<TSharedPtr<FJsonValue>> Order;
			Order.Add(MakeShared<FJsonValueNumber>(U->OrderSector));
			Order.Add(MakeShared<FJsonValueString>(Wildfire::ModeName(U->Type, U->OrderMode)));
			UJ->SetArrayField(TEXT("order"), Order);
			Units.Add(MakeShared<FJsonValueObject>(UJ));
		}
		J->SetArrayField(TEXT("units"), Units);
		return J;
	}

	void ObservationBytes(const FWildfireSimulation& Sim, TArray<uint8>& Out)
	{
		FWildfireObservation Obs;
		Sim.BuildObservation(Obs);
		const int32 GridBytes = Obs.Grid.Num() * sizeof(float);
		const int32 VecBytes = Obs.Vec.Num() * sizeof(float);
		Out.SetNumUninitialized(GridBytes + VecBytes + Obs.Mask.Num());
		FMemory::Memcpy(Out.GetData(), Obs.Grid.GetData(), GridBytes);
		FMemory::Memcpy(Out.GetData() + GridBytes, Obs.Vec.GetData(), VecBytes);
		FMemory::Memcpy(Out.GetData() + GridBytes + VecBytes, Obs.Mask.GetData(), Obs.Mask.Num());
	}

	TSharedRef<FJsonObject> HelloJson(const FWildfireSimulation& Sim)
	{
		TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
		J->SetBoolField(TEXT("ok"), true);
		J->SetStringField(TEXT("simulator"), TEXT("unreal-wildfire"));
		J->SetNumberField(TEXT("contract_version"), Wildfire::ContractVersion);
		J->SetArrayField(TEXT("grid_shape"), NumberArray({Wildfire::NumChannels, Wildfire::MapCells, Wildfire::MapCells}));
		J->SetNumberField(TEXT("vec_dim"), Wildfire::VecSize(Sim.ActionNvec().Num() / 2));
		J->SetArrayField(TEXT("nvec"), NumberArray(Sim.ActionNvec()));
		int32 MaskLen = 0;
		for (int32 N : Sim.ActionNvec())
		{
			MaskLen += N;
		}
		J->SetNumberField(TEXT("mask_len"), MaskLen);
		J->SetStringField(TEXT("config_hash"), Sim.GetConfig().Hash());
		return J;
	}
}

// --------------------------------------------------------------------------------- headless session

FWildfireHeadlessSession::FWildfireHeadlessSession(const FWildfireConfig& Config)
	: Sim(Config)
{
}

FString FWildfireHeadlessSession::Handle(const TSharedPtr<FJsonObject>& Request, TArray<uint8>& OutBinary)
{
	using namespace Wildfire::Bridge;
	const FString Cmd = Request->GetStringField(TEXT("cmd"));
	if (Cmd == TEXT("hello"))
	{
		return ToString(HelloJson(Sim));
	}
	if (Cmd == TEXT("reset"))
	{
		FString Error;
		if (!Sim.Reset(ParseReset(Request), Error))
		{
			return ErrorReply(Error);
		}
		FString Policy;
		Recorder = FEpisodeRecorder();
		if (Request->TryGetStringField(TEXT("record"), Policy) && !Policy.IsEmpty())
		{
			Recorder.Begin(Sim, Policy);
		}
		return ResetReply(Sim, OutBinary);
	}
	if (Cmd == TEXT("step"))
	{
		if (!Sim.IsReady())
		{
			return ErrorReply(TEXT("call reset first"));
		}
		const TArray<TSharedPtr<FJsonValue>>* Values = nullptr;
		if (!Request->TryGetArrayField(TEXT("action"), Values))
		{
			return ErrorReply(TEXT("step needs an action array"));
		}
		TArray<int32> Action;
		for (const TSharedPtr<FJsonValue>& V : *Values)
		{
			Action.Add((int32)V->AsNumber());
		}
		FWildfireStepResult R;
		if (Recorder.IsRecording())
		{
			Sim.ApplyAction(Action);
			do
			{
				Sim.AdvanceMinute();
				Recorder.RecordMinute(Sim);
			} while (!Sim.IsDecisionComplete());
			R = Sim.FinishDecision();
		}
		else
		{
			R = Sim.Step(Action);
		}
		return StepReply(Sim, R, OutBinary);
	}
	if (Cmd == TEXT("save_episode"))
	{
		FString Dir = FEpisodeRecorder::DefaultDirectory();
		Request->TryGetStringField(TEXT("dir"), Dir);
		const FString Path = Recorder.Save(Dir);
		if (Path.IsEmpty())
		{
			return ErrorReply(TEXT("nothing recorded: pass \"record\": \"<policy>\" to reset"));
		}
		TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
		J->SetBoolField(TEXT("ok"), true);
		J->SetStringField(TEXT("path"), Path);
		return ToString(J);
	}
	if (Cmd == TEXT("close"))
	{
		TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
		J->SetBoolField(TEXT("ok"), true);
		return ToString(J);
	}
	return ErrorReply(FString::Printf(TEXT("unknown cmd '%s'"), *Cmd));
}

// ------------------------------------------------------------------------------------------ server

class FWildfireBridgeServer::FConnection final : public FRunnable
{
public:
	FConnection(FSocket* InSocket, TSharedPtr<IWildfireBridgeHandler> InHandler, int32 Index)
		: Socket(InSocket), Handler(MoveTemp(InHandler))
	{
		Socket->SetNonBlocking(false);
		Socket->SetNoDelay(true);
		Thread.Reset(FRunnableThread::Create(this, *FString::Printf(TEXT("WildfireBridge%d"), Index)));
	}

	virtual ~FConnection() override
	{
		Stop();
		if (Thread)
		{
			Thread->WaitForCompletion();
			// Delete the thread BEFORE the socket: FRunnableThread's destructor calls Stop() on us again.
			Thread.Reset();
		}
		ISocketSubsystem::Get(PLATFORM_SOCKETSUBSYSTEM)->DestroySocket(Socket);
		Socket = nullptr;
	}

	virtual uint32 Run() override
	{
		TArray<uint8> Payload;
		TArray<uint8> Binary;
		while (!bStop)
		{
			uint8 Header[4];
			if (!RecvAll(Socket, Header, 4))
			{
				break;
			}
			const uint32 Len = Header[0] | (Header[1] << 8) | (Header[2] << 16) | ((uint32)Header[3] << 24);
			if (Len > MaxMessageBytes)
			{
				UE_LOG(LogWildfireSim, Warning, TEXT("Bridge: message of %u bytes refused"), Len);
				break;
			}
			Payload.SetNumUninitialized(Len);
			if (Len > 0 && !RecvAll(Socket, Payload.GetData(), Len))
			{
				break;
			}
			const FString Text = FString(FUTF8ToTCHAR((const ANSICHAR*)Payload.GetData(), Len));
			TSharedPtr<FJsonObject> Request;
			FString Reply;
			Binary.Reset();
			bool bClose = false;
			if (!FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text), Request) || !Request.IsValid() || !Request->HasField(TEXT("cmd")))
			{
				Reply = Wildfire::Bridge::ErrorReply(TEXT("request must be a JSON object with a \"cmd\""));
			}
			else
			{
				Reply = Handler->Handle(Request, Binary);
				bClose = Request->GetStringField(TEXT("cmd")) == TEXT("close");
			}
			FTCHARToUTF8 Utf8(*Reply);
			if (!SendMessage(Socket, (const uint8*)Utf8.Get(), Utf8.Length())
				|| (Binary.Num() > 0 && !SendMessage(Socket, Binary.GetData(), Binary.Num())) || bClose)
			{
				break;
			}
		}
		bDone = true;
		return 0;
	}

	virtual void Stop() override
	{
		bStop = true;
		if (Socket)
		{
			Socket->Close();
		}
	}

	bool IsDone() const { return bDone; }

private:
	FSocket* Socket = nullptr;
	TSharedPtr<IWildfireBridgeHandler> Handler;
	TUniquePtr<FRunnableThread> Thread;
	std::atomic<bool> bStop{false};
	std::atomic<bool> bDone{false};
};

FWildfireBridgeServer::FWildfireBridgeServer(int32 InPort, FHandlerFactory InFactory)
	: Port(InPort), Factory(MoveTemp(InFactory))
{
}

FWildfireBridgeServer::~FWildfireBridgeServer()
{
	Stop();
}

bool FWildfireBridgeServer::Start()
{
	if (Listener.IsValid())
	{
		return true;
	}
	const FIPv4Endpoint Endpoint(FIPv4Address(127, 0, 0, 1), (uint16)Port);
	Listener = MakeUnique<FTcpListener>(Endpoint, FTimespan::FromMilliseconds(100), true);
	if (!Listener->IsActive())
	{
		UE_LOG(LogWildfireSim, Error, TEXT("Bridge: cannot listen on 127.0.0.1:%d (port in use?)"), Port);
		Listener.Reset();
		return false;
	}
	Listener->OnConnectionAccepted().BindRaw(this, &FWildfireBridgeServer::OnAccepted);
	UE_LOG(LogWildfireSim, Display, TEXT("Bridge listening on 127.0.0.1:%d"), Port);
	return true;
}

void FWildfireBridgeServer::Stop()
{
	Listener.Reset();
	TArray<TSharedPtr<FConnection>> Old;
	{
		FScopeLock Guard(&Lock);
		Old = MoveTemp(Connections);
		Connections.Reset();
	}
	Old.Reset(); // joins the connection threads
}

int32 FWildfireBridgeServer::NumConnections() const
{
	FScopeLock Guard(&Lock);
	int32 Count = 0;
	for (const TSharedPtr<FConnection>& C : Connections)
	{
		Count += C->IsDone() ? 0 : 1;
	}
	return Count;
}

bool FWildfireBridgeServer::OnAccepted(FSocket* Socket, const FIPv4Endpoint& Endpoint)
{
	TSharedPtr<IWildfireBridgeHandler> Handler = Factory ? Factory() : nullptr;
	if (!Handler.IsValid())
	{
		return false; // refused: the socket is closed by the listener
	}
	FScopeLock Guard(&Lock);
	Connections.RemoveAll([](const TSharedPtr<FConnection>& C) { return C->IsDone(); });
	Connections.Add(MakeShared<FConnection>(Socket, Handler, Connections.Num()));
	UE_LOG(LogWildfireSim, Log, TEXT("Bridge: client %s connected (%d open)"), *Endpoint.ToString(), Connections.Num());
	return true;
}
