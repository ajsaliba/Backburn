// Writes the episode file of §10.2 (contract v1): one frame per physics minute with only the cells
// that changed, every unit (metres from the window's top-left corner), events, wind and metrics.
// The web viewer replays these files; the same format comes out of the Python env.

#pragma once

#include "CoreMinimal.h"

class FWildfireSimulation;

class WILDFIRESIM_API FEpisodeRecorder
{
public:
	/** Start a new file; writes the header and frame 0 (the fire as found at the alarm). */
	void Begin(const FWildfireSimulation& Sim, const FString& Policy);

	/** Append the minute that just finished (call after AdvanceMinute). */
	void RecordMinute(const FWildfireSimulation& Sim);

	bool IsRecording() const { return bRecording; }
	int32 NumFrames() const { return Frames.Num(); }

	/** Write <Directory>/<map>_<policy>_seed<seed>.json; returns the path ("" on failure). */
	FString Save(const FString& Directory) const;

	/** Saved/Episodes under the project. */
	static FString DefaultDirectory();

private:
	FString FrameJson(const FWildfireSimulation& Sim, const TArray<int32>& Cells) const;

	bool bRecording = false;
	FString Policy;
	FString HeaderJson;
	FString FileStem;
	TArray<FString> Frames;
};
