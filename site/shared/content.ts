/**
 * Everything the project site says, in one typed object.
 *
 * Why one file: the Express server serves it at GET /api/content and the React page renders it, so the text lives in
 * exactly one place. Every number here is copied from PROJECT.md / README.md; when those change, change this file in
 * the same PR (site skill, `/site-dev`). Nothing here is computed: it describes the project. The one interactive part is
 * the 3D viewer published next to the page at /simulator/ (`simulator.live`, D97), which replays recorded episodes.
 */

export interface Stat {
  value: string;
  label: string;
}

export interface Step {
  title: string;
  body: string;
}

export interface Unit {
  name: string;
  count: string;
  modes: string[];
  body: string;
}

export interface Row {
  cells: string[];
}

export interface Track {
  name: string;
  version: string;
  path: string;
  body: string;
}

export interface Milestone {
  week: string;
  dates: string;
  goal: string;
  status: "done" | "current" | "next";
}

export interface Reference {
  label: string;
  href?: string;
}

export interface Person {
  name: string;
  /** Profile picture under client/public: 480 × 480 px square JPEG centred on the face (shown in a square frame). */
  photo: string;
}

export interface SiteContent {
  updated: string;
  project: {
    eyebrow: string;
    title: string;
    tagline: string;
    summary: string;
    repo: string;
    /** LOOKOUT, the training-fleet console, published with the site at /lookout/ as a demo (D253). */
    lookout: string;
    stats: Stat[];
  };
  /**
   * What search engines and link previews show (D260): the page's <title>, meta description, canonical address and
   * social card. Written into build/client/index.html by scripts/prerender.mjs, with robots.txt and sitemap.xml.
   */
  seo: {
    /** The public address of the site, no trailing slash; canonical links and the sitemap are built from it. */
    url: string;
    /** The <title>: the project name, then the words people search for. Keep it under ~60 characters. */
    title: string;
    /** The meta description: shown under the link in search results. Keep it under ~160 characters. */
    description: string;
    /** The picture shown when the link is shared (a path on the site, 1200 px wide or more). */
    image: string;
    imageAlt: string;
    /** Google Search Console ownership code (the `content` of its `google-site-verification` meta tag, D264). Public by
     * design: it only proves who owns the site. Keep it, or Search Console loses the site. */
    googleSiteVerification: string;
    /** Search terms, also used as the keywords of the structured data (JSON-LD). */
    keywords: string[];
  };
  credits: {
    title: string;
    body: string;
    people: Person[];
  };
  problem: {
    context: Step[];
    whyRl: string[];
    gap: string[];
  };
  pipeline: Step[];
  simulator: {
    facts: Stat[];
    physics: Step[];
    units: Unit[];
    /** The 3D viewer published with the site at /simulator/ (D97): recorded episodes, replayed in the browser. */
    live: {
      href: string;
      title: string;
      body: string;
      note: string;
      controls: string[];
      episodes: { label: string; href: string }[];
    };
  };
  learning: {
    observation: string[];
    action: string;
    reward: string;
    rewardNotes: string[];
    stages: Step[];
  };
  evaluation: {
    baselines: string[];
    metrics: string[];
    protocol: string[];
    resultsCaption: string;
    resultsHeader: string[];
    results: Row[];
    honesty: string;
  };
  tracks: Track[];
  stack: { area: string; items: string[] }[];
  roadmap: Milestone[];
  limitations: Step[];
  references: Reference[];
}

