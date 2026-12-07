// Brain mode big view (D242): the Brain mode panel on a whole browser tab (?run=<id>&brain=page), for a projector or
// a second screen. It loads the same files as the simulator (episode, map, brain trace) but no 3D scene.
// Playback: when a simulator tab plays the same episode, it leads and this page follows it (lib/brainLink.ts); this
// page's buttons then move the simulator too. With no simulator tab, this page plays the episode by itself.

import { useCallback, useEffect, useRef, useState } from "react";
import { listBrains, loadBrain, type BrainIndexEntry, type BrainTrace } from "../lib/brain";
import { openLink, simulatorUrl, type LinkMessage } from "../lib/brainLink";
import {
  listRuns,
  listTiles,
  loadEpisode,
  loadMap,
  openEpisode,
} from "../lib/data";
import { mapTitle, registerTiles } from "../lib/labels";
import { Replay } from "../lib/replay";
import BrainPanel from "./BrainPanel";
import BrainSwitcher from "./BrainSwitcher";
import type { Playhead } from "./Director";
import ThinkingOrb from "./ThinkingOrb";

const SPEED = 5; // sim-minutes per real second when this page plays alone (= the simulator's default: one decision per second)
const LINK_TIMEOUT_MS = 1500; // no message from a simulator tab for this long = not linked

interface Loaded {
  runId: string;
  replay: Replay;
  trace: BrainTrace;
  windowM: number;
  title: string;
}

export default function BrainPage() {
  const runId = new URLSearchParams(window.location.search).get("run") ?? "";
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [brains, setBrains] = useState<BrainIndexEntry[]>([]); // the map + version picker's choices
  useEffect(() => {
    listBrains().then(setBrains);
  }, []);
  const [error, setError] = useState("");
  const [frame, setFrame] = useState(0);
  const [, redraw] = useState(0);
  const [linked, setLinked] = useState(false);
  const playhead = useRef<Playhead>({
    position: 0,
    playing: false,
    speed: SPEED,
  });
  const lastSim = useRef(0);
  const link = useRef<ReturnType<typeof openLink> | null>(null);

  // Load the episode, its map and its brain trace (the same files the simulator reads).
  useEffect(() => {
    let cancelled = false;
    (async () => {
      if (!runId)
        throw new Error(
          "No episode given: open the big view from Brain mode in the simulator.",
        );
      const names = listTiles()
        .then(registerTiles)
        .catch(() => undefined); // place names for the title; optional
      const run = (await listRuns()).find((r) => r.id === runId);
      if (!run) throw new Error(`Episode ${runId} is not in runs/index.json.`);
      const [raw, map, trace] = await Promise.all([
        loadEpisode(run.id),
        loadMap(run.map),
        loadBrain(run.id),
      ]);
      const episode = openEpisode(raw, map);
      const nonfuel = Uint8Array.from(map.layers.fuel, (f) => (f < 0 ? 1 : 0));
      const replay = new Replay(
        episode,
        nonfuel,
        map.layers.landcover,
        map.layers.flaming_min,
      );
      await names;
      if (cancelled) return;
      // start on the first decision (frame of its minute)
      const first = Math.max(
        0,
        replay.frames.findIndex((f) => f.t >= trace.decisions[0].t),
      );
      playhead.current.position = first;
      setFrame(first);
      setLoaded({
        runId: run.id,
        replay,
        trace,
        windowM: map.size[0] * map.cell_m,
        title: mapTitle(map),
      });
    })().catch(
      (e) => !cancelled && setError(e instanceof Error ? e.message : String(e)),
    );
    return () => {
      cancelled = true;
    };
  }, [runId]);

  useEffect(() => {
    document.title = loaded ? `Big view Brain · ${loaded.title}` : "Big view Brain";
  }, [loaded]);

  // The link to a simulator tab: follow its playhead while it sends; check every 500 ms whether it is still there.
  useEffect(() => {
    link.current = openLink((m: LinkMessage) => {
      if (m.kind !== "sim" || m.run !== runId) return;
      lastSim.current = performance.now();
      playhead.current.position = m.position;
      playhead.current.playing = m.playing;
      setLinked(true);
      setFrame(Math.floor(m.position));
      redraw((n) => n + 1);
    });
    const id = window.setInterval(
      () => setLinked(performance.now() - lastSim.current < LINK_TIMEOUT_MS),
      500,
    );
    return () => {
      window.clearInterval(id);
      link.current?.close();
    };
  }, [runId]);

  // Playing alone: advance the playhead in real time (one sim-minute = one frame).
  useEffect(() => {
    if (!loaded || linked) return;
    let raf = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const dt = (now - last) / 1000;
      last = now;
      const ph = playhead.current;
      if (ph.playing) {
        const end = loaded.replay.frames.length - 1;
        ph.position = Math.min(end, ph.position + ph.speed * dt);
        if (ph.position >= end) ph.playing = false;
        setFrame((f) =>
          f === Math.floor(ph.position) ? f : Math.floor(ph.position),
        );
        if (!ph.playing) redraw((n) => n + 1);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [loaded, linked]);

  // The panel moved the playhead (a step, a click on the strip, play / pause): show it, and tell the simulator tab.
  const onChange = useCallback(() => {
    const ph = playhead.current;
    setFrame(Math.floor(ph.position));
    redraw((n) => n + 1);
    if (linked)
      link.current?.send({
        kind: "cmd",
        run: runId,
        position: ph.position,
        playing: ph.playing,
      });
  }, [linked, runId]);
  const onSlot = useCallback(
    (slot: number | null) =>
      link.current?.send({ kind: "slot", run: runId, slot }),
    [runId],
  );
  const openSimulator = useCallback(
    () => window.open(simulatorUrl(runId), "_blank", "noopener"),
    [runId],
  );

  if (error)
    return (
      <div className="brain-dashboard grid h-full place-items-center p-6">
        <div className="surface max-w-[560px] rounded-2xl p-5">
          <h1 className="text-head font-semibold text-fg">
            Big view Brain: could not open it
          </h1>
          <p className="mt-2 text-body text-muted">{error}</p>
          <a className="btn mt-4" href={window.location.pathname}>
            Open the simulator
          </a>
        </div>
      </div>
    );
  if (!loaded)
    return (
      <div className="brain-dashboard grid h-full place-items-center">
        <div className="flex items-center gap-3 text-body text-muted">
          <ThinkingOrb state="working" size={20} /> Opening the network's brain
          trace…
        </div>
      </div>
    );
  return (
    <div className="brain-dashboard h-full">
      <BrainPanel
        trace={loaded.trace}
        replay={loaded.replay}
        frame={frame}
        playhead={playhead}
        onChange={onChange}
        onClose={() => window.close()}
        windowM={loaded.windowM}
        variant="page"
        onSlot={onSlot}
        link={{ linked, openSimulator }}
        switcher={
          <BrainSwitcher
            brains={brains}
            runId={loaded.runId}
            // another fire or version = another episode: reopen this tab on it (the simulator tab links by run id)
            onPick={(id) => window.location.assign(`${window.location.pathname}?run=${encodeURIComponent(id)}&brain=page`)}
          />
        }
      />
    </div>
  );
}
