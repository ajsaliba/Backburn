#include "WildfireSimSubsystem.h"

#include "Async/Future.h"
#include "Bridge/WildfireBridge.h"
#include "Containers/Queue.h"
#include "Engine/World.h"
#include "WildfireLog.h"
#include "WildfireSimSettings.h"

#include <atomic>

// ------------------------------------------------------------------- live bridge plumbing

struct FWildfireLiveReply
{
	FString Json;
	TArray<uint8> Binary;
};

/** One request from the Python client, answered later on the game thread. */
struct FWildfireLiveRequest
{
	TSharedPtr<FJsonObject> Json;
	TPromise<FWildfireLiveReply> Promise;
	bool bAnswered = false;

	void Answer(FString InJson, TArray<uint8> InBinary = {})
	{
		if (!bAnswered)
		{
			bAnswered = true;
			Promise.SetValue(FWildfireLiveReply{MoveTemp(InJson), MoveTemp(InBinary)});
		}
	}
};

/** Requests from connection threads to the game thread. */
struct FWildfireLiveQueue
{
	TQueue<TSharedPtr<FWildfireLiveRequest, ESPMode::ThreadSafe>, EQueueMode::Mpsc> Requests;
	FCriticalSection Lock;
	bool bClosed = false;
};

namespace
{
	/** Bridge handler of the viewer: forwards each request to the game thread and waits for the answer. */
	class FLiveHandler final : public IWildfireBridgeHandler
	{
	public:
		explicit FLiveHandler(TSharedPtr<FWildfireLiveQueue, ESPMode::ThreadSafe> InQueue) : Queue(MoveTemp(InQueue)) {}

		virtual FString Handle(const TSharedPtr<FJsonObject>& Request, TArray<uint8>& OutBinary) override
		{
			TSharedPtr<FWildfireLiveRequest, ESPMode::ThreadSafe> Item = MakeShared<FWildfireLiveRequest, ESPMode::ThreadSafe>();
			Item->Json = Request;
			TFuture<FWildfireLiveReply> Future = Item->Promise.GetFuture();
			{
				FScopeLock Guard(&Queue->Lock);
				if (Queue->bClosed)
				{
					return Wildfire::Bridge::ErrorReply(TEXT("the viewer is shutting down"));
				}
				Queue->Requests.Enqueue(Item);
			}
			FWildfireLiveReply Reply = Future.Get();
			OutBinary = MoveTemp(Reply.Binary);
			return Reply.Json;
		}

	private:
		TSharedPtr<FWildfireLiveQueue, ESPMode::ThreadSafe> Queue;
	};
}

// ---------------------------------------------------------------------------- subsystem

UWildfireSimSubsystem::UWildfireSimSubsystem() = default;
UWildfireSimSubsystem::~UWildfireSimSubsystem() = default;

bool UWildfireSimSubsystem::ShouldCreateSubsystem(UObject* Outer) const
{
	const UWorld* World = Cast<UWorld>(Outer);
	return World && (World->WorldType == EWorldType::Game || World->WorldType == EWorldType::PIE) && Super::ShouldCreateSubsystem(Outer);
}

void UWildfireSimSubsystem::Initialize(FSubsystemCollectionBase& Collection)
{
	Super::Initialize(Collection);
	const UWildfireSimSettings* Settings = UWildfireSimSettings::Get();
	Sim = MakeUnique<FWildfireSimulation>(Settings->Model);
	MinutesPerSecond = Settings->SimMinutesPerSecond;
	SetCommander(Settings->StartCommander);

	LiveQueue = MakeShared<FWildfireLiveQueue, ESPMode::ThreadSafe>();
	if (Settings->bBridgeInViewer)
	{
		TSharedPtr<FWildfireLiveQueue, ESPMode::ThreadSafe> Queue = LiveQueue;
		Bridge = MakeShared<FWildfireBridgeServer>(Settings->BridgePort, [Queue]() -> TSharedPtr<IWildfireBridgeHandler>
		{
			return MakeShared<FLiveHandler>(Queue);
		});
		Bridge->Start();
	}
}

