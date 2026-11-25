# fleet-ui/ — LOOKOUT (FLEETWATCH, D228)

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
- Look: the viewer's "Fireline" tokens on a small scale (`src/index.css`): ember colour only for things that need an
  admin.
