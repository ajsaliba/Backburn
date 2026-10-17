#include "SWildfireHud.h"

#include "Styling/AppStyle.h"
#include "Styling/CoreStyle.h"
#include "Widgets/Input/SButton.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Notifications/SProgressBar.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SOverlay.h"
#include "Widgets/Text/STextBlock.h"
#include "WildfirePlayerController.h"
#include "WildfireSimSettings.h"
#include "WildfireSimSubsystem.h"

#define LOCTEXT_NAMESPACE "WildfireHud"

namespace
{
	const FLinearColor PanelColor(0.02f, 0.025f, 0.03f, 0.72f);
	const FLinearColor Accent(1.f, 0.55f, 0.15f);

	FSlateFontInfo Font(int32 Size, bool bBold = false)
	{
		return FCoreStyle::GetDefaultFontStyle(bBold ? "Bold" : "Regular", Size);
	}

	const TCHAR* Compass(float Deg)
	{
		static const TCHAR* Names[] = {TEXT("N"), TEXT("NNE"), TEXT("NE"), TEXT("ENE"), TEXT("E"), TEXT("ESE"), TEXT("SE"), TEXT("SSE"),
			TEXT("S"), TEXT("SSW"), TEXT("SW"), TEXT("WSW"), TEXT("W"), TEXT("WNW"), TEXT("NW"), TEXT("NNW")};
		return Names[(FMath::RoundToInt(Deg / 22.5f) % 16 + 16) % 16];
	}

	FString Clock(float Hour)
	{
		const int32 Minutes = FMath::FloorToInt(Hour * 60.f);
		return FString::Printf(TEXT("%02d:%02d"), (Minutes / 60) % 24, Minutes % 60);
	}

	TSharedRef<SWidget> Panel(TSharedRef<SWidget> Content)
	{
		return SNew(SBorder)
			.BorderImage(FAppStyle::GetBrush("WhiteBrush"))
			.BorderBackgroundColor(PanelColor)
			.Padding(FMargin(12.f, 8.f))
			[Content];
	}

	const UWildfireSimSubsystem* SimOf(const TWeakObjectPtr<AWildfirePlayerController>& PC)
	{
		return PC.IsValid() ? PC->GetSim() : nullptr;
	}
}

