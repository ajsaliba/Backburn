# Wildfire RL: project website

A one-page website that describes the Wildfire Containment RL project: the problem, the approach, the simulator, the
learning setup, the evaluation, the roadmap, the code and the team. It is not a simulator (the replay viewer is in
`../web`).

- **Stack:** React 18 + TypeScript + Tailwind CSS 4 (built by Vite) · Node.js + Express 5 API · Cloudflare Workers
  in production
- **Text:** everything the page says is in [`shared/content.ts`](shared/content.ts)
- **Built by:** Antonios Saliba and Charbel Chaaya

```
npm ci            # install (Node ≥ 22)
npm run dev       # http://localhost:5174 (API on :3001)
npm test          # tests
npm run build     # production build
npm run cf:deploy # deploy to Cloudflare Workers
```

Full documentation (structure, request flow, design rules, CI, Cloudflare setup step by step, troubleshooting):
[`docs/how-site-works.md`](../docs/how-site-works.md).
