// Incident-commander camera: orbit around a point on the terrain, like a GIS / RTS view.
//   WASD / arrows  pan            mouse wheel  zoom            Q / E  rotate
//   right drag     orbit          middle drag  pan             F      frame the fire
//   1..6           follow a unit  Esc          stop following
// Input uses Enhanced Input; the actions are created in code (see SetupPlayerInputComponent).

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Pawn.h"
#include "InputActionValue.h"
#include "WildfireCameraPawn.generated.h"

class UCameraComponent;
class UInputAction;
class UInputMappingContext;
class USpringArmComponent;
class AWildfireWorld;

UCLASS()
class WILDFIRE_API AWildfireCameraPawn : public APawn
{
	GENERATED_BODY()

public:
	AWildfireCameraPawn();

	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void SetupPlayerInputComponent(UInputComponent* PlayerInputComponent) override;

	/** Look at a point from a distance (metres). */
	void FocusOn(const FVector& Target, float DistanceM);
	/** Follow a unit slot (-1 = stop). */
	void Follow(int32 Slot) { FollowSlot = Slot; }
	int32 GetFollowSlot() const { return FollowSlot; }

private:
	void OnMove(const FInputActionValue& Value);
	void OnZoom(const FInputActionValue& Value);
	void OnRotate(const FInputActionValue& Value);
	void DragBy(const FVector2D& PixelDelta);
	void OnOrbitPressed() { bOrbiting = true; }
	void OnOrbitReleased() { bOrbiting = false; }
	void OnPanPressed() { bPanning = true; }
	void OnPanReleased() { bPanning = false; }
	void OnFocusFire();
	void OnStopFollow() { FollowSlot = -1; }
	void OnFollow(int32 Slot) { FollowSlot = Slot; }
	void OnViewRebuilt();
	AWildfireWorld* FindWorldActor();

	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Pivot;
	UPROPERTY(VisibleAnywhere) TObjectPtr<USpringArmComponent> Arm;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UCameraComponent> Camera;

	UPROPERTY(Transient) TObjectPtr<UInputMappingContext> Mapping;
	UPROPERTY(Transient) TArray<TObjectPtr<UInputAction>> Actions;

	TWeakObjectPtr<AWildfireWorld> WorldActor;
	FVector PivotTarget = FVector::ZeroVector;
	float Yaw = -60.f;
	float Pitch = -48.f;
	float DistanceM = 3200.f;
	float TargetDistanceM = 3200.f;
	int32 FollowSlot = -1;
	bool bOrbiting = false;
	bool bPanning = false;
	FVector2D LastMouse = FVector2D::ZeroVector;
	bool bHadMouse = false;
};
