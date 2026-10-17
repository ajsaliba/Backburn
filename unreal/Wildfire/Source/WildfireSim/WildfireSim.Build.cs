// WildfireSim: the simulation itself (cells, fire physics, unit scripts, environment API,
// baseline commanders, RL bridge). It never draws anything, so it also runs headless
// (automation tests, the training server commandlet).

using UnrealBuildTool;

public class WildfireSim : ModuleRules
{
	public WildfireSim(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		PublicDependencyModuleNames.AddRange(new string[]
		{
			"Core",
			"CoreUObject",
			"Engine",
			"DeveloperSettings",
		});

		PrivateDependencyModuleNames.AddRange(new string[]
		{
			"Json",
			"Sockets",
			"Networking",
		});
	}
}