void SWildfireHud::Construct(const FArguments& InArgs)
{
	Controller = InArgs._Controller;
	TWeakObjectPtr<AWildfirePlayerController> PC = Controller;

	TSharedRef<SVerticalBox> Units = SNew(SVerticalBox);
	for (int32 Slot = 0; Slot < 6; ++Slot)
	{
		Units->AddSlot().AutoHeight().Padding(0, 2)[MakeUnitRow(Slot)];
	}

	auto Call = [PC](void (AWildfirePlayerController::*Method)())
	{
		return [PC, Method]()
		{
			if (PC.IsValid())
			{
				(PC.Get()->*Method)();
			}
		};
	};

	ChildSlot
	[
		SNew(SOverlay)
		// ---- top left: time, weather, commander
		+ SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Top).Padding(16)
		[
			Panel(SNew(SVerticalBox)
				+ SVerticalBox::Slot().AutoHeight()
				[SNew(STextBlock).Text(LOCTEXT("Title", "WILDFIRE CONTAINMENT  |  incident command")).Font(Font(13, true)).ColorAndOpacity(Accent)]
				+ SVerticalBox::Slot().AutoHeight().Padding(0, 4, 0, 0)
				[SNew(STextBlock).Text(this, &SWildfireHud::ClockText).Font(Font(12, true)).ColorAndOpacity(FLinearColor::White)]
				+ SVerticalBox::Slot().AutoHeight().Padding(0, 4, 0, 0)
				[SNew(STextBlock).Text(this, &SWildfireHud::WeatherText).Font(Font(10)).ColorAndOpacity(FLinearColor(0.85f, 0.9f, 1.f))]
				+ SVerticalBox::Slot().AutoHeight().Padding(0, 4, 0, 0)
				[SNew(STextBlock).Text(this, &SWildfireHud::CommanderText).Font(Font(10, true)).ColorAndOpacity(FLinearColor(1.f, 0.85f, 0.4f))])
		]
		// ---- top right: outcome metrics and the reward
		+ SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Top).Padding(16)
		[
			Panel(SNew(SVerticalBox)
				+ SVerticalBox::Slot().AutoHeight()
				[SNew(STextBlock).Text(LOCTEXT("Outcome", "OUTCOME")).Font(Font(11, true)).ColorAndOpacity(Accent)]
				+ SVerticalBox::Slot().AutoHeight().Padding(0, 4, 0, 0)
				[SNew(STextBlock).Text(this, &SWildfireHud::MetricsText).Font(Font(10)).ColorAndOpacity(FLinearColor::White)]
				+ SVerticalBox::Slot().AutoHeight().Padding(0, 6, 0, 0)
				[SNew(STextBlock).Text(this, &SWildfireHud::RewardText).Font(Font(9)).ColorAndOpacity(FLinearColor(0.75f, 0.8f, 0.85f))])
		]
		// ---- bottom left: units
		+ SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Bottom).Padding(16, 16, 16, 64)
		[
			Panel(SNew(SBox).WidthOverride(560.f)
				[
					SNew(SVerticalBox)
					+ SVerticalBox::Slot().AutoHeight()
					[SNew(STextBlock).Text(LOCTEXT("Units", "UNITS  (1-6 follow, Esc free camera)")).Font(Font(11, true)).ColorAndOpacity(Accent)]
					+ SVerticalBox::Slot().AutoHeight().Padding(0, 4, 0, 0)[Units]
				])
		]
		// ---- bottom right: what is under the cursor
		+ SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Bottom).Padding(16, 16, 16, 64)
		[
			SNew(SBox).Visibility(this, &SWildfireHud::HoverVisibility)
			[Panel(SNew(STextBlock).Text(this, &SWildfireHud::HoverText).Font(Font(10)).ColorAndOpacity(FLinearColor(0.9f, 0.95f, 0.9f)))]
		]
		// ---- centre top: end-of-episode / waiting banner
		+ SOverlay::Slot().HAlign(HAlign_Center).VAlign(VAlign_Top).Padding(0, 90, 0, 0)
		[
			SNew(SBox).Visibility(this, &SWildfireHud::BannerVisibility)
			[Panel(SNew(STextBlock).Text(this, &SWildfireHud::BannerText).Font(Font(14, true)).Justification(ETextJustify::Center).ColorAndOpacity(FLinearColor(1.f, 0.9f, 0.6f)))]
		]
		// ---- centre: help
		+ SOverlay::Slot().HAlign(HAlign_Center).VAlign(VAlign_Center)
		[
			SNew(SBox).Visibility(this, &SWildfireHud::HelpVisibility)
			[Panel(SNew(STextBlock).Text(this, &SWildfireHud::HelpText).Font(Font(10)).ColorAndOpacity(FLinearColor::White))]
		]
		// ---- bottom bar: controls
		+ SOverlay::Slot().HAlign(HAlign_Center).VAlign(VAlign_Bottom).Padding(8)
		[
			Panel(SNew(SHorizontalBox)
				+ SHorizontalBox::Slot().AutoWidth().Padding(3, 0)[MakeButton(LOCTEXT("Pause", "Pause  [Space]"), Call(&AWildfirePlayerController::TogglePause))]
				+ SHorizontalBox::Slot().AutoWidth().Padding(3, 0)[MakeButton(LOCTEXT("Step", "Step  [N]"), Call(&AWildfirePlayerController::StepDecision))]
				+ SHorizontalBox::Slot().AutoWidth().Padding(3, 0)[MakeButton(LOCTEXT("Slower", "Slower  [-]"), Call(&AWildfirePlayerController::Slower))]
				+ SHorizontalBox::Slot().AutoWidth().Padding(3, 0)[MakeButton(LOCTEXT("Faster", "Faster  [+]"), Call(&AWildfirePlayerController::Faster))]
				+ SHorizontalBox::Slot().AutoWidth().Padding(3, 0)[MakeButton(LOCTEXT("Commander", "Commander  [C]"), Call(&AWildfirePlayerController::NextCommander))]
				+ SHorizontalBox::Slot().AutoWidth().Padding(3, 0)[MakeButton(LOCTEXT("Seed", "New seed  [R]"), Call(&AWildfirePlayerController::RestartNewSeed))]
				+ SHorizontalBox::Slot().AutoWidth().Padding(3, 0)[MakeButton(LOCTEXT("Threat", "Threat map  [T]"), Call(&AWildfirePlayerController::ToggleThreat))]
				+ SHorizontalBox::Slot().AutoWidth().Padding(3, 0)[MakeButton(LOCTEXT("Sectors", "Sectors  [G]"), Call(&AWildfirePlayerController::ToggleSectors))]
				+ SHorizontalBox::Slot().AutoWidth().Padding(3, 0)[MakeButton(LOCTEXT("Wind", "Wind shift  [X]"), Call(&AWildfirePlayerController::ShiftWind))]
				+ SHorizontalBox::Slot().AutoWidth().Padding(3, 0)[MakeButton(LOCTEXT("Save", "Save episode  [P]"), Call(&AWildfirePlayerController::SaveEpisode))]
				+ SHorizontalBox::Slot().AutoWidth().Padding(3, 0)[MakeButton(LOCTEXT("Help", "Help  [H]"), Call(&AWildfirePlayerController::ToggleHelp))])
		]
	];
}

