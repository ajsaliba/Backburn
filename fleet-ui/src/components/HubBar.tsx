// Top bar: which hub this is, whether the live stream is up, how training PCs reach it, and the fleet's counts.
import { useState } from "react";
import type { StreamState } from "../lib/api";
import { summary } from "../lib/fleet";
import type { Snapshot } from "../lib/types";

const STREAM_TEXT: Record<StreamState, string> = { connecting: "connecting", live: "live", lost: "hub lost, retrying" };
const STREAM_DOT: Record<StreamState, string> = { connecting: "bg-idle", live: "bg-ok", lost: "bg-bad" };

export function HubBar({ snap, stream }: { snap: Snapshot | null; stream: StreamState }) {
  const s = summary(snap);
  return (
    <header className="sticky top-0 z-20 border-b bg-bg/90 backdrop-blur">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
        <div className="flex items-baseline gap-2">
          <h1 className="text-lg font-semibold tracking-tight">
            LOOKOUT <span className="font-normal text-muted">· training fleet</span>
          </h1>
        </div>
        <div className="flex items-center gap-2 text-sm" aria-live="polite">
          <span className={`inline-block size-2 rounded-full ${STREAM_DOT[stream]}`} aria-hidden />
          <span className="text-muted">
            WATCHTOWER <span className="text-text">{snap?.hub.name ?? "…"}</span> · {STREAM_TEXT[stream]}
          </span>
        </div>
        <dl className="flex gap-4 text-sm">
          <Stat term="online" value={`${s.online}/${s.total}`} />
          <Stat term="training" value={String(s.running)} />
          <Stat term="need attention" value={String(s.attention)} alarm={s.attention > 0} />
        </dl>
        <div className="flex flex-wrap items-center gap-2 lg:ml-auto">
          <span className="label">PCs dial</span>
          {snap?.hub.addresses.map((ip) => <Address key={ip} text={`${ip}:${snap.hub.link_port}`} />)}
          {snap && snap.hub.addresses.length === 0 && <span className="text-sm text-muted">no LAN address found</span>}
        </div>
      </div>
    </header>
  );
}

function Stat({ term, value, alarm = false }: { term: string; value: string; alarm?: boolean }) {
  return (
    <div className="flex items-baseline gap-1.5">
      <dt className="label">{term}</dt>
      <dd className={alarm ? "font-semibold text-bad" : "font-medium"}>{value}</dd>
    </div>
  );
}

function Address({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      className="btn font-mono"
      title="Copy: the address to give SENTRY with -Hub"
      onClick={() => {
        void navigator.clipboard?.writeText(text.split(":")[0]).then(() => {
          setCopied(true);
          window.setTimeout(() => setCopied(false), 1200);
        });
      }}
    >
      {copied ? "copied" : text}
    </button>
  );
}
