// Orbit camera over the 3.84 km map, controlled by polling keys (no input-mapping assets needed):
//   W/A/S/D pan · Q/E turn · R/F tilt · mouse wheel or Z/X zoom · right mouse drag orbit · T top view
//   Space pause · +/- speed · N next scenario · B restart · P switch demo policy
#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Pawn.h"

#include "WildfireCameraPawn.generated.h"

class UCameraComponent;
class AWildfireSimActor;

UCLASS()
class WILDFIRESIM_API AWildfireCameraPawn : public APawn
{
	GENERATED_BODY()

public:
	AWildfireCameraPawn();
	virtual void Tick(float DeltaSeconds) override;

	UPROPERTY(VisibleAnywhere, Category = "Wildfire")
	TObjectPtr<UCameraComponent> Camera;

private:
	AWildfireSimActor* FindSim();
	void HandleControls(float DeltaSeconds);

	UPROPERTY(Transient)
	TObjectPtr<AWildfireSimActor> Sim;

	FVector Focus = FVector::ZeroVector;
	float Yaw = 45.f;  // degrees, 0 = looking east (+X)
	float Pitch = -50.f;
	float Distance = 450000.f;  // cm
	bool bFocusSet = false;
};