TSharedRef<SWidget> SWildfireHud::MakeButton(const FText& Label, TFunction<void()> OnClick)
{
	return SNew(SButton)
		.ButtonColorAndOpacity(FLinearColor(0.15f, 0.16f, 0.18f, 0.9f))
		.OnClicked_Lambda([OnClick]() { OnClick(); return FReply::Handled(); })
		.IsFocusable(false)
		[SNew(STextBlock).Text(Label).Font(Font(9, true)).ColorAndOpacity(FLinearColor::White)];
}

TSharedRef<SWidget> SWildfireHud::MakeUnitRow(int32 Slot)
{
	return SNew(SBox).Visibility(this, &SWildfireHud::UnitVisibility, Slot)
	[
		SNew(SHorizontalBox)
		+ SHorizontalBox::Slot().FillWidth(1.f).VAlign(VAlign_Center)
		[SNew(STextBlock).Text(this, &SWildfireHud::UnitText, Slot).Font(Font(9)).ColorAndOpacity(this, &SWildfireHud::UnitColor, Slot)]
		+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(6, 0, 2, 0)
		[SNew(STextBlock).Text(LOCTEXT("W", "water")).Font(Font(8)).ColorAndOpacity(FLinearColor(0.6f, 0.75f, 1.f))]
		+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
		[SNew(SBox).WidthOverride(60.f).HeightOverride(8.f)[SNew(SProgressBar).Percent(this, &SWildfireHud::UnitWater, Slot).FillColorAndOpacity(FLinearColor(0.2f, 0.55f, 1.f))]]
		+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center).Padding(6, 0, 2, 0)
		[SNew(STextBlock).Text(LOCTEXT("F", "fuel")).Font(Font(8)).ColorAndOpacity(FLinearColor(1.f, 0.8f, 0.5f))]
		+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
		[SNew(SBox).WidthOverride(60.f).HeightOverride(8.f)[SNew(SProgressBar).Percent(this, &SWildfireHud::UnitFuel, Slot).FillColorAndOpacity(FLinearColor(1.f, 0.65f, 0.2f))]]
	];
}

// ------------------------------------------------------------------------------------------- texts

FText SWildfireHud::ClockText() const
{
	const UWildfireSimSubsystem* S = SimOf(Controller);
	if (!S || !S->HasEpisode())
	{
		return LOCTEXT("NoEpisode", "No episode (check the Output Log)");
	}
	const FWildfireSimulation& Sim = *S->GetSimulation();
	const FWildfireScenario& Sc = Sim.GetScenario();
	const FString Day = Sim.IsHeliNight() ? TEXT("NIGHT - helicopters grounded") : TEXT("day - helicopters can fly");
	return FText::FromString(FString::Printf(TEXT("%s   decision %d / %d   +%.0f min   %s\n%s  (seed %d)%s"),
		*Clock(Sim.HourOfDay()), Sim.DecisionIndex(), Wildfire::EpisodeMaxDecisions, Sim.GetNow(), *Day,
		*Sc.TileName, Sc.Seed, Sc.Split == TEXT("test") ? TEXT("  [FROZEN TEST TILE]") : TEXT("")));
}

FText SWildfireHud::WeatherText() const
{
	const UWildfireSimSubsystem* S = SimOf(Controller);
	if (!S || !S->HasEpisode())
	{
		return FText::GetEmpty();
	}
	const FWildfireSimulation& Sim = *S->GetSimulation();
	float FSpeed, FFrom;
	Sim.Forecast(FSpeed, FFrom);
	static const TCHAR* Moisture[] = {TEXT("extreme"), TEXT("very dry"), TEXT("dry"), TEXT("moderate"), TEXT("humid")};
	const int32 Base = Sim.GetScenario().MoistureClass;
	const int32 Now = Sim.CurrentMoistureClass();
	return FText::FromString(FString::Printf(TEXT("wind %.1f m/s from %03.0f (%s)   1 h forecast %.1f m/s from %03.0f\nfuel moisture %s (now %s)%s   alarm after %.0f min"),
		Sim.WindMps(), Sim.WindFromDeg(), Compass(Sim.WindFromDeg()), FSpeed, FFrom,
		Moisture[FMath::Clamp(Base, 0, 4)], Moisture[FMath::Clamp(Now, 0, 4)],
		Sim.GetScenario().bHotDryWind ? TEXT("   HOT DRY EASTERLY") : TEXT(""), Sim.GetScenario().AlarmDelayMin));
}

