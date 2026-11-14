// Water released on the fire (D96), visual only: helicopter bucket drops and engine hose streams as particles.
//
// Each particle flies on a closed-form path, computed in the vertex shader from its age — nothing per particle on
// the CPU. Air drag is linear (Stokes-like): with terminal fall speed vt and time constant τ = vt / g,
//   horizontal  x(t) = x0 + w t + (v0 − w) τ (1 − e^(−t/τ))      (relaxes from the release velocity to the wind w)
//   vertical    y(t) = y0 − vt t + (vt + v0y) τ (1 − e^(−t/τ))   (from v0y to falling at vt)
// Two populations: the coherent core (~70 %, vt 26–38 m/s: a 700 L mass falls almost freely, ~2.7 s from 35 m) and the
// mist torn off it (~30 %, vt 3–5 m/s), which drifts downwind and hangs in the air — a column turning into a curtain.
// A particle that reaches the ground (a plane through the impact point with the local slope) splashes: it hops
// and spreads a little and fades within ~0.8 s. Sizes are true-scale "puffs" (0.3–3 m), drawn as soft sprites.
//
// - Drop: ~3,000 particles leave the Bambi bucket over RELEASE_S as the helicopter passes at DROP_SPEED. The pilot
//   aims: the release point is set upwind / short of the target by the drift of a typical particle, so the water
//   lands on the cell the sim wetted. It starts when the playhead passes the moment the helicopter's track is over
//   the drop point (tracks.ts). Particles ∝ litres. Effects run in real seconds (the physics of falling
//   water), so at any playback speed the drop is seen as it would look.
// - Hose: drawn from the truck to the RECORDED crew position while the unit's reason is `hose_setup` or `hose`
//   (D136) or it sprays. Spray: in a minute with a `spray` event a jet leaves that nozzle at the elevation that lands
//   it on the recorded cell (solved with the same drag formula; faster than JET_SPEED if the cell is farther than
//   that carries). Nothing is placed by geometry any more (VIEWER_PLAN V1).
// All numbers 🔴 viewer assumptions (docs/knowledge/assumptions.md).

