// Wildfire: everything you see. Terrain, vegetation, flames and smoke, unit models, camera,
// HUD and the sun. It reads the simulation through UWildfireSimSubsystem and never changes physics.

using UnrealBuildTool;

public class Wildfire : ModuleRules
{
	public Wildfire(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core",
			"CoreUObject",
			"Engine",
			"InputCore",
			"EnhancedInput",
			"DeveloperSettings",
			"WildfireSim",
		});

		PrivateDependencyModuleNames.AddRange(new string[]
		{
			"Slate",
			"SlateCore",
			"UMG",
			"ProceduralMeshComponent",
			"MeshDescription",
			"StaticMeshDescription",
			"SunPosition",
			"GeoReferencing",
			"RenderCore",
		});
	}
}
