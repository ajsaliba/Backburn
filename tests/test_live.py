"""Live server (D124): a session streams the header, every frame of the episode (format v2) and the ending."""

import json
import threading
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
