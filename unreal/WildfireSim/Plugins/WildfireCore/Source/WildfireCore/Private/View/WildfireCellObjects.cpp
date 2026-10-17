#include "WildfireCellObjects.h"

#include "Components/InstancedStaticMeshComponent.h"
#include "Math/RandomStream.h"
#include "WildfireCoreModule.h"
#include "WildfireShapeLibrary.h"
#include "WildfireSimActor.h"
#include "WildfireVisualCatalog.h"

namespace
{
constexpr double kCmPerM = 100.0;
constexpr float kHiddenScale = 0.001f;  // an instance "removed" without renumbering the others
}  // namespace

int32 UWildfireCellObjects::KindOf(FName Name, const FWildfireVisualCatalog& Catalog, UWildfireShapeLibrary* Shapes)
{
	if (const int32* Found = KindIndex.Find(Name))
	{
		return *Found;
	}
	const FWildfireObjectSpec* Spec = Catalog.FindObject(Name);
	if (Spec == nullptr)
	{
		return INDEX_NONE;
	}
	const int32 Index = Kinds.Num();
	KindIndex.Add(Name, Index);
	Kinds.AddDefaulted();
	Kinds[Index].Name = Name;
	for (const FWildfirePartSpec& P : Spec->Parts)
	{
		UInstancedStaticMeshComponent* Ism = NewObject<UInstancedStaticMeshComponent>(GetOwner());
		Ism->SetupAttachment(this);
		Ism->SetStaticMesh(Shapes->Mesh(Catalog, P));
		Ism->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Ism->SetCastShadow(true);
		if (UMaterialInterface* Paint = Shapes->Paint(P))
		{
			Ism->SetMaterial(0, Paint);
		}
		Ism->RegisterComponent();
		Kinds[Index].PartMesh.Add(Meshes.Add(Ism));
		Kinds[Index].PartLocal.Add(FTransform(P.Rotation, P.CenterM * kCmPerM, P.SizeM));
	}
	// The burned version is a kind of its own (looked up after this one is stored: Kinds may reallocate).
	const int32 Burned = Spec->Burned != NAME_None ? KindOf(Spec->Burned, Catalog, Shapes) : INDEX_NONE;
	Kinds[Index].Burned = Burned;
	return Index;
}

void UWildfireCellObjects::Init(const FWildfireVisualCatalog& Catalog, UWildfireShapeLibrary* Shapes)
{
	for (const auto& [Code, Cover] : Catalog.LandCover)
	{
		for (const FWildfirePopulationEntry& E : Cover.Objects)
		{
			KindOf(E.Object, Catalog, Shapes);
		}
	}
}

int32 UWildfireCellObjects::AddInstance(int32 Kind, const FTransform& Object, TArray<TArray<FTransform>>& PendingPerMesh)
{
	FKind& K = Kinds[Kind];
	for (int32 P = 0; P < K.PartMesh.Num(); ++P)
	{
		PendingPerMesh[K.PartMesh[P]].Add(K.PartLocal[P] * Object);  // part frame, then the object's place
	}
	return K.Count++;
}

void UWildfireCellObjects::Flush(TArray<TArray<FTransform>>& PendingPerMesh)
{
	for (int32 M = 0; M < Meshes.Num(); ++M)
	{
		if (PendingPerMesh[M].Num() > 0)
		{
			Meshes[M]->AddInstances(PendingPerMesh[M], false);
			PendingPerMesh[M].Reset();
		}
	}
}