export const content: SiteContent = {
  updated: "2026-12-22",
  project: {
    eyebrow: "Open source · Reinforcement learning · Wildfire response",
    title: "Wildfire Containment with Reinforcement Learning",
    tagline: "An RL commander that dispatches helicopters, ground crews and drones against wildfires on real Lebanese terrain.",
    summary:
      "We simulate a wildfire on real terrain and train one learning commander that decides, every five simulated " +
      "minutes, where to send a small fleet with limited water, fuel and daylight. It is judged against standard " +
      "dispatch rules and an optimization baseline on maps, fires and winds it never trained on. Backburn is open " +
      "source under the GNU AGPL-3.0: the simulator, the training code, the viewer and this website are all on GitHub.",
    repo: "https://github.com/ajsaliba/Backburn",
    lookout: "/lookout/",
    stats: [
      { value: "4", label: "unit types under one commander" },
      { value: "30 m", label: "grid cells on real elevation and land cover" },
      { value: "60", label: "Lebanese terrain tiles in the training bank" },
      { value: "6 h", label: "per episode, one decision every 5 min" },
    ],
  },
  seo: {
    url: "https://backburn-site.ajsaliba.workers.dev",
    title: "Backburn · Wildfire containment with reinforcement learning",
    description:
      "An open-source reinforcement learning commander that sends helicopters, ground crews and drones " +
      "to contain simulated wildfires on real Lebanese terrain.",
    image: "/images/hero-map.jpg",
    imageAlt: "The Backburn simulator's 3D map of the Chouf terrain with a burned perimeter, engine crews and helicopters",
    googleSiteVerification: "2W13JVStpqnSL2rq3ho3mg5cbk2TxkUfJeRmXLZRnms",
    keywords: [
      "wildfire",
      "reinforcement learning",
      "wildfire simulator",
      "wildfire containment",
      "firefighting resource allocation",
      "Rothermel fire spread",
      "Lebanon",
      "PPO",
      "open source",
    ],
  },
  credits: {
    title: "Designed and built by",
    body:
      "The simulator, the learning setup, the baselines, the evaluation, the viewers and this site were designed " +
      "and built by Antonios Saliba and Charbel Chaaya.",
    people: [
      { name: "Antonios Saliba", photo: "/images/team/antonios-saliba.jpg" },
      { name: "Charbel Chaaya", photo: "/images/team/charbel-chaaya.jpg" },
    ],
  },
  problem: {
    context: [
      {
        title: "October 2019",
        body:
          "Fires ran across Chouf, Damour, Mechref, Aley and Metn. Roughly 1,300 to 1,500 ha of forest burned in " +
          "48 hours, foreign aircraft had to be called in, and aircraft could not fly at night.",
      },
      {
        title: "A small fleet",
        body:
          "Lebanon's Sikorsky firefighting helicopters have been grounded since about 2013. Army helicopters carry " +
          "buckets of about 700 to 800 L, against 4,000 L for a Sikorsky.",
      },
      {
        title: "Prediction exists, response does not",
        body:
          "Lebanese groups already forecast fire danger. Nothing supports the decision that follows: with this " +
          "fleet, right now, where should each unit go?",
      },
    ],
    whyRl: [
      "The fire changes after every decision, so the problem is sequential, not one-shot.",
      "Units depend on each other: drones find the fire, helicopters slow it, crews stop it.",
      "Wind, spotting and the forecast are uncertain.",
      "Refill trips and night grounding create trade-offs over time that fixed rules handle badly.",
    ],
    gap: [
      "Four unit types under one commander (published work covers helicopters or drones alone).",
      "Real refill trips, fuel limits and night grounding.",
      "A strong optimization baseline, not only simple rules.",
      "Testing on real terrain the agent never saw.",
    ],
  },
  pipeline: [
    {
      title: "Terrain",
      body: "Copernicus DEM elevation and ESA WorldCover land cover become 30 m tiles with fuel, value and water points.",
    },
    {
      title: "Fire",
      body: "An in-house Rothermel (1972) spread model with moisture, wind, slope, spotting and a crown-fire proxy.",
    },
    {
      title: "Units",
      body: "Helicopters, engines, hand crews and drones are scripts: given a sector and a mode, they fly, drive, drop, cut and refill.",
    },
    {
      title: "Commander",
      body: "The only learner. Every 5 minutes it reads a map of the fire and gives each unit a sector and a mode.",
    },
    {
      title: "Evaluation",
      body: "Frozen held-out tiles and seeds, six baselines, mean and 95 % confidence intervals over several seeds.",
    },
  ],
  simulator: {
    live: {
      href: "/simulator/",
      title: "Watch the simulator in your browser",
      body:
        "Open the 3D viewer and replay a recorded episode on real Lebanese terrain: the fire front, the smoke, the " +
        "helicopters dropping water and the engine crews on the roads, minute by minute. A raw truth view shows " +
        "every cell exactly as the simulator recorded it, and an automatic check compares the two.",
      note:
        "These are recorded episodes of the Python simulator with the dispatch baselines, replayed in your browser. " +
        "Nothing is computed on a server, and no learned policy is shown yet.",
      controls: [
        "Space plays and pauses; comma and period step one minute; the timeline jumps to any minute",
        "Drag to pan, right-drag to orbit, scroll to zoom",
        "Click a unit to follow it; [ and ] change the size of the side console",
        "H shows every control and shortcut",
      ],
      episodes: [
        { label: "Chouf · nearest flames", href: "/simulator/?run=chouf_01_r167c152k0_nearest_s13" },
        { label: "Chouf · do nothing", href: "/simulator/?run=chouf_01_r167c152k0_do_nothing_s13" },
        { label: "Akkar · nearest flames", href: "/simulator/?run=akkar_01_r65c67k0_nearest_s8" },
        { label: "Bentael · nearest flames", href: "/simulator/?run=bentael_01_r116c159k0_nearest_s7" },
      ],
    },
    facts: [
      { value: "30 m", label: "cell size" },
      { value: "192", label: "cells per side of the window around the fire" },
      { value: "8 × 8", label: "command sectors" },
      { value: "1 min", label: "physics step" },
      { value: "5 min", label: "decision step" },
      { value: "≤ 72", label: "decisions per episode" },
    ],
    physics: [
      {
        title: "Rothermel rate of spread",
        body:
          "Implemented in NumPy and checked against Anderson (1982): within 8 % of the published spread rates, " +
          "for example fuel model 10 at about 7.9 chains per hour.",
      },
      {
        title: "16 spread directions",
        body:
          "Fronts move by arrival time, so they travel at the Rothermel speed. Every compass direction spreads at " +
          "0.947 or more of its ideal ellipse rate.",
      },
      {
        title: "Moisture, wind and spotting",
        body:
          "Three dryness scenarios with a daily cycle, a wandering wind with occasional shifts, and embers that " +
          "jump 2 to 20 cells under strong wind.",
      },
      {
        title: "Crown-fire proxy",
        body:
          "Conifer cells in very dry fuel with 10 m wind of at least 7 m/s spread at 3.34 times the fuel model 10 " +
          "rate (Rothermel 1991) and throw twice as many embers.",
      },
    ],
    units: [
      {
        name: "Helicopter",
        count: "× 3",
        modes: ["DROP", "REFILL", "HOLD"],
        body:
          "Flies to its sector, drops 700 L ahead of the front, refills at a dip site, refuels at base, and is " +
          "grounded at night.",
      },
      {
        name: "Engine crew",
        count: "× 4",
        modes: ["LINE", "ATTACK", "REFILL", "RETREAT"],
        body:
          "The truck drives on roads only and its crew walks out to cut firebreaks. It sprays from a 3,000 L tank with " +
          "a 120 m hose, attacks directly only while flames are under 2.4 m, and leaves while the road out is open.",
      },
      {
        name: "Hand crew",
        count: "× 3",
        modes: ["LINE", "RETREAT", "HOLD"],
        body:
          "Rides to the fire on the road network, then walks in and cuts firebreaks with hand tools. It carries no " +
          "water and works directly only on flames under 1.2 m.",
      },
      {
        name: "Drone",
        count: "× 3",
        modes: ["SCAN", "HOLD", "RETURN"],
        body:
          "Scans a sector to reveal where the fire really is. For now the drones are idle scouts and the commander " +
          "sees the full map; following the fire front is planned for a later phase.",
      },
    ],
  },
  learning: {
    observation: [
      "A 14-channel map: burning, burned, wet, firebreak, non-fuel, spread potential, elevation, slope, value, " +
        "threat, the positions of the helicopters, crews and drones, and the area seen by drones.",
      "A status vector: time of day, wind and a noisy 1 h forecast, moisture, and for each unit its position, " +
        "status, water, fuel or battery, sector and mode.",
    ],
    action: "For each unit, one of 64 sectors plus one mode. Impossible orders, such as DROP at night, are masked.",
    reward: "r = −(value burned + C_crew · crews caught + c_fly · flight minutes − B_out · fire out + C_escape · escaped) / V_norm",
    rewardNotes: [
      "Value weights: village 100, cedar reserve 50, farm 20, forest 1, shrub 0.5, grass 0.3.",
      "A crew caught by fire costs 5,000, so people always come first.",
      "Only outcomes are rewarded, never activity: no points for drops made or lines cut.",
      "The 6 h limit truncates the episode, so the agent still feels the losses a running fire will cause.",
    ],
    stages: [
      {
        title: "Abstract sector MDP",
        body:
          "About 2,500 states with transitions estimated by simulation, solved exactly by value iteration and then " +
          "learned by tabular Q-learning, so we can compare the two.",
      },
      {
        title: "Full grid with PPO",
        body:
          "MaskablePPO with a CNN on the full map, with a warm start from the best baseline and a curriculum from " +
          "easy to hard fires.",
      },
    ],
  },
  evaluation: {
    baselines: [
      "Do nothing",
      "Random",
      "Nearest flames",
      "Head-fire first",
      "Protect assets first",
      "Rolling optimization (assignment re-solved every decision)",
    ],
    metrics: ["Value lost", "Hectares burned", "Escape rate", "Time to fire out", "Water used and flight minutes", "Crew safety"],
    protocol: [
      "Test and validation tiles are held out geographically (Damour–Mechref and Horsh Ehden for test, Bentael for validation).",
      "The test set is frozen in a committed file and tagged; nothing trains or tunes on it.",
      "Every run saves its config, seed and git commit.",
      "Results are reported as the mean with a 95 % bootstrap confidence interval.",
    ],
    resultsCaption: "Baselines 1–3 on the frozen validation set (simulator v1, 60 scenarios). Brackets: 95 % CI.",
    resultsHeader: ["Policy", "Value lost (pts)", "Burned (ha)", "Fires put out"],
    results: [
      { cells: ["Do nothing", "7,124 [3,884, 10,739]", "177 [122, 236]", "0 %"] },
      { cells: ["Random", "7,028 [3,844, 10,533]", "177 [122, 235]", "0 %"] },
      { cells: ["Nearest flames", "5,755 [2,819, 9,137]", "146 [92, 206]", "42 % [30, 55]"] },
    ],
    honesty:
      "PPO training has not started yet, so there is no RL result to show. When there is one, it will appear next " +
      "to these baselines, including if it does not beat them. These baselines come from simulator v1 and will be " +
      "run again when simulator v2 is frozen.",
  },
  tracks: [
    {
      name: "Project",
      version: "project-v3.0.1",
      path: "the whole repository",
      body: "Every version since the first plan on 2026-10-13 is in CHANGELOG.md. The major version follows the contract.",
    },
    {
      name: "Python simulator",
      version: "python-sim-v3.0.0",
      path: "src/ · configs/",
      body: "sim-v3, frozen 2026-11-24. The only simulator used for training, testing and evaluation. A Gymnasium environment.",
    },
    {
      name: "Web viewer",
      version: "web-viewer-v2.4.0",
      path: "web/",
      body: "A 2.5D React Three Fiber replay that draws exactly what the simulator recorded, with a live mode.",
    },
  ],
  stack: [
    { area: "Simulation", items: ["Python 3.11", "NumPy", "Gymnasium", "Copernicus DEM", "ESA WorldCover"] },
    { area: "Learning", items: ["PyTorch (CUDA)", "Stable-Baselines3", "sb3-contrib MaskablePPO", "TensorBoard"] },
    { area: "Visualization", items: ["React", "TypeScript", "Tailwind CSS", "React Three Fiber"] },
    { area: "This site", items: ["React", "TypeScript", "Tailwind CSS", "Node.js", "Express"] },
    { area: "Quality", items: ["pytest", "GitHub Actions", "Playwright", "ruff", "pip-audit"] },
  ],
  roadmap: [
    { week: "W0–W1", dates: "Oct 12 – 18", goal: "Contract frozen, map pipeline, first fire on real terrain, viewer", status: "done" },
    { week: "W2", dates: "Oct 19 – 25", goal: "Rothermel and moisture, unit scripts, env API, frozen test set", status: "done" },
    { week: "Simulator", dates: "to Nov 24", goal: "Simulator v3: real roads, four unit types, water control and crew safety, frozen on Nov 24", status: "done" },
    { week: "Baseline model", dates: "Nov 25 – Dec 5", goal: "First trained commander, evaluated against the dispatch rules and the optimization baseline", status: "done" },
    { week: "Enhanced model", dates: "Dec 5 – 6", goal: "Tweaks to the commander that target the bottleneck the baseline evaluation found, re-evaluated against the same baselines", status: "done" },
    { week: "Paper & slides", dates: "Dec 7", goal: "Finalize the paper and the presentation", status: "done" },
    { week: "Open source", dates: "Dec 8", goal: "Released on GitHub under the GNU AGPL-3.0, with a live demo on the web viewer", status: "done" },
  ],
  limitations: [
    {
      title: "Fuel data",
      body: "There is no Lebanese fuel map, so public land cover is mapped to standard US fuel models.",
    },
    {
      title: "Assumed numbers",
      body:
        "Bucket size, speeds, line rates and wet duration come from news, industry or US tables. Each one is " +
        "flagged and goes into the sensitivity analysis.",
    },
    {
      title: "Crown fire",
      body: "Rothermel is a surface-fire model. Crown fire is a simple proxy, not a full crown-fire initiation model.",
    },
    {
      title: "Very elongated fires",
      body: "Wind-driven fires with a length-to-breadth ratio above about 4 come out too narrow on the 16-direction grid.",
    },
    {
      title: "Simulation only",
      body: "This is a decision-support study, not an operational tool and not fire prediction.",
    },
  ],
  references: [
    { label: "Rothermel (1972), A Mathematical Model for Predicting Fire Spread in Wildland Fuels, USDA INT-115" },
    { label: "Anderson (1982), Aids to Determining Fuel Models for Estimating Fire Behavior, USDA INT-122" },
    { label: "Rothermel (1991), Predicting Behavior and Size of Crown Fires, USDA INT-438" },
    { label: "Mathur et al. (2026), RL for Helitack Suppression", href: "https://arxiv.org/abs/2601.14238" },
    { label: "Murray et al. (2025), Deep RL for Optimal Firebreak Placement", href: "https://arxiv.org/abs/2404.08523" },
    { label: "Donovan & Rideout (2003), Integer Programming for Wildfire Containment, Forest Science" },
    { label: "Stable-Baselines3", href: "https://stable-baselines3.readthedocs.io" },
  ],
};
