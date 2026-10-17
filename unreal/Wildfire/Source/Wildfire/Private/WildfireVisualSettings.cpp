#include "WildfireVisualSettings.h"

#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialParameterCollection.h"

UWildfireVisualSettings::UWildfireVisualSettings()
{
	SectionName = TEXT("Visuals");
	TerrainMaterial = TSoftObjectPtr<UMaterialInterface>(FSoftObjectPath(TEXT("/Game/Wildfire/Materials/M_Terrain.M_Terrain")));
	FoliageMaterial = TSoftObjectPtr<UMaterialInterface>(FSoftObjectPath(TEXT("/Game/Wildfire/Materials/M_Foliage.M_Foliage")));
	FlameMaterial = TSoftObjectPtr<UMaterialInterface>(FSoftObjectPath(TEXT("/Game/Wildfire/Materials/M_Flame.M_Flame")));
	SmokeMaterial = TSoftObjectPtr<UMaterialInterface>(FSoftObjectPath(TEXT("/Game/Wildfire/Materials/M_Smoke.M_Smoke")));
	UnitMaterial = TSoftObjectPtr<UMaterialInterface>(FSoftObjectPath(TEXT("/Game/Wildfire/Materials/M_Unit.M_Unit")));
	WaterDropMaterial = TSoftObjectPtr<UMaterialInterface>(FSoftObjectPath(TEXT("/Game/Wildfire/Materials/M_WaterDrop.M_WaterDrop")));
	MarkerMaterial = TSoftObjectPtr<UMaterialInterface>(FSoftObjectPath(TEXT("/Game/Wildfire/Materials/M_Marker.M_Marker")));
	ParameterCollection = TSoftObjectPtr<UMaterialParameterCollection>(FSoftObjectPath(TEXT("/Game/Wildfire/Materials/MPC_Wildfire.MPC_Wildfire")));
}