void UWildfireCellObjects::Populate(const AWildfireSimActor& Sim, const FWildfireVisualCatalog& Catalog, TArrayView<const uint8> LandCover,
                                    int32 CellsPerSide, double CellSizeM)
{
	for (UInstancedStaticMeshComponent* Ism : Meshes)
	{
		Ism->ClearInstances();
	}
	for (FKind& K : Kinds)
	{
		K.Count = 0;
	}
	const int32 NumCells = CellsPerSide * CellsPerSide;
	Placed.Reset();
	CellFirst.Init(0, NumCells);
	CellCount.Init(0, NumCells);
	CellBurned.Init(false, NumCells);
	TArray<TArray<FTransform>> Pending;
	Pending.SetNum(Meshes.Num());

	FRandomStream Rng(42);  // view only: the same layout every time a map is shown
	const FVector Origin = Sim.GetActorLocation();
	for (int32 I = 0; I < NumCells && I < LandCover.Num(); ++I)
	{
		const FWildfireLandCoverSpec& Cover = Catalog.Cover(LandCover[I]);
		CellFirst[I] = Placed.Num();
		const int32 Row = I / CellsPerSide, Col = I % CellsPerSide;
		for (int32 N = 0; N < Cover.ObjectsPerCell && Cover.TotalWeight > 0.f; ++N)
		{
			// Weighted pick of the kind (e.g. 4 Calabrian pines : 2 stone pines : 3 oaks : 1 cedar).
			float Pick = Rng.FRandRange(0.f, Cover.TotalWeight);
			const FWildfirePopulationEntry* Entry = &Cover.Objects.Last();
			for (const FWildfirePopulationEntry& E : Cover.Objects)
			{
				if (Pick < E.Weight)
				{
					Entry = &E;
					break;
				}
				Pick -= E.Weight;
			}
			const double X = (Col + Rng.FRandRange(0.1f, 0.9f)) * CellSizeM;
			const double Y = (Row + Rng.FRandRange(0.1f, 0.9f)) * CellSizeM;
			const float Size = Rng.FRandRange(Entry->MinScale, Entry->MaxScale);
			const FTransform Object(FRotator(0.f, Rng.FRandRange(0.f, 360.f), 0.f), Sim.SimToWorld(X, Y, 0.0) - Origin, FVector(Size));
			const int32* Kind = KindIndex.Find(Entry->Object);
			if (Kind != nullptr)
			{
				FPlaced Item;
				Item.Kind = *Kind;
				Item.Object = Object;
				Item.Index = AddInstance(*Kind, Object, Pending);
				Placed.Add(Item);
			}
		}
		CellCount[I] = Placed.Num() - CellFirst[I];
	}
	Flush(Pending);
	UE_LOG(LogWildfire, Log, TEXT("View: %d objects on the map (%d object kinds, %d instanced meshes)"), Placed.Num(), Kinds.Num(), Meshes.Num());
}

void UWildfireCellObjects::ApplyCellStates(TArrayView<const uint8> State, uint8 BurnedState)
{
	TArray<TArray<FTransform>> Pending;
	Pending.SetNum(Meshes.Num());
	TSet<int32> Touched;
	for (int32 I = 0; I < CellBurned.Num() && I < State.Num(); ++I)
	{
		if (State[I] != BurnedState || CellBurned[I])
		{
			continue;
		}
		CellBurned[I] = true;
		for (int32 N = 0; N < CellCount[I]; ++N)
		{
			FPlaced& Item = Placed[CellFirst[I] + N];
			const FKind& K = Kinds[Item.Kind];
			for (int32 P = 0; P < K.PartMesh.Num(); ++P)
			{
				FTransform Hidden = K.PartLocal[P] * Item.Object;
				Hidden.SetScale3D(FVector(kHiddenScale));
				Meshes[K.PartMesh[P]]->UpdateInstanceTransform(Item.Index, Hidden, false, false, true);
				Touched.Add(K.PartMesh[P]);
			}
			if (K.Burned != INDEX_NONE)
			{
				Item.Index = AddInstance(K.Burned, Item.Object, Pending);  // same place, heading and size
				Item.Kind = K.Burned;
			}
		}
	}
	for (int32 M : Touched)
	{
		Meshes[M]->MarkRenderStateDirty();
	}
	Flush(Pending);
}