FText SWildfireHud::CommanderText() const
{
	const UWildfireSimSubsystem* S = SimOf(Controller);
	if (!S)
	{
		return FText::GetEmpty();
	}
	const UEnum* Enum = StaticEnum<EWildfireCommander>();
	FString Text = FString::Printf(TEXT("commander: %s   speed %.1f min/s%s"),
		*Enum->GetDisplayNameTextByValue((int64)S->GetCommander()).ToString(), S->GetSpeed(), S->IsPaused() ? TEXT("   PAUSED") : TEXT(""));
	if (S->BridgeClients() > 0)
	{
		Text += FString::Printf(TEXT("   bridge: %d client(s)"), S->BridgeClients());
	}
	return FText::FromString(Text);
}

FText SWildfireHud::MetricsText() const
{
	const UWildfireSimSubsystem* S = SimOf(Controller);
	if (!S || !S->HasEpisode())
	{
		return FText::GetEmpty();
	}
	const FWildfireInfo& I = S->GetSimulation()->GetInfo();
	return FText::FromString(FString::Printf(TEXT("burned        %7.1f ha\nburning now   %7.1f ha\nvalue lost    %7.0f\ncrews caught  %7d\nspot fires    %7d\nwater used    %7.0f L\nflight time   %7.0f min\ncrew time     %7.0f min"),
		I.BurnedHa, I.BurningHa, I.ValueLost, I.CrewsCaught, I.SpotFires, I.WaterUsedL, I.FlightMin, I.CrewMin));
}

FText SWildfireHud::RewardText() const
{
	const UWildfireSimSubsystem* S = SimOf(Controller);
	if (!S || !S->HasEpisode())
	{
		return FText::GetEmpty();
	}
	const FWildfireStepResult& R = S->LastDecision();
	return FText::FromString(FString::Printf(TEXT("return so far %.3f\nlast decision %.3f = -(%.0f value + %.0f crew + %.0f flight - %.0f out) / %.0f"),
		S->GetSimulation()->GetInfo().EpisodeReturn, R.Reward, R.ValueLostTerm, R.CrewTerm, R.FlightTerm, R.FireOutTerm,
		S->GetSimulation()->GetConfig().Reward.ValueNorm));
}

FText SWildfireHud::BannerText() const
{
	const UWildfireSimSubsystem* S = SimOf(Controller);
	if (!S || !S->HasEpisode())
	{
		return FText::GetEmpty();
	}
	const FWildfireSimulation& Sim = *S->GetSimulation();
	if (Sim.IsEpisodeOver())
	{
		const FWildfireInfo& I = Sim.GetInfo();
		return FText::FromString(I.bFireOut
			? FString::Printf(TEXT("FIRE OUT after %d h %02d min   -   %.1f ha burned, value lost %.0f\nR: new seed   C: other commander"), FMath::FloorToInt(Sim.GetNow() / 60.f), FMath::FloorToInt(FMath::Fmod(Sim.GetNow(), 60.f)), I.BurnedHa, I.ValueLost)
			: FString::Printf(TEXT("6 h LIMIT (initial attack over)   -   %.1f ha burned, %.1f ha still burning\nR: new seed   C: other commander"), I.BurnedHa, I.BurningAtCutoffHa));
	}
	if (S->IsWaitingForExternal())
	{
		return FText::FromString(FString::Printf(TEXT("Waiting for the Python commander on 127.0.0.1:%d\n(python Tools/wildfire_client.py --live, or press C for a built-in commander)"),
			UWildfireSimSettings::Get()->BridgePort));
	}
	return FText::GetEmpty();
}

EVisibility SWildfireHud::BannerVisibility() const
{
	return BannerText().IsEmpty() ? EVisibility::Collapsed : EVisibility::HitTestInvisible;
}

FText SWildfireHud::HoverText() const
{
	return Controller.IsValid() ? FText::FromString(Controller->Hover().Text) : FText::GetEmpty();
}

