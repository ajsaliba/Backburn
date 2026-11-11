"""Live server (D124): a session streams the header, every frame of the episode (format v2) and the ending."""

import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from scripts.check_episode import check_episode
from src.env.wildfire_env import WildfireEnv
from src.server.live import Handler, LiveServer


def _serve(live: LiveServer) -> tuple[ThreadingHTTPServer, str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    server.live = live
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/api"


def _post(url: str, body: dict) -> dict:
    req = urllib.request.Request(
        url, json.dumps(body).encode(), {"Content-Type": "application/json"}, method="POST"
    )
    return json.loads(urllib.request.urlopen(req, timeout=60).read())


def test_a_live_session_streams_a_whole_format_v2_episode():
    live = LiveServer()
    live.envs["train|"] = WildfireEnv(record=True, map_source="synthetic")  # no tile loading in the test
    server, base = _serve(live)
    try:
        started = _post(f"{base}/live", {"policy": "nearest", "seed": 3, "speed": 60})
        sid = started["session_id"]
        map_file = json.loads(urllib.request.urlopen(f"{base}/live/{sid}/map", timeout=60).read())
        assert "flaming_min" in map_file["layers"]
        episode, event = {"frames": []}, None
        for raw in urllib.request.urlopen(f"{base}/live/{sid}/events", timeout=120):
            line = raw.decode().rstrip("\n")
            if line.startswith("event:"):
                event = line[7:]
            elif line.startswith("data:"):
                data = json.loads(line[6:])
                if event == "header":
                    episode.update(data)
                elif event == "frames":
                    episode["frames"] += data
                elif event == "ending":
                    episode["ending"] = data
                    break
        assert [f["t"] for f in episode["frames"]] == list(range(len(episode["frames"])))
        assert all("decision" in f for f in episode["frames"][:-1] if f["t"] % 5 == 0)
        assert check_episode(episode, *map_file["size"]) == []
        assert _post(f"{base}/live/{sid}/cmd", {"cmd": "pause"}) == {"ok": True}
    finally:
        server.shutdown()


def _stream(base: str, sid: str) -> dict:
    """Read one session's event stream into an episode dict (header, frames, ending)."""
    episode, event = {"frames": []}, None
    for raw in urllib.request.urlopen(f"{base}/live/{sid}/events", timeout=120):
        line = raw.decode().rstrip("\n")
        if line.startswith("event:"):
            event = line[7:]
        elif line.startswith("data:"):
            data = json.loads(line[6:])
            if event == "header":
                episode.update(data)
            elif event == "frames":
                episode["frames"] += data
            elif event == "ending":
                episode["ending"] = data
                return episode
    return episode


def test_live_equals_replay_same_seed_identical_frames():
    """Step 6: a live episode and a recorded one (scripts/make_sample_episode.py's `play`) with the same seed, hour and
    policy are identical frame for frame, also for a second session on the server's reused env."""
    from scripts.make_sample_episode import play
    from src.server.live import reset_options

    body = {"policy": "nearest", "seed": 5, "hour": 10.0, "speed": 60}
    replay_env = WildfireEnv(record=True, map_source="synthetic", policy_name="nearest")
    play(replay_env, "nearest", 5, reset_options(body, None))
    replay = json.loads(json.dumps(replay_env.recorder.to_dict()))  # what a saved file holds
    assert replay["header"]["start_hour"] == 10.0 and replay["header"]["map"]["k_rot90"] == 0

    live = LiveServer()
    live.envs["train|"] = WildfireEnv(record=True, map_source="synthetic")
    server, base = _serve(live)
    try:
        _post(f"{base}/live", {"policy": "nearest", "seed": 2, "speed": 60})  # another episode first: env reuse
        for _ in range(2):
            sid = _post(f"{base}/live", body)["session_id"]
            episode = _stream(base, sid)
            assert len(episode["frames"]) == len(replay["frames"])
            for got, want in zip(episode["frames"], replay["frames"], strict=True):
                assert got == want, f"frame t={want['t']} differs"
            assert episode["ending"] == replay["ending"]
            skip = {"run_id"}
            assert {k: v for k, v in episode["header"].items() if k not in skip} == {
                k: v for k, v in replay["header"].items() if k not in skip
            }
    finally:
        server.shutdown()


def test_live_hour_parameter():
    """POST /api/live {hour}: the episode starts at that local hour; an hour outside [0, 24) is a 400."""
    live = LiveServer()
    live.envs["train|"] = WildfireEnv(record=True, map_source="synthetic")
    server, base = _serve(live)
    try:
        _post(f"{base}/live", {"policy": "do_nothing", "seed": 1, "hour": 21.5})
        assert live.session.env.scenario.start_hour == 21.5
        assert live.session.env.recorder.header["start_hour"] == 21.5
        try:
            _post(f"{base}/live", {"policy": "do_nothing", "seed": 1, "hour": 25})
            raise AssertionError("hour 25 was accepted")
        except urllib.error.HTTPError as err:
            assert err.code == 400
    finally:
        server.shutdown()
