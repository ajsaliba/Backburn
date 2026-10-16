# Unreal Engine setup guide — from a clean Windows PC to the simulator running

> Written 2026-10-16 · Unreal Engine **5.8** · contract **v1** · physics **sim-v1** · Windows 11
> Short reference: [`unreal/README.md`](../unreal/README.md) · How it works inside: [`how-unreal-works.md`](how-unreal-works.md)

This guide takes you from a Windows PC with nothing installed to the wildfire simulator running in an
Unreal window. It covers what to install outside the repo and how the repo's source code fits together.
Follow the parts in order. Each step says how to check that it worked before you go on.

> **Status:** the Unreal-side C++ (actor, TCP bridge, game mode, camera, HUD) has **never been compiled**.
> The laptop where it was written had no Unreal or Visual Studio. The simulation core under `Private/Core` *is* compiled and
> tested against Python. The first person to follow this guide is also doing the first real build, so Part 6
> says what to do when the compiler finds something.

---

## Contents

1. [What you will end up with](#1-what-you-will-end-up-with)
2. [Machine requirements](#2-machine-requirements)
3. [External installations (one time)](#3-external-installations-one-time)
4. [Get the source code and the Python side](#4-get-the-source-code-and-the-python-side)
5. [How the source code is organised (what Unreal reads, in what order)](#5-how-the-source-code-is-organised)
6. [First build](#6-first-build)
7. [Launch it — four ways](#7-launch-it--four-ways)
8. [Check that it works (first-run checklist)](#8-check-that-it-works-first-run-checklist)
9. [Troubleshooting](#9-troubleshooting)
10. [After you change something](#10-after-you-change-something)
11. [Appendix — command and path reference](#11-appendix--command-and-path-reference)

---

## 1. What you will end up with

There are two ways to run the same simulator. You can set up both.

| | **Path A: full Unreal** | **Path B: core only, no Unreal** |
|---|---|---|
| What runs | Unreal game or editor with a 3D view: terrain, fire, units, HUD | `wf_core_server.exe`, a console program running the same C++ physics |
| Needs | Unreal Engine 5.8 + Visual Studio (C++) — about 70–100 GB | CMake + any C++17 compiler — under 2 GB |
| Use it for | watching baselines or a trained agent, demos, the presentation | parity tests, fast headless runs, checking the setup before the big download |
| Sections | 3.1–3.5, then 4–8 | 3.1, 3.2, 3.6, then 4 and 4.4 |

**Recommendation:** do Path B first (about 15 minutes). It proves the repo, Python and the C++ core work, so
if Path A fails later you know the problem is on the Unreal side.

---

## 2. Machine requirements

| Item | Minimum for this project | Notes |
|---|---|---|
| OS | Windows 10 22H2 or Windows 11, 64-bit | The helper scripts are written for Win64. |
| Free disk | **~100 GB** on an SSD | UE 5.8 ≈ 40–60 GB, Visual Studio + SDK ≈ 15–25 GB, shader/derived-data cache + build output ≈ 5–15 GB. |
| RAM | 16 GB | Fine for this project: the scene is small (one 128×128 terrain mesh and six units). |
| GPU | DirectX 12, Shader Model 6 | The team laptops' RTX 4050 is more than enough. Update the NVIDIA driver first. |
| Network | A stable connection for ~60 GB of downloads | The Epic Launcher can pause and resume. |
| Accounts | Epic Games account (free) · GitHub access to `ajsaliba/Wildfire-Multi-Agent` | |

---

## 3. External installations (one time)

### 3.1 Git

1. Install **Git for Windows** from <https://git-scm.com/download/win> (default options are fine).
2. Optional: the **GitHub CLI** from <https://cli.github.com>, then `gh auth login`.
3. **Check:** in a new terminal, `git --version` prints a version.

### 3.2 Python 3.11 and `uv`

The repo runs all Python through `uv` (`pyproject.toml` asks for Python `>=3.11,<3.13`).

1. Install `uv`: in PowerShell run
   `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`
   (or `winget install --id=astral-sh.uv -e`).
2. Close and reopen the terminal so `uv` is on `PATH`.
3. `uv` downloads a matching Python itself on the first `uv sync`. You do not need to install Python separately.
4. **Check:** `uv --version`.

### 3.3 Visual Studio (the C++ compiler Unreal uses)

Unreal compiles our C++ with Microsoft's compiler (MSVC). The Epic Launcher does **not** install it.

1. Download **Visual Studio 2022 Community** (version **17.14 or newer**) or **Visual Studio 2026 Community**
   from <https://visualstudio.microsoft.com/>. Community is free for students.
2. In the Visual Studio Installer, tick the workload **"Game development with C++"**.
3. In the right-hand panel (or the *Individual components* tab), make sure these are ticked:
   - **MSVC v143 – VS 2022 C++ x64/x86 build tools** (version 14.38 or newer; "Latest" is fine)
   - **Windows 11 SDK 10.0.22621.0** or newer
   - **.NET** components the workload pre-selects (UnrealBuildTool is a .NET program; leave them on)
   - **C++ CMake tools for Windows**: optional, but it also gives you CMake for Path B
   - **Unreal Engine installer** / **Unreal Engine Test Adapter**: optional, not needed
4. Install (~15–25 GB) and **restart Windows** when it asks.
5. **Check:** the Start menu has *Developer PowerShell for VS 2022* (or 2026). In it, `cl` prints
   `Microsoft (R) C/C++ Optimizing Compiler Version 19.4x…`.

> Instead of the full IDE you can install **Build Tools for Visual Studio** with the same components. That is
> enough to compile. You lose the debugger and the option to open `WildfireSim.sln`, so the full IDE is recommended.
>
> Exact minimum versions are in the **UE 5.8 release notes** ("Platform SDK Upgrades" → Windows). If the notes
> ask for newer versions than the ones above, follow the notes.

### 3.4 Epic Games Launcher and Unreal Engine 5.8

1. Download the **Epic Games Launcher** from <https://www.unrealengine.com/download>, install it and sign in
   (create a free Epic account if needed).
2. In the launcher: **Unreal Engine** (left) → **Library** (top) → the **+** next to *ENGINE VERSIONS*.
3. Choose **5.8.x** in the version drop-down → **Install**.
4. Install location: keep the default **`C:\Program Files\Epic Games\UE_5.8`** if you can, because the scripts
   look there automatically. If you pick another drive (for example `D:\Epic\UE_5.8`), remember the path for §6.1.
5. Before confirming, open **Options** to save space:
   - **Starter Content, Templates and Feature Packs**: not needed (we use engine content only). Untick to save space.
   - **Engine Source**: not needed.
   - **Editor symbols for debugging**: not needed, and very large (tens of GB). Untick.
   - **Target platforms**: we only need **Windows**. Untick Android, iOS, Linux and the rest.
6. Wait for the download and the "Verifying" step to finish (this can take an hour or more).
7. **Check:** the Library tile shows **5.8.x** with a **Launch** button, and the folder
   `…\UE_5.8\Engine\Build\BatchFiles\Build.bat` exists.

### 3.5 Windows settings that avoid common failures

- **Long paths:** run once in an **administrator** PowerShell:
  `New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force`
  then `git config --global core.longpaths true`. Unreal's build folders get deep, and the repo already lives
  under `Desktop\Wildfire-Multi-Agent\unreal\WildfireSim\Plugins\…`.
- **Antivirus:** if builds are slow, exclude the repo folder and the UE install folder from real-time
  scanning in Windows Security. This is optional.
- **Firewall:** the first time Bridge mode starts, Windows may ask whether `UnrealEditor.exe` may use the
  network. The bridge listens on `127.0.0.1` (this PC only), so **Private networks** is enough.

### 3.6 For Path B only: CMake and a C++ compiler

Use **one** of these:

- **Visual Studio** from §3.3 with *C++ CMake tools for Windows* ticked. Run the Path B commands from the
  **Developer PowerShell for VS**, so that `cl` and `cmake` are on `PATH`.
- **MSYS2 + MinGW g++** (lighter, and the setup used on the authoring laptop): install MSYS2 from
  <https://www.msys2.org> to `C:\msys64`, then in the *MSYS2 MINGW64* shell run
  `pacman -S mingw-w64-x86_64-gcc mingw-w64-x86_64-cmake mingw-w64-x86_64-ninja`.
  `scripts/build_ue_core.py` finds `C:/msys64/mingw64/bin/g++.exe` by itself.
- If `cmake` is not on `PATH`, the script also tries `C:/Program Files/CMake/bin/cmake.exe`
  (installer from <https://cmake.org/download/>).

**Check:** `cmake --version` prints 3.20 or newer.

### 3.7 Optional: Node.js (web viewer)

Only needed if you also want to open recorded episodes in the browser viewer (`web/`). Install Node LTS from
<https://nodejs.org>, then run `npm --prefix web install` once.

---

## 4. Get the source code and the Python side

### 4.1 Clone

```bash
cd %USERPROFILE%\Desktop          # (fish / Git Bash: cd ~/Desktop)
git clone https://github.com/ajsaliba/Wildfire-Multi-Agent.git
cd Wildfire-Multi-Agent
git checkout main
git pull
```

Keep the clone path short and without unusual characters. `C:\Users\<you>\Desktop\Wildfire-Multi-Agent` is fine.

### 4.2 Install the Python packages

```bash
uv sync
```

The Unreal bridge needs only the core packages (`numpy`, `scipy`, `gymnasium`, `pyyaml`, `matplotlib`).
`--extra rl` (PyTorch) is only for training, and `--extra gis` is only for building new tiles. You do not need either here.

**Check:** `uv run python -c "from src.ue_bridge import UnrealWildfireEnv; print('ok')"` prints `ok`.

### 4.3 Check the data that the simulator reads

Both are committed, so after the clone they should already be there:

| Path | What | If missing |
|---|---|---|
| `data/maps/<tile>/` (chouf_01, akkar_01, bentael_01, …) | Built terrain tiles (DEM, fuel, value…) that Python samples scenarios from | Pull again. These are small and committed. |
| `unreal/WildfireSim/Content/Scenarios/*.json` (3 files, ~1.1 MB each) | Ready-made episodes for Unreal's Demo mode | `uv run python scripts/export_ue_scenarios.py` |

`export_ue_scenarios.py` only exports the **training** split. Never point it at the frozen test set
(CLAUDE.md rule 2).

### 4.4 Path B: build and test the C++ core without Unreal

```bash
uv run python scripts/build_ue_core.py --test     # CMake configure + build + 56 C++ self-checks
uv run pytest tests/test_ue_core.py -q            # 13 parity tests: C++ vs Python, cell by cell
uv run python scripts/watch_in_unreal.py --transport headless --episodes 1
```

- The first command creates `unreal/core_build/build/wf_core_server.exe` and `wf_core_tests.exe` (git-ignored).
- The last command plays one full episode on the C++ core and prints burned ha, value lost and return.

If all three work, the repo, Python, configs and simulation core are fine. Anything that breaks in Path A
is then on the Unreal side.

---

## 5. How the source code is organised

You do not need to edit anything to run the project, but it helps to know which file Unreal reads at
each moment, so error messages make sense.

### 5.1 The folder

```text
unreal/
├── README.md                          short run reference
├── core_build/                        Path B: CMake build of the core, no Unreal
│   ├── CMakeLists.txt                 Unreal-like flags: no exceptions, no RTTI, warnings = errors
│   ├── server/main.cpp                wf_core_server: bridge over stdin/stdout, or --play <scenario>
│   └── tests/core_tests.cpp           C++ self-tests (Rothermel vs Anderson 1982, …)
└── WildfireSim/                       Path A: the Unreal project
    ├── WildfireSim.uproject           ① entry point
    ├── Config/
    │   ├── DefaultEngine.ini          ④ start map + game mode
    │   └── DefaultGame.ini            packaging rules (stage Scenarios/, cook engine shapes)
    ├── Content/Scenarios/*.json       ⑥ demo episodes (exported by Python)
    ├── Source/
    │   ├── WildfireSim.Target.cs      ② build target: the game
    │   ├── WildfireSimEditor.Target.cs ② build target: the editor (what run_unreal.py builds)
    │   └── WildfireSim/               ③ game module
    │       ├── WildfireSim.Build.cs   depends on Core, Engine, InputCore, WildfireCore
    │       ├── WildfireSim.cpp        module registration
    │       ├── WildfireGameMode.*     ⑤ builds the scene at Play
    │       ├── WildfireCameraPawn.*   orbit camera + keyboard/mouse controls
    │       └── WildfireHUD.*          time, wind, burned ha, unit labels
    └── Plugins/WildfireCore/          ③ the simulator plugin
        ├── WildfireCore.uplugin
        └── Source/WildfireCore/
            ├── WildfireCore.Build.cs  adds Private/Core to includes, turns unity build off, Sockets + Networking
            ├── Public/WildfireSimActor.h       the actor: terrain mesh, fire colours, units, Demo/Bridge
            ├── Public/WildfireCoreModule.h
            └── Private/
                ├── WildfireSimActor.cpp       ⑥ loads scenarios / starts the bridge, draws every frame
                ├── WildfireBridgeServer.*     ⑦ TCP server on 127.0.0.1:<port> for Python
                ├── WildfireCoreModule.cpp
                └── Core/                      pure C++17 physics (no Unreal types), shared with core_build/
                    WfContract.h WfConfig.* WfFirePhysics.* WfFireGrid.* WfRouting.* WfUnits.* WfEnv.* WfProtocol.* WfJson.* WfMath.h
```

There are **no `.uasset` or `.umap` files** in the repo. The scene is built from C++ at Play, using only engine
content (`/Engine/BasicShapes`, `/Engine/EngineDebugMaterials/VertexColorMaterial`). That keeps every change
reviewable in a PR.

### 5.2 What happens from double-click to fire on screen

1. **① `WildfireSim.uproject`**: Unreal reads `EngineAssociation: "5.8"` to pick the engine, the module
   `WildfireSim`, and the two plugins it must enable: `ProceduralMeshComponent` (ships with the engine) and
   `WildfireCore` (ours, in `Plugins/`).
2. **② `*.Target.cs`**: UnrealBuildTool (UBT) uses these to decide what to compile. `WildfireSimEditor`
   (Editor target) is the one we build. It is also used by `-game` runs from the editor executable.
   `WildfireSim` (Game target) is used only when packaging.
3. **③ `*.Build.cs`**: per module, which engine modules it links and which folders it includes.
   Notable: `WildfireCore.Build.cs` adds `Private/Core` to the include path and sets `bUseUnity = false`,
   because the core files use anonymous namespaces that would clash if merged into one unity file.
4. **④ `Config/DefaultEngine.ini`**: start map = the engine's empty `/Engine/Maps/Entry`, and
   `GlobalDefaultGameMode = /Script/WildfireSim.WildfireGameMode`.
5. **⑤ `AWildfireGameMode::StartPlay`**: sets the camera pawn and the HUD, spawns a sun, sky atmosphere and
   sky light. It uses an `AWildfireSimActor` already placed in the level if there is one, otherwise it spawns one
   and applies the command-line switches `-WildfireBridge`, `-WildfirePort=`, `-WildfireSpeed=`.
   (So the switches only affect a *spawned* actor. A placed actor uses its Details-panel values.)
6. **⑥ `AWildfireSimActor::BeginPlay`**: loads the materials and shapes, then either
   - **Demo mode**: lists `Content/<ScenarioFolder>/*.json` (default `Scenarios`) and plays them one after
     another with the C++ port of baseline 3 (nearest flames), or
   - **Bridge mode**: starts ⑦.
7. **⑦ `WildfireBridgeServer`**: opens a non-blocking TCP listener on `127.0.0.1:<BridgePort>` for **one**
   Python client. Python (`src/ue_bridge/transport.py` `TcpTransport`) sends `hello`, `reset` (with the full
   episode setup from `src/ue_bridge/setup.py`) and `step` requests. Unreal answers immediately and animates
   the simulated minutes behind the answers.

### 5.3 The Python side of the bridge

| File | Role |
|---|---|
| `src/ue_bridge/remote_env.py` | `UnrealWildfireEnv`: a Gymnasium env with the same spaces, masks and info as `WildfireEnv` |
| `src/ue_bridge/setup.py` | `export_setup(env)`: packs a Python-sampled episode (map window, scenario, bases, ROS noise, configs) as JSON |
| `src/ue_bridge/transport.py` | `HeadlessTransport` (starts `wf_core_server.exe`) and `TcpTransport` (connects to Unreal) |
| `scripts/run_unreal.py` | Finds UE 5.8, builds, launches editor / game / package |
| `scripts/watch_in_unreal.py` | Plays baseline episodes through the bridge (TCP or headless) |
| `scripts/export_ue_scenarios.py` | Writes `Content/Scenarios/*.json` for Demo mode |
| `scripts/build_ue_core.py` | Path B build |

Scenario sampling, tiles, map variation and the frozen test/val sets stay in Python. Unreal never decides
which episode to run. It only runs the one it is sent.

---

## 6. First build

### 6.1 Tell the scripts where Unreal is

```bash
uv run python scripts/run_unreal.py where
```

Expected output:

```text
engine : C:\Program Files\Epic Games\UE_5.8
editor : C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe
project: C:\Users\<you>\Desktop\Wildfire-Multi-Agent\unreal\WildfireSim\WildfireSim.uproject
```

The script looks in this order: `--engine <path>` → environment variable `UE_ROOT` → the Epic Launcher's
install list (`C:\ProgramData\Epic\UnrealEngineLauncher\LauncherInstalled.dat`) → `C:\Program Files\Epic Games\UE_5.8`.
If you installed elsewhere and it is not found, either pass `--engine "D:\Epic\UE_5.8"` every time or set it once:

```powershell
setx UE_ROOT "D:\Epic\UE_5.8"      # then open a new terminal
```

### 6.2 Compile

```bash
uv run python scripts/run_unreal.py build
```

This runs:

```text
<UE>\Engine\Build\BatchFiles\Build.bat WildfireSimEditor Win64 Development -Project=<…>\WildfireSim.uproject -WaitMutex -NoHotReload
```

- The first build compiles our two modules (~30 C++ files) plus engine glue. Expect **2–10 minutes**. Later builds take seconds.
- Success ends with `Result: Succeeded` and creates `unreal/WildfireSim/Binaries/Win64/UnrealEditor-WildfireSim.dll`
  and `…/Plugins/WildfireCore/Binaries/Win64/UnrealEditor-WildfireCore.dll` (all git-ignored).
- If no Demo scenarios exist yet, the script exports them first.

**Two ways to do the same build by hand** (use one if the script fails and you want Visual Studio's error list):

- **Double-click** `unreal/WildfireSim/WildfireSim.uproject` → *"The following modules are missing or built
  with a different engine version… Would you like to rebuild them now?"* → **Yes**. If it then says "could not
  be compiled", go back to the script or VS to see the errors.
- **Visual Studio:** right-click `WildfireSim.uproject` → *Show more options* → **Generate Visual Studio project
  files**. Open the new `WildfireSim.sln`, choose configuration **Development Editor** and platform **Win64**,
  then *Build → Build Solution*. Errors appear in the *Error List* with file and line.

### 6.3 If the first build fails (expected possibility: this code was never compiled)

1. Read the **first** error, not the last. Later errors are often consequences of it.
2. Fix only the Unreal-side files:
   `Plugins/WildfireCore/Source/WildfireCore/Private/WildfireSimActor.cpp`, `Private/WildfireBridgeServer.*`,
   `Public/WildfireSimActor.h`, `Source/WildfireSim/*`.
   **Never "fix" anything in `Private/Core/`.** That code already compiles under Unreal-like flags and is proven
   identical to Python. If an error points into `Private/Core`, it is usually a missing include, a macro clash
   (for example a Windows header defining `min`/`max`) or a warning that UE treats as an error. Note it and ask the team.
3. Typical UE API drift and fixes:
   - *"cannot open include file"* → the header moved. Search the engine's `Engine/Source` for the class name.
   - *"is deprecated"* treated as an error → use the replacement the message names.
   - *"unresolved external symbol"* → a module is missing from the `*.Build.cs` dependency list.
4. Rebuild with `run_unreal.py build` until it shows `Succeeded`.
5. Write what you changed and why in `docs/log/STATUS.md` (the "first build in Unreal" item) and, if it is a
   behaviour or API decision, a `proposed` row in `PROJECT.md` §16 (CLAUDE.md rule 7).

---

## 7. Launch it — four ways

### 7.1 Demo mode (nothing else needed)

```bash
uv run python scripts/run_unreal.py game --windowed --speed 10
```

This builds (skip with `--no-build`), then starts
`UnrealEditor.exe WildfireSim.uproject -game -log -windowed -ResX=1600 -ResY=900 -WildfireSpeed=10`.

- **The first launch is slow**: Unreal compiles shaders for this machine (a progress counter appears; it can take
  several minutes). Later launches start in seconds.
- A console window with the log opens next to the game window. Keep it open: problems appear there.
- You should see coloured terrain, a growing orange fire, red cones (helicopters) and yellow cubes (engine
  crews) moving to it, and the HUD at the top-left. Each scenario runs until the fire is out or 6 h have passed,
  shows the result for 6 s, then the next starts.

**Controls:** W/A/S/D pan · Q/E turn · R/F tilt · mouse wheel or Z/X zoom · right-drag orbit · T top view (north
up) · Space pause · +/- speed ×2 / ÷2 · N next scenario · B restart · P switch demo policy (nearest flames ↔ do nothing).

### 7.2 Bridge mode (Python drives: baselines, evaluation, a trained agent)

Two terminals:

```bash
# terminal 1: Unreal waits for Python (HUD: "127.0.0.1:7777 - waiting for Python")
uv run python scripts/run_unreal.py game --bridge --windowed --port 7777

# terminal 2: once the window is up
uv run python scripts/watch_in_unreal.py --policy nearest --episodes 3
#   --policy do_nothing|random|nearest   --seed N   --delay 0.2 (slow Python down)   --record out/ue (save for web viewer)
```

From your own code (for example a trained MaskablePPO policy):

```python
from src.ue_bridge import UnrealWildfireEnv

env = UnrealWildfireEnv(transport="tcp", port=7777)   # same API as WildfireEnv
obs, info = env.reset(seed=0)
action, _ = model.predict(obs, action_masks=env.action_masks())
obs, reward, terminated, truncated, info = env.step(action)
```

Only one Python client can connect at a time, and only from this PC.

### 7.3 From the Unreal Editor

```bash
uv run python scripts/run_unreal.py editor
```

When the editor has opened (the viewport is empty: the scene is built at Play), press **Play** (Alt+P). This runs
Demo mode. For Bridge mode in the editor:

1. *Window → Place Actors* (or the **+** button) → search **WildfireSim** → drag **Wildfire Sim Actor** into the viewport.
2. In its **Details** panel, category *Wildfire*: set **Mode = Bridge** and check **Bridge Port** (7777).
3. Press **Play**, then run `watch_in_unreal.py` as in 7.2.

The other options on that actor: `MinutesPerSecond` (view speed), `DemoPolicy`, `ScenarioFolder`,
`MaxBridgeRequestsPerFrame`, and view-only `VerticalExaggeration` (default 1.5) and `UnitSizeM` (default 40 m).

> Command-line switches are ignored when an actor is placed in the level. The placed actor's Details values are used instead.

### 7.4 Standalone package (a `.exe` that runs without the editor)

```bash
uv run python scripts/run_unreal.py package
```

This runs `RunUAT.bat BuildCookRun -platform=Win64 -clientconfig=Development -build -cook -stage -pak -archive`
into `unreal/Packaged/` (git-ignored). The first package takes 10–30 minutes. Then:

```bash
unreal\Packaged\Windows\WildfireSim.exe -windowed -ResX=1600 -ResY=900                # Demo
unreal\Packaged\Windows\WildfireSim.exe -WildfireBridge -WildfirePort=7777            # Bridge
```

`Config/DefaultGame.ini` already makes sure the `Scenarios/` JSON files and the engine shapes and materials are
included. Copy the whole `Windows/` folder to show it on a PC without Unreal installed (that PC may need the
DirectX/VC++ redistributables, which the package's `Engine/Extras/Redist` folder provides).

### Command-line switches (game, editor `-game`, packaged exe)

| Switch | Meaning | Default |
|---|---|---|
| `-WildfireBridge` | Bridge mode instead of Demo | off |
| `-WildfirePort=7777` | bridge port on 127.0.0.1 | 7777 |
| `-WildfireSpeed=10` | simulated minutes shown per real second (+/- change it live) | 10 |
| `-windowed -ResX= -ResY=` | standard Unreal window switches | full screen |
| `-log` | open the log console | — |

---

## 8. Check that it works (first-run checklist)

Tick these on the first machine that builds the project, then record the result in `docs/log/STATUS.md`:

- [ ] `run_unreal.py build` ends with **Succeeded**. Note any files you had to fix (§6.3).
- [ ] **Demo:** terrain is **coloured** (not grey), the fire grows **downwind** (compare with the HUD wind arrow,
      which points where the wind blows *to*), units move to the fire, and labels follow the units.
- [ ] **Bridge:** `watch_in_unreal.py` connects (`connected to …`), resets and steps, and the view follows.
- [ ] **Bridge = headless:** with spotting, aiming error and forecast noise off, the same `--seed` gives the
      same results through `--transport tcp` and `--transport headless`. With them on, results differ the way two
      seeds differ, which is expected (`how-unreal-works.md` §6).
- [ ] `run_unreal.py package` produces a `WildfireSim.exe` that runs Demo mode.
- [ ] Optional: note FPS and decisions/s with date and machine (CLAUDE.md: report every benchmark with date and machine).

---

## 9. Troubleshooting

| Symptom | Cause → fix |
|---|---|
| `run_unreal.py`: **"Unreal Engine 5.8 not found"** | Not installed, or installed in another folder → `--engine "<path>"` or `setx UE_ROOT "<path>"` (§6.1). The path must be the folder that *contains* `Engine\`. |
| Build: **"Visual Studio … not found"**, "no valid toolchain", "Windows SDK not found" | Workload or components missing → re-run the VS Installer and add the items in §3.3, then restart. |
| Build: **"Unable to build while Live Coding is active"** | The editor is open → close it (or press Ctrl+Alt+F11 in the editor to Live-Code) and run `build` again. |
| Build: `.NET` / `dotnet` errors from UnrealBuildTool | Install the .NET components the "Game development with C++" workload pre-selects. |
| Double-clicking `.uproject` → **"WildfireSim could not be compiled"** | The real errors are hidden. Run `uv run python scripts/run_unreal.py build` to see them (§6.3). |
| **"The following modules are missing or built with a different engine version"** | Normal on the first open → **Yes**. If you switched engine version, delete `Binaries/` and `Intermediate/` (both git-ignored) and rebuild. |
| Very slow first launch, "Compiling shaders (N)" | Normal, once per machine. Later launches are fast. |
| **Grey terrain** | Log shows *"VertexColorMaterial not found"* → create a material whose Base Color = **Vertex Color** and assign it in `AWildfireSimActor::BeginPlay` (`WildfireSimActor.cpp`, the `TerrainMaterial` lines). |
| HUD **"No episode yet"** in Demo | `Content/Scenarios/` is empty → `uv run python scripts/export_ue_scenarios.py`. |
| Python **`ConnectionRefusedError`** | Unreal is not in Bridge mode, is on another port, or has not finished loading. HUD line 2 must say `127.0.0.1:<port> - waiting for Python`. |
| Log: bridge **"port in use"** | Another Unreal instance or program uses 7777 → `--port 7788` on **both** `run_unreal.py` and `watch_in_unreal.py`. |
| Python times out on a step | Unreal paused in the debugger, or the window is minimised and throttled → keep it visible. The client timeout is 60 s. |
| View lags behind Python | Expected while Python runs faster than the view. It skips ahead and keeps the latest 3 h. Raise `--speed` or use `--delay 0.2`. |
| `build_ue_core.py`: **"no C++ compiler found"** | Install MSYS2 g++ (§3.6) or run from the *Developer PowerShell for VS*. |
| `build_ue_core.py` fails after switching compiler | Delete `unreal/core_build/build/` (CMake caches the first compiler) and run again. |
| Path errors, "path too long" | Enable long paths (§3.5) or clone closer to the drive root. |
| `uv` not found | Open a new terminal after installing uv (§3.2). |

Logs to look at: the console opened by `-log`, the editor's *Window → Output Log*, and
`unreal/WildfireSim/Saved/Logs/WildfireSim.log`. Our messages use the category **`LogWildfire`**, so filter on it.

---

## 10. After you change something

| You changed… | Do this |
|---|---|
| A number in `configs/*.yaml` | Nothing in C++ (configs reach the simulator as JSON). Re-export demo scenarios: `uv run python scripts/export_ue_scenarios.py`. |
| Physics in `src/fire`, `src/units`, `src/env` | Make the **same** change in `Private/Core/`, then `scripts/build_ue_core.py --test` and `pytest tests/test_ue_core.py`. A parity failure means the two simulators disagree: fix it before merging. |
| Unreal-side C++ (`Public/`, `Private/Wildfire*.cpp`, `Source/WildfireSim/`) | Close the editor, `run_unreal.py build`, then relaunch. (Or Live Coding Ctrl+Alt+F11 inside the editor for `.cpp`-only changes. Header changes need a full rebuild.) |
| A `*.Build.cs`, `*.Target.cs`, `.uproject` or `.uplugin` | Close the editor, delete `Binaries/` + `Intermediate/` if the build complains, rebuild. Regenerate VS project files if you use the `.sln`. |
| The contract (`src/contract.py`) | Only through `/contract-change`. Also update `Private/Core/WfContract.h`, otherwise `test_cpp_contract_mirror_matches_python` fails. |
| You pulled new commits | `uv sync`, `scripts/build_ue_core.py --test`, `run_unreal.py build`. |

---

## 11. Appendix — command and path reference

```bash
# Setup (once)
git clone https://github.com/ajsaliba/Wildfire-Multi-Agent.git && cd Wildfire-Multi-Agent
uv sync

# Path B: no Unreal
uv run python scripts/build_ue_core.py --test
uv run pytest tests/test_ue_core.py -q
uv run python scripts/watch_in_unreal.py --transport headless
unreal/core_build/build/wf_core_server --play unreal/WildfireSim/Content/Scenarios/<file>.json nearest

# Path A: Unreal
uv run python scripts/run_unreal.py where
uv run python scripts/run_unreal.py build
uv run python scripts/run_unreal.py game --windowed                 # Demo
uv run python scripts/run_unreal.py game --bridge --windowed        # Bridge, then:
uv run python scripts/watch_in_unreal.py --policy nearest --episodes 3
uv run python scripts/run_unreal.py editor                          # editor, press Play
uv run python scripts/run_unreal.py package                         # → unreal/Packaged/Windows/WildfireSim.exe

# Demo scenarios (training split only)
uv run python scripts/export_ue_scenarios.py --seeds 0 1 2
```

| Path | What | In git? |
|---|---|---|
| `C:\Program Files\Epic Games\UE_5.8` | Unreal Engine install (default) | — |
| `unreal/WildfireSim/WildfireSim.uproject` | open / build this | yes |
| `unreal/WildfireSim/Binaries`, `Intermediate`, `Saved`, `DerivedDataCache`, `*.sln`, `.vs` | build output, logs, caches | no (git-ignored) |
| `unreal/WildfireSim/Plugins/WildfireCore/Binaries`, `Intermediate` | plugin build output | no |
| `unreal/core_build/build/` | Path B output (`wf_core_server.exe`, `wf_core_tests.exe`) | no |
| `unreal/Packaged/` | packaged game | no |
| `unreal/WildfireSim/Content/Scenarios/*.json` | demo episodes | yes |
| `unreal/WildfireSim/Saved/Logs/WildfireSim.log` | runtime log | no |