import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import type { EpisodeEvent } from "../lib/episode";
import type { Replay } from "../lib/replay";
import { SKY } from "../lib/sky";
import { makeSample, sampleCrew, sampleTrack, type Track } from "../lib/tracks";
import { groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";

const G = 9.81;
const DROP_POOL = 4; // drops in the air at once
const DROP_PARTICLES = 3000; // for a full 700 L bucket
const BUCKET_L = 700;
const RELEASE_S = 1.6; // the bucket empties in ~1.5–2 s
const DROP_LIFE_S = 7;
const DROP_SPEED = 15; // m/s, a slow drop pass
const BUCKET_BELOW_HELI_M = 11.5; // Units.tsx: 10 m long line, bucket 1.8 m tall, model origin 2 m above the skids
const SPRAY_POOL = 4; // engines spraying at once
const HOSE_POINTS = 64; // hose drawn as a line on the ground: enough points to follow the slope over a long lay
const SPRAY_PARTICLES = 900;
const JET_SPEED = 24; // m/s at the nozzle (a 1½" line at ~5 bar)
const JET_SPEED_MAX = 90; // the drawn jet speeds up to this if the recorded cell is farther than JET_SPEED carries
const NOZZLE_HEIGHT_M = 1.2;
const NOMINAL_VT = { drop: 32, spray: 14 }; // the core particle used for aiming (most of the water)

const VERT = /* glsl */ `
  uniform float uTime;
  uniform vec3 uOrigin;
  uniform vec3 uVel;
  uniform vec3 uWind;
  uniform float uGround0;
  uniform vec2 uGroundGrad;
  uniform float uRelease;  // > 0: one release spread over this many seconds; < 0: continuous stream
  uniform float uLife;     // continuous stream: particle lifetime
  uniform float uSpread;   // m/s of random initial velocity
  uniform vec2 uVt;        // terminal speed range (mist … big drops)
  uniform vec2 uSize;      // sprite size range, m (big drops … mist)
  uniform float uFrac;     // share of the particles in use (∝ litres)
  uniform float uSeed;
  uniform float uScale;    // pixels per metre at distance 1
  attribute vec4 aRand;
  attribute float aIndex;
  varying float vAlpha;
  varying float vMist;
  #include <fog_pars_vertex>
  void main() {
    vec4 r = fract(aRand + uSeed * vec4(0.618, 0.414, 0.732, 0.236));
    // Two populations: the coherent core (fast, falls almost freely) and the mist torn off it (slow, drifts).
    float mist = 1.0 - smoothstep(0.22, 0.34, r.x);       // ~30 % mist
    float vt = mix(uVt.y, uVt.x, mist) * (0.8 + 0.4 * fract(r.x * 7.31));
    float tau = vt / 9.81;
    float t = uRelease > 0.0 ? uTime - r.y * uRelease : fract(uTime / uLife + r.y) * uLife;
    float ang = r.z * 6.2831853;
    float rad = sqrt(r.w);
    vec3 v0 = uVel + vec3(cos(ang) * rad, (r.w - 0.5) * 0.6, sin(ang) * rad) * uSpread * (0.6 + mist);
    float tt = max(t, 0.0);
    float e = 1.0 - exp(-tt / tau);
    vec3 p;
    p.xz = uOrigin.xz + uWind.xz * tt + (v0.xz - uWind.xz) * tau * e;
    p.y = uOrigin.y - vt * tt + (vt + v0.y) * tau * e;
    // Ground: a plane through the impact area with the local slope. Below it, the particle has landed: splash.
    float ground = uGround0 + dot(uGroundGrad, p.xz - uOrigin.xz);
    float alpha = mix(0.16, 0.045, mist);  // thousands overlap: a dense core, a thin veil of mist
    float size = mix(uSize.x, uSize.y, mist) * (1.0 + mix(0.3, 1.2, mist) * tt); // mist billows as it slows
    if (p.y < ground) {
      float since = (ground - p.y) / vt;    // seconds since it hit (it would have kept falling at ~vt)
      vec2 out2 = normalize(v0.xz - uWind.xz + vec2(0.001)) * 0.4 + vec2(cos(ang), sin(ang));
      p.xz += out2 * since * 6.0;            // the splash runs outward over the ground
      p.y = ground + 0.2 + max(0.0, 3.0 * since - 9.0 * since * since);
      alpha *= 0.35 * exp(-since * 5.0);     // thin sheet, gone in ~0.6 s (the wet ground is the WET overlay)
      size *= 1.0 + since * 2.0;
      if (since > 0.6) alpha = 0.0;
    }
    if (t < 0.0 || aIndex > uFrac) alpha = 0.0;
    vAlpha = alpha;
    vMist = mist;
    vec4 mvPosition = viewMatrix * vec4(p, 1.0);
    gl_Position = projectionMatrix * mvPosition;
    gl_PointSize = alpha > 0.0 ? min(size * uScale / -mvPosition.z, 256.0) : 0.0;
    #include <fog_vertex>
  }
`;
const FRAG = /* glsl */ `
  uniform vec3 uLight;
  varying float vAlpha;
  varying float vMist;
  #include <fog_pars_fragment>
  void main() {
    vec2 c = gl_PointCoord * 2.0 - 1.0;
    float d = dot(c, c);
    if (d > 1.0) discard;
    float soft = exp(-3.0 * d);              // Gaussian puff: no visible sprite edge
    // Drops are clear water (blue-grey, they show what is behind), mist scatters white.
    vec3 col = uLight * mix(vec3(0.62, 0.72, 0.82), vec3(0.92, 0.95, 1.0), vMist);
    gl_FragColor = vec4(col, vAlpha * soft);
    #include <tonemapping_fragment>
    #include <colorspace_fragment>
    #include <fog_fragment>
  }
`;

/** One particle geometry per kind, shared by its emitters (each emitter varies it with uSeed). */
function particleGeometry(count: number): THREE.BufferGeometry {
  const g = new THREE.BufferGeometry();
  const rand = new Float32Array(count * 4);
  const index = new Float32Array(count);
  for (let i = 0; i < count; i++) {
    for (let k = 0; k < 4; k++) rand[4 * i + k] = Math.random();
    index[i] = (i + 0.5) / count;
  }
  g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(count * 3), 3)); // unused: the shader places them
  g.setAttribute("aRand", new THREE.BufferAttribute(rand, 4));
  g.setAttribute("aIndex", new THREE.BufferAttribute(index, 1));
  return g;
}