void UWildfireSimSubsystem::Deinitialize()
{
	// Unblock every waiting Python request before joining the bridge threads.
	if (LiveQueue.IsValid())
	{
		FScopeLock Guard(&LiveQueue->Lock);
		LiveQueue->bClosed = true;
		TSharedPtr<FWildfireLiveRequest, ESPMode::ThreadSafe> Item;
		while (LiveQueue->Requests.Dequeue(Item))
		{
			Item->Answer(Wildfire::Bridge::ErrorReply(TEXT("the viewer closed")));
		}
	}
	if (PendingStep.IsValid())
	{
		PendingStep->Answer(Wildfire::Bridge::ErrorReply(TEXT("the viewer closed")));
		PendingStep.Reset();
	}
	Bridge.Reset();
	Sim.Reset();
	Super::Deinitialize();
}

TStatId UWildfireSimSubsystem::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UWildfireSimSubsystem, STATGROUP_Tickables);
}

bool UWildfireSimSubsystem::StartEpisode(const FWildfireScenarioRequest& InRequest)
{
	FString Error;
	if (!Sim->Reset(InRequest, Error))
	{
		UE_LOG(LogWildfireSim, Error, TEXT("Cannot start episode: %s"), *Error);
		return false;
	}
	Request = InRequest;
	if (Commander)
	{
		Commander->Reset(Request.Seed);
	}
	if (PendingStep.IsValid())
	{
		PendingStep->Answer(Wildfire::Bridge::ErrorReply(TEXT("episode restarted")));
		PendingStep.Reset();
	}
	bExternalActionReady = false;
	Accumulator = 0.f;
	bDecisionOpen = false;
	StepRequests = 0;
	LastResult = FWildfireStepResult();
	LastResult.Info = Sim->GetInfo();
	LastSavedPath.Reset();

	// Manual orders start as "stand down" for every slot.
	Manual.Reset();
	for (const TUniquePtr<FWildfireUnit>& U : Sim->GetUnits())
	{
		Manual.Add(U->OrderSector);
		Manual.Add(U->OrderMode);
	}
	SnapshotUnits(true);

	Recorder = FEpisodeRecorder();
	if (UWildfireSimSettings::Get()->bRecordEpisodes)
	{
		const FString Policy = CommanderKind == EWildfireCommander::External && !ExternalRecordPolicy.IsEmpty()
			? ExternalRecordPolicy : Wildfire::CommanderId(CommanderKind);
		Recorder.Begin(*Sim, Policy);
	}
	OnEpisodeStarted.Broadcast();
	return true;
}

bool UWildfireSimSubsystem::RestartWithSeed(int32 Seed)
{
	FWildfireScenarioRequest R = Request;
	R.Seed = Seed;
	return StartEpisode(R);
}

void UWildfireSimSubsystem::SetCommander(EWildfireCommander Kind)
{
	CommanderKind = Kind;
	Commander = Wildfire::MakeCommander(Kind);
	if (Commander)
	{
		Commander->Reset(Request.Seed);
	}
}

void UWildfireSimSubsystem::SetSpeed(float InMinutesPerSecond)
{
	MinutesPerSecond = FMath::Clamp(InMinutesPerSecond, 0.1f, 120.f);
}

void UWildfireSimSubsystem::StepOneDecision()
{
	if (bPaused)
	{
		++StepRequests;
	}
}

bool UWildfireSimSubsystem::IgniteCell(int32 Row, int32 Col)
{
	if (!HasEpisode() || !Sim->IgniteCell(Row, Col))
	{
		return false;
	}
	OnMinute.Broadcast({Row * Wildfire::MapCells + Col});
	return true;
}

void UWildfireSimSubsystem::SetWind(float SpeedMps, float FromDeg)
{
	if (HasEpisode())
	{
		Sim->SetWind(SpeedMps, FromDeg);
	}
}

void UWildfireSimSubsystem::ShiftWind(float DeltaDeg)
{
	if (HasEpisode())
	{
		Sim->ShiftWind(DeltaDeg);
	}
}

