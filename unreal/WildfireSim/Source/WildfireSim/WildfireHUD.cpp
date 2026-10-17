#include "WildfireHUD.h"

#include "Engine/Canvas.h"
#include "Engine/Engine.h"
#include "Camera/PlayerCameraManager.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "WildfireSimActor.h"

namespace
{
FLinearColor EventColor(const FString& Type)
{
	if (Type == TEXT("drop") || Type == TEXT("spray")) return FLinearColor(0.2f, 0.6f, 1.f);
	if (Type == TEXT("spot") || Type == TEXT("ignite")) return FLinearColor(1.f, 0.3f, 0.f);
	if (Type == TEXT("firebreak")) return FLinearColor(0.8f, 0.5f, 0.2f);
	if (Type == TEXT("caught")) return FLinearColor(1.f, 0.f, 1.f);
	return FLinearColor::White;
}
}  // namespace

void AWildfireHUD::DrawHUD()
{
	Super::DrawHUD();
	if (Sim == nullptr)
	{
		for (TActorIterator<AWildfireSimActor> It(GetWorld()); It; ++It)
		{
			Sim = *It;
			break;
		}
	}
	if (Sim == nullptr || Canvas == nullptr)
	{
		return;
	}
	const FWildfireHudData& D = Sim->GetHudData();
	// Only label points in front of the camera (screen projection of a point behind it is meaningless).
	FVector CamLoc = FVector::ZeroVector, CamDir = FVector::ForwardVector;
	if (PlayerOwner != nullptr && PlayerOwner->PlayerCameraManager != nullptr)
	{
		CamLoc = PlayerOwner->PlayerCameraManager->GetCameraLocation();
		CamDir = PlayerOwner->PlayerCameraManager->GetCameraRotation().Vector();
	}
	auto InFront = [&](const FVector& World) { return FVector::DotProduct(World - CamLoc, CamDir) > 0.0; };
	UFont* Font = GEngine->GetMediumFont();
	const FLinearColor Text(0.95f, 0.95f, 0.95f);
	float Y = 16.f;
	auto Line = [&](const FString& S, const FLinearColor& C) {
		DrawText(S, C, 16.f, Y, Font, 1.f);
		Y += 20.f;
	};

	DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.55f), 8.f, 8.f, 470.f, 236.f);
	Line(FString::Printf(TEXT("Wildfire simulator - %s"), *D.ModeText), FLinearColor(1.f, 0.6f, 0.2f));
	Line(D.StatusText, Text);
	if (!D.bReady)
	{
		Line(TEXT("No episode yet."), Text);
		return;
	}
	Line(FString::Printf(TEXT("Map %s"), *D.ScenarioText), Text);
	const int32 HH = static_cast<int32>(D.Hour);
	const int32 MM = static_cast<int32>((D.Hour - HH) * 60.f);
	Line(FString::Printf(TEXT("T+%d min   local %02d:%02d   %s x%.1f min/s%s"), D.TMin, HH, MM, D.bPaused ? TEXT("PAUSED") : TEXT("playing"),
	                     D.MinutesPerSecond, D.bDone ? TEXT("   EPISODE OVER") : TEXT("")),
	     Text);
	Line(FString::Printf(TEXT("Wind %.1f m/s from %.0f deg"), D.WindSpeed, D.WindFromDeg), Text);
	Line(FString::Printf(TEXT("Burned %.1f ha   value lost %.1f"), D.BurnedHa, D.ValueLost), Text);
	Line(FString::Printf(TEXT("%s %.3f"), D.ModeText.StartsWith(TEXT("Bridge")) ? TEXT("Last reward") : TEXT("Return"), D.EpisodeReturn), Text);
	Line(TEXT("WASD pan | Q/E turn | R/F tilt | wheel zoom | T top"), FLinearColor(0.7f, 0.7f, 0.7f));
	Line(TEXT("Space pause | +/- speed | N next | B restart | P policy | L day/night"), FLinearColor(0.7f, 0.7f, 0.7f));

	// Wind arrow (pointing where the wind blows TO; screen up = north in top view).
	const float CX = 430.f, CY = 60.f, Len = 26.f;
	const float To = FMath::DegreesToRadians(D.WindFromDeg + 180.f);
	const float EX = CX + Len * FMath::Sin(To), EY = CY - Len * FMath::Cos(To);
	DrawLine(CX - (EX - CX), CY - (EY - CY), EX, EY, FLinearColor(0.6f, 0.9f, 1.f), 3.f);
	DrawRect(FLinearColor(0.6f, 0.9f, 1.f), EX - 3.f, EY - 3.f, 6.f, 6.f);

	// Unit labels next to each unit on screen.
	for (const FWildfireHudUnit& U : D.Units)
	{
		if (!U.bVisible)
		{
			continue;
		}
		if (!InFront(U.World))
		{
			continue;
		}
		const FVector P = Project(U.World, true);
		const FString Label = FString::Printf(TEXT("%s %s | %s | water %.0f%%"), *U.Id, *U.Status, *U.Order, 100.f * U.WaterFraction);
		float TextW = 0.f, TextH = 0.f;
		GetTextSize(Label, TextW, TextH, Font, 0.8f);  // box fits the text
		DrawRect(FLinearColor(0.f, 0.f, 0.f, 0.5f), P.X + 10.f, P.Y - 10.f, TextW + 6.f, 18.f);
		DrawText(Label, FLinearColor::White, P.X + 12.f, P.Y - 9.f, Font, 0.8f);
	}
	// Event markers (drops, sprays, spot fires, firebreaks, caught crews).
	for (const FWildfireHudEvent& E : D.Events)
	{
		if (!InFront(E.World))
		{
			continue;
		}
		const FVector P = Project(E.World, true);
		const float Size = 10.f;
		DrawRect(EventColor(E.Type), P.X - Size / 2, P.Y - Size / 2, Size, Size);
	}
}
