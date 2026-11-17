// One place that forgets everything the previous episode left behind (V6, the "episodes mix" fix).
//
// The 3D scene is remounted for every episode (App keys <Scene> on the run id), so its textures, uniforms, particle
// buffers and memos are built fresh and the old WebGL context is released. What survives a remount is module-level
// state shared between the scene and the HUD: the camera mailbox, the probe registries and the crown positions. This
// clears them, so nothing of the old fire, units or trees can be drawn, followed or checked in the new episode.

import type { CameraBus } from "./camera";
import { setCrowns } from "./crowns";
import { SCENE_CREWS, SCENE_HISTORY, SCENE_OVERLAY, SCENE_SITES, SCENE_VEGETATION, SCENE_WATER } from "./probe";

export function resetEpisodeState(bus: CameraBus) {
  bus.follow = null;
  bus.goal = null;
  bus.preset = null;
  bus.units.clear();
  bus.mark = null;
  bus.pick = null;
  bus.view = "orbit";
  SCENE_CREWS.clear();
  SCENE_SITES.clear();
  SCENE_HISTORY.path = [];
  SCENE_WATER.sprays.clear();
  SCENE_WATER.tracks = null;
  SCENE_OVERLAY.data = null;
  SCENE_VEGETATION.footprints = [];
  SCENE_VEGETATION.burnedTrees = null;
  setCrowns(new Map());
}