function particleMaterial(vt: [number, number], size: [number, number], spread: number): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    vertexShader: VERT,
    fragmentShader: FRAG,
    uniforms: THREE.UniformsUtils.merge([
      THREE.UniformsLib.fog,
      {
        uTime: { value: 0 },
        uOrigin: { value: new THREE.Vector3() },
        uVel: { value: new THREE.Vector3() },
        uWind: { value: new THREE.Vector3() },
        uGround0: { value: 0 },
        uGroundGrad: { value: new THREE.Vector2() },
        uRelease: { value: RELEASE_S },
        uLife: { value: 2 },
        uSpread: { value: spread },
        uVt: { value: new THREE.Vector2(...vt) },
        uSize: { value: new THREE.Vector2(...size) },
        uFrac: { value: 1 },
        uSeed: { value: 0 },
        uScale: { value: 800 },
        uLight: { value: new THREE.Color(1, 1, 1) },
      },
    ]),
    transparent: true,
    depthWrite: false,
    fog: true,
  });
}

/** Height and slope of the ground around (x, y): world Y and dY per metre east / south. */
function groundPlane(info: TerrainInfo, x: number, y: number): [number, number, number] {
  const d = 8;
  return [groundY(info, x, y), (groundY(info, x + d, y) - groundY(info, x - d, y)) / (2 * d), (groundY(info, x, y + d) - groundY(info, x, y - d)) / (2 * d)];
}

/** Horizontal distance and height change after time t for one particle (the formulas in the header). */
function flight(v0h: number, v0y: number, w: number, vt: number, t: number): [number, number] {
  const tau = vt / G;
  const e = 1 - Math.exp(-t / tau);
  return [w * t + (v0h - w) * tau * e, -vt * t + (vt + v0y) * tau * e];
}

/** First time a particle is `drop` metres lower than it started (bisection on the vertical formula). */
function fallTime(v0y: number, vt: number, drop: number): number {
  let lo = 0;
  let hi = 30;
  for (let k = 0; k < 40; k++) {
    const mid = (lo + hi) / 2;
    if (flight(0, v0y, 0, vt, mid)[1] > -drop) lo = mid;
    else hi = mid;
  }
  return hi;
}

/** Wind (m/s, world X/Z) of a frame: blowing towards "from" + 180°. */
function windVector(replay: Replay, frame: number, factor: number, out: THREE.Vector3): THREE.Vector3 {
  const w = replay.frames[frame].wind;
  const toward = THREE.MathUtils.degToRad(w.dir + 180);
  return out.set(Math.sin(toward) * w.speed * factor, 0, -Math.cos(toward) * w.speed * factor);
}

interface Drop {
  start: number;
}

interface Props {
  replay: Replay;
  playhead: React.MutableRefObject<Playhead>;
  info: TerrainInfo;
  tracks: Track[];
}

