# fleet-ui/ — LOOKOUT (FLEETWATCH, D228, D252)

The admin console of FLEETWATCH: the fleet (left), the selected PC with its 72-hour budget strip, commands and tabs
(right), the fleet's events. Served by
WATCHTOWER (`src/fleet/watchtower/_http.py`) from `fleet-ui/dist` at http://127.0.0.1:8791. It never talks to a
training PC directly: everything goes through the hub's API (`src/lib/api.ts`).

- Stack (same as `web/` and `site/`): Vite + React 18 + TypeScript + Tailwind 4; tests with `tsx --test`.
- `npm ci` · `npm run dev` (port 5174, `/api` → a hub on this PC; start `scripts/fleet_demo.py` for live data) ·
  `npm test` · `npm run typecheck` · `npm run build`.
- Pure logic (formatting, which button is enabled, badge colour, event feed) lives in `src/lib/fleet.ts` and is
  tested in `src/lib/fleet.test.ts`; components only render.
- Data shapes: `src/lib/types.ts` mirrors `Watchtower.snapshot()` and `Sentry.status()`. Change both sides together.
- Every POST carries `X-Fleet-UI: 1` (the hub's CSRF guard). Stop always goes through `StopDialog` (type the name).
- Derived numbers (budget, plan fit, sparklines) are pure functions in `src/lib/budget.ts` / `history.ts`, tested.
- Screens and their meaning: `docs/FLEETWATCH_GUIDE.md`; refresh its screenshots after a visible change.
- Look (D252): the viewer's V7 "Fireline" look. `src/index.css` COPIES the token values of `web/src/tokens.css` (a
  separate package cannot import it): change the palette in `web/` first, then here. Use the utilities (`surface`,
  `card`, `telemetry`, `heat-fill`, `hazard`, `chip`, `btn`, `pill-tab`), never raw hex. Yellow = interface, green =
  training, amber = paused, red = needs an admin, blue = machine load; ember only inside the heat line (ember = fire).
- Website demo (D253): `vite build --mode demo` (site `npm run build:lookout`, served at `/lookout/`) sets `DEMO` in
  `src/lib/api.ts`, which then uses `DemoFleet` (`src/lib/demo.ts`, in-browser, no network) instead of the hub. Keep
  `demo.ts` producing the same `Snapshot` shape when `types.ts` changes.
- `busy` is per PC; a command's answer is a toast with `replyTone` (ok / pending / bad). Help opens once on the first
  visit and on `?` (`HelpDialog.tsx`). Architecture and every file: `docs/system/components/lookout/TECHNICAL.md`.
