// Game module: game mode (spawns the simulator, sun and sky), orbit camera and HUD. The simulator itself
// is in the WildfireCore plugin.
using UnrealBuildTool;

public class WildfireSim : ModuleRules
{
	public WildfireSim(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "InputCore", "WildfireCore" });
	}
}
