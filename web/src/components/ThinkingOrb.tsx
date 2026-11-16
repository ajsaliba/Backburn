// The thinking orb (V6). Inspired by the "orbs" on libraries.dev; recreated here from scratch in CSS (index.css `.orb`):
// no third-party code or asset, so no licence to carry. Two states:
//   breathing — something is loading (the episode, the terrain): a slow swell and glow;
//   working   — the simulator or the commander is computing: the light inside turns, the pulse quickens.

export type OrbState = "breathing" | "working";

export default function ThinkingOrb({ state, size = 28, label }: { state: OrbState; size?: number; label?: string }) {
  return <span className="orb" data-state={state} style={{ width: size, height: size }} role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true} />;
}
