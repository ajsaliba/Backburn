using UnrealBuildTool;

public class WildfireSimEditorTarget : TargetRules
{
	public WildfireSimEditorTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Editor;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("WildfireSim");
	}
}