export default function WaterFx({ replay, playhead, info, tracks }: Props) {
  const gl = useThree((s) => s.gl);
  const dropGeo = useMemo(() => particleGeometry(DROP_PARTICLES), []);
  const sprayGeo = useMemo(() => particleGeometry(SPRAY_PARTICLES), []);
  const drops = useMemo(() => Array.from({ length: DROP_POOL }, () => particleMaterial([4, 32], [0.6, 4.0], 7.0)), []);
  const sprays = useMemo(() => Array.from({ length: SPRAY_POOL }, () => particleMaterial([4, 18], [0.12, 1.2], 1.0)), []);
  const dropPoints = useRef<(THREE.Points | null)[]>([]);
  const sprayPoints = useRef<(THREE.Points | null)[]>([]);
  const hoseGeo = useMemo(() => Array.from({ length: SPRAY_POOL }, () => new THREE.BufferGeometry().setAttribute("position", new THREE.BufferAttribute(new Float32Array(HOSE_POINTS * 3), 3))), []);
  const hoseMat = useMemo(() => new THREE.LineBasicMaterial({ color: "#c9b98f" }), []); // canvas fire hose
  const hoses = useMemo(() => hoseGeo.map((g) => Object.assign(new THREE.Line(g, hoseMat), { visible: false, frustumCulled: false })), [hoseGeo, hoseMat]);
  const active = useRef<(Drop | null)[]>(Array(DROP_POOL).fill(null));
  const lastPos = useRef(-1);
  const units = replay.frames[0].units;
  const crewIdx = useMemo(() => units.map((u, i) => (u.type === "crew" ? i : -1)).filter((i) => i >= 0).slice(0, SPRAY_POOL), [units]);
  const sample = useMemo(makeSample, []);
  const crewAt = useMemo(() => ({ x: 0, y: 0, out: false }), []);
  const tmp = useMemo(() => ({ wind: new THREE.Vector3(), size: new THREE.Vector2(), light: new THREE.Color() }), []);

  useEffect(
    () => () => {
      dropGeo.dispose();
      sprayGeo.dispose();
      [...drops, ...sprays].forEach((m) => m.dispose());
      hoseGeo.forEach((g) => g.dispose());
      hoseMat.dispose();
    },
    [dropGeo, sprayGeo, drops, sprays, hoseGeo, hoseMat],
  );

  /** Start a drop: where the bucket is, how fast it moves, and the upwind offset that lands the water on target. */
  const startDrop = (e: { at: number; x: number; y: number; liters: number }, ui: number, now: number) => {
    const slot = active.current.findIndex((d) => d === null || now - d.start > DROP_LIFE_S);
    const k = slot < 0 ? 0 : slot;
    const mat = drops[k];
    const u = mat.uniforms;
    const frame = Math.min(Math.floor(e.at), replay.frames.length - 1);
    sampleTrack(tracks[ui], e.at, sample); // the helicopter is over the drop point, at drop height, at this moment
    const heading = sample.heading;
    const agl = Math.max(8, sample.alt - groundY(info, sample.x, sample.y) - BUCKET_BELOW_HELI_M);
    const vx = Math.sin(heading) * DROP_SPEED; // heading 0 = moving south (+Z)
    const vz = Math.cos(heading) * DROP_SPEED;
    const wind = windVector(replay, frame, 1.1, tmp.wind); // ~20 m up: a little more than the 10 m wind
    // Aim: drift of the typical particle over its fall, removed from the target.
    const t = fallTime(-2, NOMINAL_VT.drop, agl);
    const dx = flight(vx, -2, wind.x, NOMINAL_VT.drop, t)[0];
    const dz = flight(vz, -2, wind.z, NOMINAL_VT.drop, t)[0];
    const [g0, gx, gz] = groundPlane(info, e.x, e.y);
    u.uOrigin.value.set(toWorldX(info, e.x) - dx, g0 + agl, toWorldZ(info, e.y) - dz);
    u.uVel.value.set(vx, -2, vz);
    u.uWind.value.copy(wind);
    u.uGround0.value = g0 - gx * dx - gz * dz; // the ground plane is anchored at the release point
    u.uGroundGrad.value.set(gx, gz);
    u.uFrac.value = Math.min(1, Math.max(0.2, (e.liters || BUCKET_L) / BUCKET_L));
    u.uSeed.value = Math.random();
    active.current[k] = { start: now };
  };

  useFrame(({ clock, camera }) => {
    const now = clock.elapsedTime;
    const pos = playhead.current.position;
    const frame = Math.min(Math.floor(pos), replay.frames.length - 1);
    // Pixels per metre at distance 1 (point sprites are sized in drawing-buffer pixels).
    const fov = THREE.MathUtils.degToRad((camera as THREE.PerspectiveCamera).fov);
    const scale = gl.getDrawingBufferSize(tmp.size).y / (2 * Math.tan(fov / 2));
    tmp.light.copy(SKY.sunColor).multiplyScalar(0.25 + 0.75 * SKY.day * Math.min(1, SKY.sunIntensity / 2.7));

    // Drops whose moment the playhead just passed (tracks.ts: when the bucket is over the drop point).
    // A jump (scrub, or more than a few minutes in one frame) clears the air instead.
    const prev = lastPos.current;
    if (pos > prev && pos - prev <= 6) {
      tracks.forEach((tr, ui) => {
        for (const d of tr.drops) if (d.at > prev && d.at <= pos) startDrop(d, ui, now);
      });
    } else if (pos !== prev) {
      active.current.fill(null);
    }
    lastPos.current = pos;
    drops.forEach((mat, k) => {
      const d = active.current[k];
      const pts = dropPoints.current[k];
      if (!pts) return;
      pts.visible = !!d && now - d.start < DROP_LIFE_S;
      if (!pts.visible || !d) return;
      mat.uniforms.uTime.value = now - d.start;
      mat.uniforms.uScale.value = scale;
      mat.uniforms.uLight.value.copy(tmp.light);
    });

    // Hose and jet (VIEWER_GAPS_2026-11-10, gaps 2 and 3). The hose is out while the simulator says so: reason
    // `hose_setup` or `hose` (D136), or a `spray` event. The nozzle is the RECORDED crew position (D122); the jet
    // runs from there to the recorded `spray` cell, and only in a minute that has a `spray` event.
    const events = replay.frames[frame].events as EpisodeEvent[];
    crewIdx.forEach((ui, k) => {
      const pts = sprayPoints.current[k];
      const hose = hoses[k];
      if (!pts || !hose) return;
      const reason = replay.frames[frame].units[ui].reason;
      const e = events.find((ev) => ev.type === "spray" && ev.unit === units[ui].id);
      sampleTrack(tracks[ui], pos, sample);
      const crewOut = sampleCrew(tracks[ui], pos, crewAt).out;
      hose.visible = crewOut && (!!e || reason === "hose_setup" || reason === "hose");
      pts.visible = !!e;
      if (!e && !hose.visible) return;
      // On foot: where the simulator recorded the crew. Aboard (older files): the jet leaves from beside the truck.
      const nx = crewOut ? crewAt.x : sample.x; // nozzle, episode metres
      const ny = crewOut ? crewAt.y : sample.y;
      if (e) {
        const reach = Math.hypot(e.x - nx, e.y - ny) || 1;
        const ux = (e.x - nx) / reach;
        const uy = (e.y - ny) / reach;
        const [g0, gx, gz] = groundPlane(info, e.x, e.y);
        const nozzleY = groundY(info, nx, ny) + NOZZLE_HEIGHT_M;
        const climb = g0 - nozzleY;
        // Horizontal distance (and time) when the typical particle comes back down to the target's height.
        const range = (th: number, speed: number): [number, number] => {
          let t = 0.05;
          while (t < 8 && flight(speed * Math.cos(th), speed * Math.sin(th), 0, NOMINAL_VT.spray, t)[1] > climb) t += 0.02;
          return [flight(speed * Math.cos(th), speed * Math.sin(th), 0, NOMINAL_VT.spray, t)[0], t];
        };
        // The water must land on the recorded cell: if JET_SPEED cannot carry that far, the drawn jet is faster.
        let speed = JET_SPEED;
        while (speed < JET_SPEED_MAX && range(0.7, speed)[0] < reach) speed *= 1.15;
        // Elevation that lands it on the target (bisection on the range, 2°–40°).
        let lo = 0.03;
        let hi = 0.7;
        for (let it = 0; it < 24; it++) {
          const th = (lo + hi) / 2;
          if (range(th, speed)[0] < reach) lo = th;
          else hi = th;
        }
        const th = (lo + hi) / 2;
        const tLand = range(th, speed)[1];
        const u = sprays[k].uniforms;
        u.uOrigin.value.set(toWorldX(info, nx), nozzleY, toWorldZ(info, ny));
        u.uVel.value.set(ux * speed * Math.cos(th), speed * Math.sin(th), uy * speed * Math.cos(th));
        u.uWind.value.copy(windVector(replay, frame, 0.6, tmp.wind)); // near the ground
        u.uGround0.value = g0 - gx * (e.x - nx) - gz * (e.y - ny);
        u.uGroundGrad.value.set(gx, gz);
        u.uRelease.value = -1;
        u.uLife.value = tLand * 1.6 + 0.8; // slow mist stays up longer than the typical particle, then the splash
        u.uTime.value = now;
        u.uScale.value = scale;
        u.uLight.value.copy(tmp.light);
        u.uSeed.value = k * 0.37;
      }
      if (!hose.visible) return;
      // Hose: on the ground from the back of the truck to the nozzle (a long hose lay when the crew is out).
      const p = hoseGeo[k].attributes.position as THREE.BufferAttribute;
      const bx = sample.x - Math.sin(sample.heading) * 3.5;
      const by = sample.y - Math.cos(sample.heading) * 3.5;
      for (let i = 0; i < HOSE_POINTS; i++) {
        const f = i / (HOSE_POINTS - 1);
        const x = bx + (nx - bx) * f + Math.sin(f * Math.PI * 3) * 0.8; // a hose never lies dead straight
        const y = by + (ny - by) * f + Math.cos(f * Math.PI * 2) * 0.6;
        p.setXYZ(i, toWorldX(info, x), groundY(info, x, y) + 0.12, toWorldZ(info, y));
      }
      p.needsUpdate = true;
      hoseGeo[k].computeBoundingSphere();
    });
  });

  return (
    <group>
      {drops.map((mat, k) => (
        <points key={`d${k}`} ref={(p) => (dropPoints.current[k] = p)} geometry={dropGeo} material={mat} frustumCulled={false} visible={false} renderOrder={5} />
      ))}
      {sprays.map((mat, k) => (
        <points key={`s${k}`} ref={(p) => (sprayPoints.current[k] = p)} geometry={sprayGeo} material={mat} frustumCulled={false} visible={false} renderOrder={5} />
      ))}
      {hoses.map((line, k) => (
        <primitive key={`h${k}`} object={line} />
      ))}
    </group>
  );
}
