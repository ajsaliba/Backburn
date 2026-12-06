"""RAM of N play workers (lei.py's _play_init + one env each), sampled while they hold their env."""
import importlib.util, json, sys, time, subprocess
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
ROOT = Path.cwd(); sys.path.insert(0, str(ROOT))
spec = importlib.util.spec_from_file_location("lei", ROOT / "experiments/20261206-1310_lei/lei.py")
lei = importlib.util.module_from_spec(spec); sys.modules["lei"] = lei; spec.loader.exec_module(lei)

def hold(stage):
    lei._env_for(stage); time.sleep(25); return 1

if __name__ == "__main__":
    import yaml
    n = int(sys.argv[1])
    t = yaml.safe_load((lei.RUN / "config.yaml").read_text(encoding="utf-8"))["training"]
    ov = {s["name"]: s["env_overrides"] for s in t["curriculum"] if s["name"] in ("calm", "windy")}
    scale = json.loads((lei.RUN / "reward_scale.json").read_text())["reward_scale"]
    before = lei.ram_gb(); low = before
    with ProcessPoolExecutor(n, initializer=lei._play_init, initargs=(str(lei.R1_MODEL), scale, ov, t["env"]["map_source"])) as pool:
        futs = [pool.submit(hold, "windy") for _ in range(n)]
        t0 = time.time()
        while not all(f.done() for f in futs):
            low = min(low, lei.ram_gb()); time.sleep(0.5)
        ws = subprocess.run(["powershell", "-c", "(Get-Process python | Measure-Object WorkingSet64 -Sum).Sum/1GB"], capture_output=True, text=True).stdout.strip()
    print(json.dumps({"workers": n, "ram_before_gb": round(before, 2), "ram_low_gb": round(low, 2), "after_s": round(time.time()-t0)}))