void UWildfireSimSubsystem::SetManualOrder(int32 Slot, int32 Sector, int32 Mode)
{
	if (Manual.IsValidIndex(2 * Slot + 1))
	{
		Manual[2 * Slot] = Sector;
		Manual[2 * Slot + 1] = Mode;
	}
}

FString UWildfireSimSubsystem::SaveEpisode()
{
	LastSavedPath = Recorder.Save(FEpisodeRecorder::DefaultDirectory());
	return LastSavedPath;
}

FVector2D UWildfireSimSubsystem::UnitPositionM(int32 Slot) const
{
	if (!CurrPos.IsValidIndex(Slot))
	{
		return FVector2D::ZeroVector;
	}
	return FMath::Lerp(PrevPos[Slot], CurrPos[Slot], FMath::Clamp(Accumulator, 0.f, 1.f));
}

bool UWildfireSimSubsystem::IsWaitingForExternal() const
{
	return CommanderKind == EWildfireCommander::External && HasEpisode() && !Sim->IsEpisodeOver() && !bDecisionOpen && !bExternalActionReady;
}

int32 UWildfireSimSubsystem::BridgeClients() const
{
	return Bridge.IsValid() ? Bridge->NumConnections() : 0;
}

void UWildfireSimSubsystem::SnapshotUnits(bool bResetPrevious)
{
	const auto& Units = Sim->GetUnits();
	CurrPos.SetNum(Units.Num());
	for (int32 I = 0; I < Units.Num(); ++I)
	{
		CurrPos[I] = Units[I]->Pos;
	}
	if (bResetPrevious || PrevPos.Num() != CurrPos.Num())
	{
		PrevPos = CurrPos;
	}
}

// ------------------------------------------------------------------------------- the loop

void UWildfireSimSubsystem::Tick(float DeltaTime)
{
	ProcessBridgeRequests();
	if (!HasEpisode() || Sim->IsEpisodeOver())
	{
		return;
	}

	if (bPaused)
	{
		// Paused: play whole decisions on request only.
		while (StepRequests > 0 && !Sim->IsEpisodeOver())
		{
			BeginDecisionIfNeeded();
			if (!bDecisionOpen)
			{
				break; // waiting for the Python commander
			}
			do
			{
				PlayMinute();
			} while (!Sim->IsDecisionComplete());
			EndDecision();
			--StepRequests;
		}
		Accumulator = 0.f;
		return;
	}

	Accumulator += DeltaTime * MinutesPerSecond;
	for (int32 Guard = 0; Accumulator >= 1.f && Guard < 30; ++Guard)
	{
		BeginDecisionIfNeeded();
		if (!bDecisionOpen)
		{
			Accumulator = FMath::Min(Accumulator, 0.999f); // waiting for an action
			return;
		}
		PlayMinute();
		Accumulator -= 1.f;
		if (Sim->IsDecisionComplete())
		{
			EndDecision();
		}
		if (Sim->IsEpisodeOver())
		{
			Accumulator = 0.f;
			return;
		}
	}
	Accumulator = FMath::Min(Accumulator, 0.999f); // never fall behind more than a frame's worth
}

void UWildfireSimSubsystem::BeginDecisionIfNeeded()
{
	if (bDecisionOpen)
	{
		return;
	}
	TArray<int32> Action;
	switch (CommanderKind)
	{
	case EWildfireCommander::External:
		if (!bExternalActionReady)
		{
			return;
		}
		Action = ExternalAction;
		bExternalActionReady = false;
		break;
	case EWildfireCommander::Manual:
		Action = Manual;
		break;
	default:
		Action = Commander ? Commander->Act(*Sim) : Manual;
		break;
	}
	Sim->ApplyAction(Action);
	bDecisionOpen = true;
}

void UWildfireSimSubsystem::PlayMinute()
{
	PrevPos = CurrPos;
	Sim->AdvanceMinute();
	SnapshotUnits(false);
	Recorder.RecordMinute(*Sim);
	OnMinute.Broadcast(Sim->LastChangedCells());
}

