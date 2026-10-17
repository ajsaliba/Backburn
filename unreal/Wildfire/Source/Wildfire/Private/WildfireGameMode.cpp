#include "WildfireGameMode.h"

#include "EngineUtils.h"
#include "HAL/PlatformMisc.h"
#include "Misc/CommandLine.h"
#include "Misc/Paths.h"
#include "TimerManager.h"
#include "UnrealClient.h"
#if WITH_EDITOR
#include "ShaderCompiler.h"
#endif
#include "Misc/Parse.h"
#include "Wildfire.h"
#include "WildfireCameraPawn.h"
#include "WildfireHUD.h"
#include "WildfirePlayerController.h"
#include "WildfireSimSettings.h"
#include "WildfireSimSubsystem.h"
#include "WildfireWorld.h"

namespace
{
	/** Automated screenshot runs must not react to whoever is at the keyboard (the window takes focus on start). */
	void IgnoreInput(UWorld* World)
	{
		if (APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr)
		{
			PC->DisableInput(PC);
			if (APawn* Pawn = PC->GetPawn())
			{
				Pawn->DisableInput(PC);
			}
		}
	}
}

AWildfireGameMode::AWildfireGameMode()
{
	DefaultPawnClass = AWildfireCameraPawn::StaticClass();
	PlayerControllerClass = AWildfirePlayerController::StaticClass();
	HUDClass = AWildfireHUD::StaticClass();
}

void AWildfireGameMode::StartPlay()
{
	// The view must exist (and listen) before the first episode starts.
	bool bHasWorldActor = false;
	for (TActorIterator<AWildfireWorld> It(GetWorld()); It; ++It)
	{
		bHasWorldActor = true;
	}
	if (!bHasWorldActor)
	{
		GetWorld()->SpawnActor<AWildfireWorld>();
	}
	Super::StartPlay();

	UWildfireSimSubsystem* Sim = GetWorld()->GetSubsystem<UWildfireSimSubsystem>();
	if (!Sim || Sim->HasEpisode())
	{
		return;
	}
	const UWildfireSimSettings* Settings = UWildfireSimSettings::Get();
	FWildfireScenarioRequest Request;
	Request.TileId = Settings->StartTile;
	Request.Seed = Settings->StartSeed;
	Request.Variation = 0; // the viewer shows the real map, not a training-randomised one
	FParse::Value(FCommandLine::Get(), TEXT("WildfireTile="), Request.TileId);
	FParse::Value(FCommandLine::Get(), TEXT("WildfireSeed="), Request.Seed);
	float Hour = -1.f;
	if (FParse::Value(FCommandLine::Get(), TEXT("WildfireHour="), Hour))
	{
		Request.StartHour = Hour;
	}
	FParse::Value(FCommandLine::Get(), TEXT("WildfireWind="), Request.WindSpeedMps);
	FParse::Value(FCommandLine::Get(), TEXT("WildfireWindFrom="), Request.WindFromDeg);
	FParse::Value(FCommandLine::Get(), TEXT("WildfireMoisture="), Request.MoistureClass);
	FString CommanderId;
	if (FParse::Value(FCommandLine::Get(), TEXT("WildfireCommander="), CommanderId))
	{
		for (int32 K = 0; K <= (int32)EWildfireCommander::Manual; ++K)
		{
			if (Wildfire::CommanderId((EWildfireCommander)K) == CommanderId)
			{
				Sim->SetCommander((EWildfireCommander)K);
			}
		}
	}
	if (!Sim->StartEpisode(Request))
	{
		UE_LOG(LogWildfire, Warning, TEXT("Start tile '%s' failed: falling back to a synthetic map"), *Request.TileId);
		Request.TileId = TEXT("synthetic");
		Sim->StartEpisode(Request);
	}
	float Speed = 0.f;
	if (FParse::Value(FCommandLine::Get(), TEXT("WildfireSpeed="), Speed))
	{
		Sim->SetSpeed(Speed);
	}

	// Automated screenshots for visual checks.
	float Every = 20.f;
	FParse::Value(FCommandLine::Get(), TEXT("WildfireShots="), ShotsWanted);
	FParse::Value(FCommandLine::Get(), TEXT("WildfireShotEvery="), Every);
	if (ShotsWanted > 0)
	{
		GetWorldTimerManager().SetTimer(ShotTimer, this, &AWildfireGameMode::TakeShot, FMath::Max(1.f, Every), true, FMath::Max(5.f, Every));
		GetWorldTimerManager().SetTimerForNextTick([this]() { IgnoreInput(GetWorld()); }); // from the first frame on
	}
}

void AWildfireGameMode::TakeShot()
{
#if WITH_EDITOR
	if (GShaderCompilingManager && GShaderCompilingManager->IsCompiling())
	{
		UE_LOG(LogWildfire, Display, TEXT("Screenshot waits: %d shader jobs left"), GShaderCompilingManager->GetNumRemainingJobs());
		return; // try again next period, once the materials are ready
	}
#endif
	IgnoreInput(GetWorld());
	if (ShotsTaken >= ShotsWanted)
	{
		FPlatformMisc::RequestExit(false, TEXT("WildfireShots done"));
		return;
	}
	const FString File = FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("Screenshots"), FString::Printf(TEXT("wildfire_%02d.png"), ShotsTaken));
	FScreenshotRequest::RequestScreenshot(File, true, false);
	const UWildfireSimSubsystem* Sim = GetWorld()->GetSubsystem<UWildfireSimSubsystem>();
	UE_LOG(LogWildfire, Display, TEXT("Screenshot %s at sim minute %.0f, %.0f fps"), *File, Sim && Sim->HasEpisode() ? Sim->GetSimulation()->GetNow() : -1.f,
		1.f / FMath::Max(1e-3f, GetWorld()->GetDeltaSeconds()));
	if (APlayerController* PC = GetWorld()->GetFirstPlayerController(); PC && PC->PlayerCameraManager)
	{
		UE_LOG(LogWildfire, Display, TEXT("  camera at %s looking %s, view target %s"), *PC->PlayerCameraManager->GetCameraLocation().ToString(),
			*PC->PlayerCameraManager->GetCameraRotation().ToString(), *GetNameSafe(PC->GetViewTarget()));
	}
	++ShotsTaken;
}
