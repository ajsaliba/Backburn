"""FLEETWATCH (D228): the admin PCs watch the training PCs and send them commands over the LAN.

    training PC                                             admin PC
    ┌──────────────────────────────┐   TCP, by IP address   ┌───────────────────────────┐   HTTP + SSE   ┌─────────┐
    │ SENTRY (terminal)            │ ─────────────────────► │ WATCHTOWER (hub)          │ ─────────────► │ LOOKOUT │
    │  runs train.cmd as its child │   SIGNAL handshake,    │  every PC's last status,  │ ◄───────────── │ browser │
    │  reads the run's train.jsonl │ ◄───────────────────── │  commands, replies        │  pause / stop  └─────────┘
    └──────────────────────────────┘   status ↑ commands ↓  └───────────────────────────┘

- SIGNAL (`signal.py`): the protocol. Mutual challenge-response handshake with a shared token, then every message is
  numbered and signed, so nobody on the LAN can inject a "stop" or replay an old one.
- SENTRY (`sentry/`): runs on each training PC, in a terminal. It starts the training command as a child process,
  reports its progress and the machine's load, and executes the admins' commands (pause, resume, stop, log).
- WATCHTOWER (`watchtower/`): runs on each admin PC. It accepts the SENTRY connections, keeps their status and
  forwards the admin's commands; it serves LOOKOUT and pushes every change to it.
- LOOKOUT (`fleet-ui/`): the admin's web page (React + TypeScript + Tailwind).

The training PC opens the connection (to the admin PC's IP), so nothing on a training PC listens on the network.
Several admin PCs: give SENTRY several `--hub` addresses; each hub sees the PC and can command it.
Standard library only (like BEACON): nothing to install on a training PC beyond the locked training environment.
Numbers: configs/fleet.yaml. Explained in docs/how-fleet-works.md.
"""
