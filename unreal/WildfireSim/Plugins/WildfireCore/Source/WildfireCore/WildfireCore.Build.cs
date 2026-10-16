// WildfireCore: the wildfire simulator (pure C++ in Private/Core, shared with unreal/core_build) plus the
// Unreal pieces around it — AWildfireSimActor (terrain/fire/unit view, demo + bridge modes) and the TCP bridge.
using System.IO;
using UnrealBuildTool;

public class WildfireCore : ModuleRules
{
	public WildfireCore(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;

		// The simulation core lives in Private/Core and is plain C++17 (no exceptions, no RTTI), so it compiles
		// identically here and in the standalone CMake build used by the Python parity tests.
		PrivateIncludePaths.Add(Path.Combine(ModuleDirectory, "Private", "Core"));

		// Core files have file-local helpers in anonymous namespaces; keep them out of unity blobs.
		bUseUnity = false;

		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "ProceduralMeshComponent" });
		PrivateDependencyModuleNames.AddRange(new string[] { "Sockets", "Networking" });
	}
}
