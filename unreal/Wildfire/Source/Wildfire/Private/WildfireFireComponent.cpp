#include "WildfireFireComponent.h"

#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Env/WildfireSimulation.h"
#include "WildfireVisualSettings.h"

namespace
{
	const FTransform Hidden(FRotator::ZeroRotator, FVector(0, 0, -1.0e6), FVector(0.001));

	float Rand01(int32 A, int32 B)
	{
		uint32 H = (uint32)A * 2654435761u ^ (uint32)B * 2246822519u;
		H ^= H >> 13;
		H *= 3266489917u;
		return ((H ^ (H >> 16)) & 0xFFFFFF) / float(0x1000000);
	}
}

UWildfireFireComponent::UWildfireFireComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
}

void UWildfireFireComponent::Setup(UStaticMesh* FlameMesh, UStaticMesh* SmokeMesh)
{
	const UWildfireVisualSettings* V = UWildfireVisualSettings::Get();

	Flames = NewObject<UInstancedStaticMeshComponent>(GetOwner(), TEXT("Flames"));
	Flames->SetupAttachment(this);
	Flames->SetStaticMesh(FlameMesh);
	Flames->SetNumCustomDataFloats(2);
	Flames->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Flames->SetCastShadow(false);
	Flames->RegisterComponent();

	Smoke = NewObject<UInstancedStaticMeshComponent>(GetOwner(), TEXT("Smoke"));
	Smoke->SetupAttachment(this);
	Smoke->SetStaticMesh(SmokeMesh);
	Smoke->SetNumCustomDataFloats(2);
	Smoke->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Smoke->SetCastShadow(false);
	Smoke->RegisterComponent();

	// Fixed pools: instance indices never move, so a cell keeps its flame slot while it burns.
	TArray<FTransform> FlameTransforms;
	FlameTransforms.Init(Hidden, V->MaxFlames);
	Flames->AddInstances(FlameTransforms, false, true);
	TArray<FTransform> PuffTransforms;
	PuffTransforms.Init(Hidden, V->MaxSmokePuffs);
	Smoke->AddInstances(PuffTransforms, false, true);
	Puffs.SetNum(V->MaxSmokePuffs);

	for (int32 L = 0; L < V->MaxFireLights; ++L)
	{
		UPointLightComponent* Light = NewObject<UPointLightComponent>(GetOwner(), *FString::Printf(TEXT("FireLight%d"), L));
		Light->SetupAttachment(this);
		Light->SetIntensityUnits(ELightUnits::Lumens);
		Light->SetIntensity(0.f);
		Light->SetLightColor(FLinearColor(1.f, 0.42f, 0.12f));
		Light->SetAttenuationRadius(45000.f);
		Light->SetCastShadows(false);
		Light->SetSourceRadius(800.f);
		Light->RegisterComponent();
		Lights.Add(Light);
	}
	LightBase.Init(0.f, Lights.Num());
}

void UWildfireFireComponent::ResetFire(const FWildfireViewFrame& InFrame)
{
	Frame = InFrame;
	CellToSlot.Reset();
	FreeSlots.Reset();
	const int32 NumSlots = Flames ? Flames->GetInstanceCount() : 0;
	for (int32 S = NumSlots - 1; S >= 0; --S)
	{
		FreeSlots.Add(S);
		Flames->UpdateInstanceTransform(S, Hidden, true, false, true);
	}
	for (FPuff& P : Puffs)
	{
		P.bActive = false;
	}
	FlamingCells.Reset();
	for (int32 L = 0; L < Lights.Num(); ++L)
	{
		Lights[L]->SetIntensity(0.f);
		LightBase[L] = 0.f;
	}
	if (Flames)
	{
		Flames->MarkRenderStateDirty();
	}
}

