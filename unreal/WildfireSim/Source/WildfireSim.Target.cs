using UnrealBuildTool;

public class WildfireSimTarget : TargetRules
{
	public WildfireSimTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("WildfireSim");
	}
}