void UWildfireSimSubsystem::EndDecision()
{
	LastResult = Sim->FinishDecision();
	bDecisionOpen = false;
	OnDecision.Broadcast(LastResult);
	if (PendingStep.IsValid())
	{
		ReplyExternalStep(LastResult);
	}
	if (Sim->IsEpisodeOver())
	{
		UE_LOG(LogWildfireSim, Display, TEXT("Episode over (%s): %.1f ha burned, value lost %.0f, return %.3f"),
			LastResult.bTerminated ? TEXT("fire out") : TEXT("6 h limit"), LastResult.Info.BurnedHa, LastResult.Info.ValueLost,
			LastResult.Info.EpisodeReturn);
		if (UWildfireSimSettings::Get()->bRecordEpisodes)
		{
			SaveEpisode();
		}
		OnEpisodeEnded.Broadcast(LastResult.Info);
	}
}

void UWildfireSimSubsystem::ReplyExternalStep(const FWildfireStepResult& Result)
{
	TArray<uint8> Binary;
	const FString Json = Wildfire::Bridge::StepReply(*Sim, Result, Binary);
	PendingStep->Answer(Json, MoveTemp(Binary));
	PendingStep.Reset();
}

void UWildfireSimSubsystem::ProcessBridgeRequests()
{
	using namespace Wildfire::Bridge;
	TSharedPtr<FWildfireLiveRequest, ESPMode::ThreadSafe> Item;
	while (LiveQueue.IsValid() && LiveQueue->Requests.Dequeue(Item))
	{
		const FString Cmd = Item->Json->GetStringField(TEXT("cmd"));
		if (Cmd == TEXT("hello"))
		{
			Item->Answer(ToString(HelloJson(*Sim)));
		}
		else if (Cmd == TEXT("reset"))
		{
			ExternalRecordPolicy.Reset();
			Item->Json->TryGetStringField(TEXT("record"), ExternalRecordPolicy);
			SetCommander(EWildfireCommander::External);
			if (StartEpisode(ParseReset(Item->Json)))
			{
				TArray<uint8> Binary;
				const FString Json = ResetReply(*Sim, Binary);
				Item->Answer(Json, MoveTemp(Binary));
			}
			else
			{
				Item->Answer(ErrorReply(TEXT("reset failed, see the viewer's log")));
			}
		}
		else if (Cmd == TEXT("step"))
		{
			const TArray<TSharedPtr<FJsonValue>>* Values = nullptr;
			if (!HasEpisode() || Sim->IsEpisodeOver())
			{
				Item->Answer(ErrorReply(TEXT("no running episode: call reset")));
			}
			else if (PendingStep.IsValid())
			{
				Item->Answer(ErrorReply(TEXT("a step is already in progress")));
			}
			else if (!Item->Json->TryGetArrayField(TEXT("action"), Values))
			{
				Item->Answer(ErrorReply(TEXT("step needs an action array")));
			}
			else
			{
				if (CommanderKind != EWildfireCommander::External)
				{
					SetCommander(EWildfireCommander::External);
				}
				ExternalAction.Reset();
				for (const TSharedPtr<FJsonValue>& V : *Values)
				{
					ExternalAction.Add((int32)V->AsNumber());
				}
				bExternalActionReady = true;
				PendingStep = Item; // answered when the 5 minutes have been played
			}
		}
		else if (Cmd == TEXT("save_episode"))
		{
			const FString Path = SaveEpisode();
			TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
			J->SetBoolField(TEXT("ok"), !Path.IsEmpty());
			J->SetStringField(TEXT("path"), Path);
			Item->Answer(ToString(J));
		}
		else if (Cmd == TEXT("close"))
		{
			TSharedRef<FJsonObject> J = MakeShared<FJsonObject>();
			J->SetBoolField(TEXT("ok"), true);
			Item->Answer(ToString(J));
		}
		else
		{
			Item->Answer(ErrorReply(FString::Printf(TEXT("unknown cmd '%s'"), *Cmd)));
		}
	}
}