void UWildfireFireComponent::UpdateFire(const FWildfireSimulation& Sim)
{
	if (!Flames || !Frame.IsValid())
	{
		return;
	}
	const FFireGrid& Fire = Sim.GetFire();
	const FWildfireTerrain& T = Sim.GetTerrain();
	const float Now = Sim.GetNow();

	// Free the slots of cells that stopped burning.
	for (auto It = CellToSlot.CreateIterator(); It; ++It)
	{
		if (Fire.GetState(It.Key()) != ECellState::Burning)
		{
			Flames->UpdateInstanceTransform(It.Value(), Hidden, true, false, true);
			FreeSlots.Add(It.Value());
			It.RemoveCurrent();
		}
	}

	FlamingCells.Reset();
	for (int32 Cell : Fire.BurningCells())
	{
		if (Fire.GetState(Cell) != ECellState::Burning)
		{
			continue;
		}
		const bool bFlaming = Fire.IsFlaming(Cell, Now);
		if (bFlaming)
		{
			FlamingCells.Add(Cell);
		}
		int32* Slot = CellToSlot.Find(Cell);
		if (!Slot)
		{
			if (FreeSlots.Num() == 0)
			{
				continue; // pool full: the ground glow still shows the cell
			}
			Slot = &CellToSlot.Add(Cell, FreeSlots.Pop(EAllowShrinking::No));
		}

		// Flame height by fuel: grass ~2 m, maquis ~4 m, forest floor ~3 m, crown fire ~13 m, houses ~5 m.
		float Scale = 0.18f;
		if (bFlaming)
		{
			switch (T.Category[Cell])
			{
			case EFuelCategory::Grass: Scale = 0.45f; break;
			case EFuelCategory::Shrub: Scale = 0.95f; break;
			case EFuelCategory::Forest: Scale = Fire.IsCrown(Cell) ? 3.3f : 0.75f; break;
			case EFuelCategory::Village: Scale = 1.25f; break;
			default: break;
			}
		}
		const int32 Row = Cell / Wildfire::MapCells;
		const int32 Col = Cell % Wildfire::MapCells;
		const FVector2D Jitter = (FVector2D(Rand01(Cell, 1), Rand01(Cell, 2)) - 0.5f) * 18.f;
		const FVector Location = Frame.ToWorld(Wildfire::CellCenterM(Row, Col) + Jitter) - FVector(0, 0, 30);
		const float Variation = 0.8f + 0.4f * Rand01(Cell, 3);
		Flames->UpdateInstanceTransform(*Slot, FTransform(FRotator(0, 360.f * Rand01(Cell, 4), 0), Location, FVector(Scale * (bFlaming ? 1.2f : 1.f), Scale * 1.2f, Scale) * Variation), true, false, true);
		Flames->SetCustomDataValue(*Slot, 0, bFlaming ? 1.f : 0.35f, false);
		Flames->SetCustomDataValue(*Slot, 1, Rand01(Cell, 5), false);
	}
	Flames->MarkRenderStateDirty();

	// Wind drift of the smoke (world cm/s, exaggerated for readability).
	const float To = FMath::DegreesToRadians(Sim.WindFromDeg() + 180.f);
	WindDrift = FVector(FMath::Sin(To), -FMath::Cos(To), 0.f) * (Sim.WindMps() * 160.f);

	// Lights on the fire clusters: greedy farthest-point picks among flaming cells.
	TArray<FVector> Centers;
	TArray<int32> Counts;
	for (int32 Cell : FlamingCells)
	{
		const FVector P = Frame.CellWorld(Cell / Wildfire::MapCells, Cell % Wildfire::MapCells, 20.f);
		int32 Nearest = INDEX_NONE;
		for (int32 K = 0; K < Centers.Num(); ++K)
		{
			if (FVector::DistSquared2D(Centers[K], P) < FMath::Square(60000.f))
			{
				Nearest = K;
				break;
			}
		}
		if (Nearest != INDEX_NONE)
		{
			++Counts[Nearest];
		}
		else if (Centers.Num() < Lights.Num())
		{
			Centers.Add(P);
			Counts.Add(1);
		}
	}
	for (int32 L = 0; L < Lights.Num(); ++L)
	{
		if (L < Centers.Num())
		{
			Lights[L]->SetWorldLocation(Centers[L]);
			LightBase[L] = FMath::Min(2.5e6f, 2.0e5f + 4.0e4f * Counts[L]);
		}
		else
		{
			LightBase[L] = 0.f;
		}
	}
}

void UWildfireFireComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	Clock += DeltaTime;
	if (!Smoke || Puffs.Num() == 0)
	{
		return;
	}

	// Emit from random flaming cells, more for bigger fires.
	const float Rate = FlamingCells.Num() == 0 ? 0.f : FMath::Min(40.f, 3.f + FlamingCells.Num() / 15.f);
	EmitCarry += Rate * DeltaTime;
	int32 Cursor = 0;
	while (EmitCarry >= 1.f)
	{
		EmitCarry -= 1.f;
		while (Cursor < Puffs.Num() && Puffs[Cursor].bActive)
		{
			++Cursor;
		}
		if (Cursor >= Puffs.Num())
		{
			EmitCarry = 0.f;
			break;
		}
		const int32 Cell = FlamingCells[FMath::RandRange(0, FlamingCells.Num() - 1)];
		FPuff& P = Puffs[Cursor];
		P.bActive = true;
		P.Age = 0.f;
		P.Life = FMath::FRandRange(18.f, 30.f);
		P.Size = FMath::FRandRange(10.f, 16.f);
		P.Spin = FMath::FRandRange(-20.f, 20.f);
		P.Pos = Frame.CellWorld(Cell / Wildfire::MapCells, Cell % Wildfire::MapCells, 6.f) + FVector(FMath::FRandRange(-900.f, 900.f), FMath::FRandRange(-900.f, 900.f), 0.f);
		P.Vel = FVector(0, 0, FMath::FRandRange(450.f, 700.f));
	}

	// Rise, bend downwind, grow and fade.
	TArray<FTransform> Transforms;
	Transforms.SetNum(Puffs.Num());
	for (int32 I = 0; I < Puffs.Num(); ++I)
	{
		FPuff& P = Puffs[I];
		if (!P.bActive)
		{
			Transforms[I] = Hidden;
			continue;
		}
		P.Age += DeltaTime;
		if (P.Age >= P.Life)
		{
			P.bActive = false;
			Transforms[I] = Hidden;
			continue;
		}
		const float A = P.Age / P.Life;
		P.Vel.Z = FMath::Max(120.f, P.Vel.Z * (1.f - 0.05f * DeltaTime));
		P.Pos += (P.Vel + WindDrift * FMath::Min(1.f, A * 3.f)) * DeltaTime;
		const float Size = P.Size * (1.f + 9.f * FMath::Sqrt(A));
		Transforms[I] = FTransform(FRotator(0, P.Spin * P.Age, 0), P.Pos, FVector(Size));
		const float Opacity = 0.7f * FMath::Min(1.f, A * 6.f) * (1.f - FMath::SmoothStep(0.35f, 1.f, A));
		Smoke->SetCustomDataValue(I, 0, Opacity, false);
		Smoke->SetCustomDataValue(I, 1, 0.25f + 0.35f * A, false); // dark near the flames, paler as it rises
	}
	Smoke->BatchUpdateInstancesTransforms(0, Transforms, true, true, true);

	// Flicker the fire lights.
	for (int32 L = 0; L < Lights.Num(); ++L)
	{
		const float Flicker = 0.8f + 0.2f * FMath::Sin(Clock * 11.f + L * 1.7f) * FMath::Sin(Clock * 4.3f + L);
		Lights[L]->SetIntensity(LightBase[L] * Flicker);
	}
}