EVisibility SWildfireHud::HoverVisibility() const
{
	return Controller.IsValid() && !Controller->Hover().Text.IsEmpty() ? EVisibility::HitTestInvisible : EVisibility::Collapsed;
}

FText SWildfireHud::HelpText() const
{
	return LOCTEXT("HelpBody",
		"An RL commander (or a dispatch rule) sends 2 helicopters, 2 engine crews and 2 drones\n"
		"to sectors of the 3.8 km window every 5 simulated minutes. Fire spreads by Rothermel (1972).\n\n"
		"CAMERA   WASD/arrows pan  |  wheel zoom  |  Q/E rotate  |  right-drag orbit  |  middle-drag pan\n"
		"         F frame the fire  |  1-6 follow a unit  |  Esc free camera\n"
		"SIM      Space pause  |  N one decision  |  +/- speed  |  R new seed  |  C commander\n"
		"VIEW     T threat map  |  G command sectors  |  X wind shift  |  P save episode file\n"
		"FIRE     Ctrl + left click: start a fire in a cell\n\n"
		"Ground colours: glowing = burning, black = burned, blue tint = wet (water drop),\n"
		"brown strip = firebreak cut by a crew. Yellow outline = simulated window.\n\n"
		"Press H to hide this help.");
}

EVisibility SWildfireHud::HelpVisibility() const
{
	return Controller.IsValid() && Controller->IsHelpVisible() ? EVisibility::HitTestInvisible : EVisibility::Collapsed;
}

FText SWildfireHud::UnitText(int32 Slot) const
{
	const UWildfireSimSubsystem* S = SimOf(Controller);
	if (!S || !S->HasEpisode() || !S->GetSimulation()->GetUnits().IsValidIndex(Slot))
	{
		return FText::GetEmpty();
	}
	const FWildfireUnit& U = *S->GetSimulation()->GetUnits()[Slot];
	return FText::FromString(FString::Printf(TEXT("%d  %-7s %-9s %-10s s%02d  %s"), Slot + 1, *U.Id, Wildfire::ModeName(U.Type, U.OrderMode),
		Wildfire::UnitStatusName(U.Status), U.OrderSector, *U.TaskLabel()));
}

TOptional<float> SWildfireHud::UnitWater(int32 Slot) const
{
	const UWildfireSimSubsystem* S = SimOf(Controller);
	if (!S || !S->HasEpisode() || !S->GetSimulation()->GetUnits().IsValidIndex(Slot))
	{
		return 0.f;
	}
	const FWildfireUnit& U = *S->GetSimulation()->GetUnits()[Slot];
	return U.WaterCapacity > 0.f ? U.Water / U.WaterCapacity : 0.f;
}

TOptional<float> SWildfireHud::UnitFuel(int32 Slot) const
{
	const UWildfireSimSubsystem* S = SimOf(Controller);
	if (!S || !S->HasEpisode() || !S->GetSimulation()->GetUnits().IsValidIndex(Slot))
	{
		return 0.f;
	}
	const FWildfireUnit& U = *S->GetSimulation()->GetUnits()[Slot];
	return U.Type == EUnitType::Crew ? 1.f : U.Energy;
}

FSlateColor SWildfireHud::UnitColor(int32 Slot) const
{
	const UWildfireSimSubsystem* S = SimOf(Controller);
	if (!S || !S->HasEpisode() || !S->GetSimulation()->GetUnits().IsValidIndex(Slot))
	{
		return FLinearColor::White;
	}
	const FWildfireUnit& U = *S->GetSimulation()->GetUnits()[Slot];
	if (!U.bAvailable)
	{
		return FLinearColor(1.f, 0.25f, 0.2f);
	}
	switch (U.Status)
	{
	case EUnitStatus::Working: return FLinearColor(1.f, 0.75f, 0.35f);
	case EUnitStatus::Traveling: return FLinearColor(0.8f, 0.9f, 1.f);
	case EUnitStatus::Refilling: return FLinearColor(0.5f, 0.8f, 1.f);
	case EUnitStatus::Grounded: return FLinearColor(0.55f, 0.55f, 0.6f);
	default: return FLinearColor(0.75f, 0.75f, 0.75f);
	}
}

EVisibility SWildfireHud::UnitVisibility(int32 Slot) const
{
	const UWildfireSimSubsystem* S = SimOf(Controller);
	return S && S->HasEpisode() && S->GetSimulation()->GetUnits().IsValidIndex(Slot) ? EVisibility::Visible : EVisibility::Collapsed;
}

#undef LOCTEXT_NAMESPACE
