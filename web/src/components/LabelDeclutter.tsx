// Label declutter (REALISM_BRIEF Part C / VIEWER_BRIEF V7): labels over the 3D view never overlap each other and
// never cover the HUD.
//
// The labels are drei <Html> elements (Units.tsx: ".unit-label", Logistics.tsx: ".place-label"), placed by drei
// every frame. Ten times a second this pass reads their screen rectangles and walks them in priority order:
// unit labels first (they change, and the user follows units), then place labels. A label that overlaps one already
// placed, or any HUD panel (".glass"), is hidden. When a unit label hides another unit's label, the visible one
// shows "+N" (data-more, drawn by CSS) — stacked units are merged instead of drawn on top of each other.
// Hiding uses `visibility`, so the hidden label keeps its size and the next pass can bring it back.
//
// V2c: from far the map is kept clean. Labels are drawn only when the view is zoomed in (CameraRig.tsx sets
// <html data-labels="all"> closer than LABEL_ZOOM_M, or while a unit is followed); from farther, only the label the
// pointer is near (HOVER_PX) is shown. The units keep their constant-size icons and the places their models.

import { useEffect } from "react";

const EVERY_MS = 100;
const GAP_PX = 3;
const HOVER_PX = 56; // a label within this distance of the pointer is shown when zoomed out 🔴

const overlaps = (a: DOMRect, b: DOMRect, gap: number) =>
  a.left < b.right + gap && b.left < a.right + gap && a.top < b.bottom + gap && b.top < a.bottom + gap;

export default function LabelDeclutter() {
  useEffect(() => {
    let raf = 0;
    let last = 0;
    const pointer = { x: -1e6, y: -1e6 };
    const move = (e: PointerEvent) => {
      pointer.x = e.clientX;
      pointer.y = e.clientY;
    };
    window.addEventListener("pointermove", move);
    const pass = (now: number) => {
      raf = requestAnimationFrame(pass);
      if (now - last < EVERY_MS) return;
      last = now;
      const units = [...document.querySelectorAll<HTMLElement>(".unit-label")];
      const places = [...document.querySelectorAll<HTMLElement>(".place-label")];
      const hud = [...document.querySelectorAll<HTMLElement>(".glass, [data-hud], #perf-overlay, #top-bar")]
        .map((el) => el.getBoundingClientRect())
        .filter((r) => r.width > 0);
      const placed: { rect: DOMRect; el: HTMLElement; more: number }[] = [];
      const hoverOnly = document.documentElement.dataset.labels === "hover";
      for (const el of [...units, ...places]) {
        const rect = el.getBoundingClientRect();
        if (rect.width === 0) continue; // not laid out (labels switched off, off-screen)
        if (hoverOnly) {
          const dx = Math.max(rect.left - pointer.x, 0, pointer.x - rect.right);
          const dy = Math.max(rect.top - pointer.y, 0, pointer.y - rect.bottom);
          if (Math.hypot(dx, dy) > HOVER_PX) {
            el.style.visibility = "hidden";
            continue;
          }
        }
        const hit = placed.find((p) => overlaps(p.rect, rect, GAP_PX));
        if (hit || hud.some((h) => overlaps(h, rect, 0))) {
          el.style.visibility = "hidden";
          if (hit && hit.el.classList.contains("unit-label") && el.classList.contains("unit-label")) hit.more++;
          continue;
        }
        el.style.visibility = "visible";
        placed.push({ rect, el, more: 0 });
      }
      for (const p of placed) {
        if (p.more) p.el.dataset.more = `+${p.more}`;
        else delete p.el.dataset.more;
      }
    };
    raf = requestAnimationFrame(pass);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("pointermove", move);
    };
  }, []);
  return null;
}
