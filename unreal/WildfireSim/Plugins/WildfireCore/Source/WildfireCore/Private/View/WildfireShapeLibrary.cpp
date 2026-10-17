#include "WildfireShapeLibrary.h"

#include "Engine/StaticMesh.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "WildfireCoreModule.h"
#include "WildfireVisualCatalog.h"

UStaticMesh* UWildfireShapeLibrary::Mesh(const FWildfireVisualCatalog& Catalog, const FWildfirePartSpec& Part)
{
	const FString Path = Catalog.MeshPath(Part.Shape);
	if (const TObjectPtr<UStaticMesh>* Found = Meshes.Find(Path))
	{
		return *Found;
	}
	UStaticMesh* Loaded = LoadObject<UStaticMesh>(nullptr, *Path);
	if (Loaded == nullptr)
	{
		UE_LOG(LogWildfire, Error, TEXT("Visual catalog: mesh '%s' (shape '%s') not found"), *Path, *Part.Shape);
	}
	Meshes.Add(Path, Loaded);
	return Loaded;
}

UMaterialInterface* UWildfireShapeLibrary::Paint(const FWildfirePartSpec& Part)
{
	if (!Part.bHasColor || BaseMaterial == nullptr)
	{
		return nullptr;
	}
	const FString Key = Part.Color.ToString();
	if (const TObjectPtr<UMaterialInterface>* Found = Paints.Find(Key))
	{
		return *Found;
	}
	UMaterialInstanceDynamic* Mid = UMaterialInstanceDynamic::Create(BaseMaterial, this);
	Mid->SetVectorParameterValue(TEXT("Color"), Part.Color);
	Paints.Add(Key, Mid);
	return Mid;
}
