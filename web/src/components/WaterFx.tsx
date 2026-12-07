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
// - Drop: ~3,000 particles leave the Bambi bucket over RELEASE_S at the end of the helicopter's DROP_MIN hover over the
//   drop point (tracks.ts, as the simulator drops), with the bucket's own motion there (≈ 0). The pilot aims: the
//   release point is set upwind of the target by the drift of a typical particle, so the water lands on the cell the
//   sim wetted. Particles ∝ litres. Effects run in real seconds (the physics of falling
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
import { crewArc, crewPointAt, makeSample, sampleCrew, sampleTrack, type CrewArc, type Track } from "../lib/tracks";
import { groundY, toWorldX, toWorldZ, type TerrainInfo } from "../lib/terrain";
import type { Playhead } from "./Director";
import { SCENE_WATER } from "../lib/probe";
import { meshGroundY } from "../lib/roads";

const G = 9.81;
const DROP_POOL = 4; // drops in the air at once
const DROP_PARTICLES = 3000; // for a full 700 L bucket
const BUCKET_L = 700;
const RELEASE_S = 1.6; // the bucket empties in ~1.5–2 s
const DROP_LIFE_S = 7;
const DROP_SPEED = 15; // m/s, at most (a slow drop pass); the hover gives ≈ 0
const BUCKET_BELOW_HELI_M = 11.5; // Units.tsx: 10 m long line, bucket 1.8 m tall, model origin 2 m above the skids
const SPRAY_POOL = 4; // engines spraying at once
const HOSE_POINTS = 64; // hose drawn as a line on the ground: enough points to follow the slope over a long lay
// The hose lies ON the drawn terrain mesh (meshGroundY, not the smooth DEM height, which can be above or below the mesh
// triangles on a slope) a few cm up, and beside the walk the crew stands on, so it does not cut through their legs. 🔴
const HOSE_LIFT_M = 0.05;
const HOSE_SIDE_M = 0.7;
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
  const before = useMemo(makeSample, []);
  const crewAt = useMemo(() => ({ x: 0, y: 0, out: false }), []);
  const arc = useMemo<CrewArc>(() => ({ out: false, s: 0, from: 0, close: 0 }), []);
  const hosePt = useMemo<[number, number]>(() => [0, 0], []);
  const hoseXY = useMemo(() => new Float32Array(HOSE_POINTS * 2), []);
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
  const startDrop = (e: { from: number; at: number; x: number; y: number; liters: number }, ui: number, now: number) => {
    const slot = active.current.findIndex((d) => d === null || now - d.start > DROP_LIFE_S);
    const k = slot < 0 ? 0 : slot;
    const mat = drops[k];
    const u = mat.uniforms;
    const frame = Math.min(Math.floor(e.at), replay.frames.length - 1);
    sampleTrack(tracks[ui], e.at, sample); // the helicopter is over the drop point, at drop height, at this moment
    const agl = Math.max(8, sample.alt - groundY(info, sample.x, sample.y) - BUCKET_BELOW_HELI_M);
    // The bucket's own motion at the release (tracks.ts: the helicopter hovers over the point for DROP_MIN, so ≈ 0);
    // metres per sim-minute → m/s, capped at a slow drop pass.
    sampleTrack(tracks[ui], e.at - 0.02, before);
    const ex = (sample.x - before.x) / (0.02 * 60);
    const ez = (sample.y - before.y) / (0.02 * 60);
    const v = Math.hypot(ex, ez);
    const k2 = v > DROP_SPEED ? DROP_SPEED / v : 1;
    const vx = ex * k2; // episode +x = east = world +X, episode +y = south = world +Z
    const vz = ez * k2;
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
    // The minute in progress, i → i + 1, is what frame i + 1 records (its events and reasons happened since frame i), the
    // same minute the crew's walk and the drops are drawn from (tracks.ts). Using frame i drew every jet a minute late.
    const minute = Math.min(frame + 1, replay.frames.length - 1);
    const events = (minute > frame ? replay.frames[minute].events : []) as EpisodeEvent[];
    crewIdx.forEach((ui, k) => {
      const pts = sprayPoints.current[k];
      const hose = hoses[k];
      if (!pts || !hose) return;
      const reason = minute > frame ? replay.frames[minute].units[ui].reason : undefined;
      const e = events.find((ev) => ev.type === "spray" && ev.unit === units[ui].id);
      sampleTrack(tracks[ui], pos, sample);
      const crewOut = sampleCrew(tracks[ui], pos, crewAt).out;
      hose.visible = crewOut && (!!e || reason === "hose_setup" || reason === "hose");
      pts.visible = !!e;
      if (!e && !hose.visible) return;
      // On foot: where the simulator recorded the crew. Aboard (older files): the jet leaves from beside the truck.
      // The nozzle: where the simulator recorded the crew at the end of this minute (it sprays once it stands there,
      // after any walk to it); aboard (older files): beside the truck.
      const rec = minute > frame ? replay.frames[minute].units[ui].crew : undefined;
      const nx = e && rec ? rec.x : crewOut ? crewAt.x : sample.x; // episode metres
      const ny = e && rec ? rec.y : crewOut ? crewAt.y : sample.y;
      if (e) {
        const wind = windVector(replay, frame, 0.6, tmp.wind); // near the ground
        const [g0, gx, gz] = groundPlane(info, e.x, e.y);
        const nozzleY = groundY(info, nx, ny) + NOZZLE_HEIGHT_M;
        const climb = g0 - nozzleY;
        // Horizontal distance (and time) when the typical particle comes back down to the target's height.
        // Over the top of the arc first, then down to the target's height (a target uphill is above the nozzle: the
        // old search stopped at its first step there and drew the jet landing at the crew's feet). A target above the
        // top of the arc cannot be reached: range 0, so the caller makes the jet faster.
        const range = (th: number, speed: number): [number, number] => {
          const vh = speed * Math.cos(th);
          const vy = speed * Math.sin(th);
          let t = 0.05;
          let rising = true;
          let top = -Infinity;
          for (; t < 8; t += 0.02) {
            const y = flight(vh, vy, 0, NOMINAL_VT.spray, t)[1];
            if (rising && y < top) rising = false;
            top = Math.max(top, y);
            if (!rising && y <= climb) break;
          }
          if (top < climb) return [0, t];
          return [flight(vh, vy, 0, NOMINAL_VT.spray, t)[0], t];
        };
        // The core must land on the RECORDED cell (V2 audit 2026-11-15). Solve the elevation (−35°…40°: down onto a cell
        // below the nozzle too) for an aim point, see where the core really lands with the wind the shader applies, move
        // the aim point by the miss, again.
        let ax = e.x;
        let ay = e.y;
        let speed = JET_SPEED;
        let th = 0.35;
        let tLand = 1;
        let ux = 1;
        let uy = 0;
        for (let pass = 0; pass < 6; pass++) {
          const reach = Math.hypot(ax - nx, ay - ny) || 1;
          ux = (ax - nx) / reach;
          uy = (ay - ny) / reach;
          // If JET_SPEED cannot carry that far, the drawn jet is faster.
          speed = JET_SPEED;
          while (speed < JET_SPEED_MAX && range(0.7, speed)[0] < reach) speed *= 1.15;
          let lo = -0.6;
          let hi = 0.7;
          for (let it = 0; it < 30; it++) {
            const m = (lo + hi) / 2;
            if (range(m, speed)[0] < reach) lo = m;
            else hi = m;
          }
          th = (lo + hi) / 2;
          tLand = range(th, speed)[1];
          const vh = speed * Math.cos(th);
          const lx = nx + flight(ux * vh, 0, wind.x, NOMINAL_VT.spray, tLand)[0];
          const ly = ny + flight(uy * vh, 0, wind.z, NOMINAL_VT.spray, tLand)[0];
          if (Math.hypot(e.x - lx, e.y - ly) < 0.3) break;
          ax += e.x - lx;
          ay += e.y - ly;
        }
        const u = sprays[k].uniforms;
        u.uOrigin.value.set(toWorldX(info, nx), nozzleY, toWorldZ(info, ny));
        u.uVel.value.set(ux * speed * Math.cos(th), speed * Math.sin(th), uy * speed * Math.cos(th));
        u.uWind.value.copy(wind);
        u.uGround0.value = g0 - gx * (e.x - nx) - gz * (e.y - ny);
        u.uGroundGrad.value.set(gx, gz);
        // Where the core of this jet lands (the shader's formula at the landing time), for the draw check (lib/probe.ts).
        const vh = speed * Math.cos(th);
        SCENE_WATER.sprays.set(units[ui].id, {
          frame: minute,
          nozzle: [nx, ny],
          target: [e.x, e.y],
          lands: [nx + flight(ux * vh, 0, wind.x, NOMINAL_VT.spray, tLand)[0], ny + flight(uy * vh, 0, wind.z, NOMINAL_VT.spray, tLand)[0]],
        });
        u.uRelease.value = -1;
        u.uLife.value = tLand * 1.6 + 0.8; // slow mist stays up longer than the typical particle, then the splash
        u.uTime.value = now;
        u.uScale.value = scale;
        u.uLight.value.copy(tmp.light);
        u.uSeed.value = k * 0.37;
      }
      if (!hose.visible) return;
      // Hose (V3): on the ground from the back of the truck, then along the walk the crew RECORDED from the truck to
      // where it is now (lib/tracks.ts crewArc / crewPointAt), ending at the nozzle: the line is laid where they walked.
      const p = hoseGeo[k].attributes.position as THREE.BufferAttribute;
      const bx = sample.x - Math.sin(sample.heading) * 3.5;
      const by = sample.y - Math.cos(sample.heading) * 3.5;
      const walked = crewArc(tracks[ui], pos, arc).out && arc.s - arc.from > 0.5;
      hoseXY[0] = bx;
      hoseXY[1] = by;
      for (let i = 1; i < HOSE_POINTS; i++) {
        const f = i / (HOSE_POINTS - 1);
        let x = bx + (nx - bx) * f;
        let y = by + (ny - by) * f;
        if (walked && i < HOSE_POINTS - 1) [x, y] = crewPointAt(tracks[ui], arc.from + (arc.s - arc.from) * ((i - 1) / (HOSE_POINTS - 2)), hosePt);
        hoseXY[2 * i] = x;
        hoseXY[2 * i + 1] = y;
      }
      for (let i = 0; i < HOSE_POINTS; i++) {
        // Beside the walk (to its right), easing in from the truck and back onto the nozzle over the last points.
        const a = Math.max(0, i - 1);
        const b = Math.min(HOSE_POINTS - 1, i + 1);
        const dx = hoseXY[2 * b] - hoseXY[2 * a];
        const dy = hoseXY[2 * b + 1] - hoseXY[2 * a + 1];
        const len = Math.hypot(dx, dy);
        const side = len > 1e-3 ? HOSE_SIDE_M * Math.min(1, i / 3, (HOSE_POINTS - 1 - i) / 3) : 0;
        const x = hoseXY[2 * i] + (len > 1e-3 ? (-dy / len) * side : 0);
        const y = hoseXY[2 * i + 1] + (len > 1e-3 ? (dx / len) * side : 0);
        p.setXYZ(i, toWorldX(info, x), meshGroundY(info, x, y) + HOSE_LIFT_M, toWorldZ(info, y));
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
