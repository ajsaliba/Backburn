"""Bridge to the C++ / Unreal Engine wildfire simulator (unreal/, docs/how-unreal-works.md).

    from src.ue_bridge import UnrealWildfireEnv
    env = UnrealWildfireEnv(transport="headless")       # C++ core as a subprocess, no Unreal needed
    env = UnrealWildfireEnv(transport="tcp", port=7777)  # the running Unreal game / editor (bridge mode)

Same Gymnasium API, spaces, masks and info as src.env.wildfire_env.WildfireEnv.
"""

from src.ue_bridge.remote_env import UnrealWildfireEnv

__all__ = ["UnrealWildfireEnv"]
