// The Slate overlay: every value is a TAttribute lambda that reads the simulation each frame,
// so the HUD never holds its own copy of the state.

#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"

class AWildfirePlayerController;

class SWildfireHud : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SWildfireHud) {}
		SLATE_ARGUMENT(TWeakObjectPtr<AWildfirePlayerController>, Controller)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);

private:
	TSharedRef<SWidget> MakeButton(const FText& Label, TFunction<void()> OnClick);
	TSharedRef<SWidget> MakeUnitRow(int32 Slot);

	FText ClockText() const;
	FText WeatherText() const;
	FText CommanderText() const;
	FText MetricsText() const;
	FText RewardText() const;
	FText BannerText() const;
	FText HoverText() const;
	FText HelpText() const;
	FText UnitText(int32 Slot) const;
	TOptional<float> UnitWater(int32 Slot) const;
	TOptional<float> UnitFuel(int32 Slot) const;
	FSlateColor UnitColor(int32 Slot) const;
	EVisibility BannerVisibility() const;
	EVisibility HelpVisibility() const;
	EVisibility HoverVisibility() const;
	EVisibility UnitVisibility(int32 Slot) const;

	TWeakObjectPtr<AWildfirePlayerController> Controller;
};
