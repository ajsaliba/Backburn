// ?perf=1 probe: measures every frame, publishes once per second (overlay text + window.__perf).
//
// three.js resets renderer.info at every render() call, and with bloom a frame has several passes, so the
// default counters would show only the last pass. We switch the auto-reset off, read the totals once per
// frame (this useFrame runs before the frame is drawn, so it sees the whole previous frame), then reset.
// No allocation per frame: frame times go into a preallocated ring buffer; the overlay is written straight
// into the DOM once per second, never through React state (that would itself cost commits).

import { useFrame, useThree } from "@react-three/fiber";
import { useEffect, useRef } from "react";
import * as THREE from "three";
import { reactCommits, type PerfStats } from "../lib/perf";

const RING = 600; // frame times kept for the p95 (≈ 5–10 s)

export default function PerfProbe({ level }: { level: string }) {
  const { gl, camera } = useThree();
  const tmp = useRef({ a: new THREE.Vector3(), b: new THREE.Vector3() });
  const controls = useThree((st) => st.controls) as unknown as { target?: { x: number; z: number } } | null;
  const s = useRef({
    times: new Float32Array(RING),
    sorted: new Float32Array(RING),
    n: 0,
    head: 0,
    frames: 0,
    windowStart: performance.now(),
    commitsAtStart: 0,
    sceneAtStart: 0,
    calls: 0,
    triangles: 0,
  });

  const gpu = useRef("");
  useEffect(() => {
    const ctx = gl.getContext();
    const ext = ctx.getExtension("WEBGL_debug_renderer_info");
    gpu.current = String(ext ? ctx.getParameter(ext.UNMASKED_RENDERER_WEBGL) : ctx.getParameter(ctx.RENDERER))
      .replace(/^ANGLE \((.*)\)$/, "$1")
      .replace(/ Direct3D.*$/, "");
    gl.info.autoReset = false;
    return () => {
      gl.info.autoReset = true;
    };
  }, [gl]);

  useFrame((_, delta) => {
    const st = s.current;
    st.times[st.head] = delta * 1000;
    st.head = (st.head + 1) % RING;
    st.n = Math.min(st.n + 1, RING);
    st.frames += 1;
    st.calls = gl.info.render.calls; // totals of the previous frame, all passes
    st.triangles = gl.info.render.triangles;
    gl.info.reset();

    const now = performance.now();
    const elapsed = now - st.windowStart;
    if (elapsed < 1000) return;
    st.sorted.set(st.times);
    const sorted = st.sorted.subarray(0, st.n).sort();
    const canvas = gl.domElement;
    const memory = (performance as unknown as { memory?: { usedJSHeapSize: number } }).memory;
    const stats: PerfStats = {
      fps: (st.frames * 1000) / elapsed,
      frameMsP95: sorted[Math.floor(0.95 * (st.n - 1))],
      drawCalls: st.calls,
      triangles: st.triangles,
      geometries: gl.info.memory.geometries,
      textures: gl.info.memory.textures,
      canvas: `${canvas.clientWidth}×${canvas.clientHeight} @ ${gl.getPixelRatio().toFixed(2)}`,
      heapMB: memory ? memory.usedJSHeapSize / 2 ** 20 : null,
      // React's <Profiler> does nothing in production builds: count commits with `npm run dev`.
      reactCommitsPerSec: import.meta.env.PROD ? NaN : ((reactCommits.count - st.commitsAtStart) * 1000) / elapsed,
      sceneCommitsPerSec: import.meta.env.PROD ? NaN : ((reactCommits.scene - st.sceneAtStart) * 1000) / elapsed,
      target: [controls?.target?.x ?? 0, controls?.target?.z ?? 0],
      northOnScreenDeg: northOnScreen(camera, controls?.target ?? { x: 0, z: 0 }, tmp.current),
      gpu: gpu.current,
      flags: `${level} · ${window.location.search || "(no flags)"}`,
    };
    window.__perf = stats;
    const el = document.getElementById("perf-overlay");
    if (el) {
      el.textContent =
        `${stats.fps.toFixed(0)} FPS · p95 ${stats.frameMsP95.toFixed(1)} ms · ${stats.drawCalls} calls · ` +
        `${(stats.triangles / 1e6).toFixed(2)} M tris · ${stats.geometries} geo · ${stats.textures} tex · ` +
        `${stats.canvas} · heap ${stats.heapMB?.toFixed(0) ?? "?"} MB · ` +
        `${Number.isNaN(stats.reactCommitsPerSec) ? "commits n/a (prod)" : `${stats.reactCommitsPerSec.toFixed(1)} commits/s (scene ${stats.sceneCommitsPerSec.toFixed(1)})`} · ${level} · ${stats.gpu}`;
    }
    st.frames = 0;
    st.windowStart = now;
    st.commitsAtStart = reactCommits.count;
    st.sceneAtStart = reactCommits.scene;
  });

  return null;
}

/** Screen direction of world north (−Z) at the orbit point, degrees clockwise from screen-up. Called once a second. */
function northOnScreen(camera: THREE.Camera, target: { x: number; z: number }, t: { a: THREE.Vector3; b: THREE.Vector3 }): number {
  t.a.set(target.x, 0, target.z).project(camera);
  t.b.set(target.x, 0, target.z - 100).project(camera); // 100 m north (Z points south)
  return THREE.MathUtils.radToDeg(Math.atan2(t.b.x - t.a.x, t.b.y - t.a.y)); // NDC y points up
}
