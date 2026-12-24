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

export interface Milestone {
  week: string;
  dates: string;
  goal: string;
  status: "done" | "current" | "next";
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
  roadmap: Milestone[];
  limitations: Step[];
}

export const content: SiteContent = {
  updated: "2026-12-24",
  project: {
    eyebrow: "Open source · Reinforcement learning · Wildfire response",
    title: "Backburn: wildfire containment with reinforcement learning",
    tagline: "An RL commander that dispatches helicopters, ground crews and drones against wildfires on real Lebanese terrain.",
    summary:
      "We simulate a wildfire on real terrain and train one learning commander that decides, every five simulated " +
      "minutes, where to send a small fleet with limited water, fuel and daylight. It is judged against standard " +
      "dispatch rules on maps, fires and winds it never trained on. Backburn is open source under the GNU AGPL-3.0: " +
      "the simulator, the training code, the viewer and this website are all on GitHub.",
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
      "Backburn is an open-source reinforcement learning commander that sends helicopters, crews and drones " +
      "to contain simulated wildfires on real Lebanese terrain.",
    image: "/images/hero-map.jpg",
    imageAlt: "The Backburn simulator's 3D map of the Chouf terrain with a burned perimeter, engine crews and helicopters",
    googleSiteVerification: "2W13JVStpqnSL2rq3ho3mg5cbk2TxkUfJeRmXLZRnms",
    keywords: [
      "Backburn",
      "wildfire",
      "reinforcement learning",
      "wildfire simulator",
      "wildfire simulation",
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
      "Six baselines, from doing nothing to an exactly solved decision model.",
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
      body: "60 frozen fires on held-out terrain, played by every policy, with baselines and 95 % confidence intervals.",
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
        "The four links replay the same fire under four commanders. On this fire the nearest-flames rule is the first to " +
        "put it out. These are recorded episodes of the Python simulator; nothing is computed on a server.",
      controls: [
        "Space plays and pauses; comma and period step one minute; the timeline jumps to any minute",
        "Drag to pan, right-drag to orbit, scroll to zoom",
        "Click a unit to follow it; [ and ] change the size of the side console",
        "H shows every control and shortcut",
      ],
      episodes: [
        { label: "Bentael · do nothing", href: "/simulator/?run=val_bentael_01_28_v2_do_nothing_demo1207" },
        { label: "Bentael · nearest flames", href: "/simulator/?run=val_bentael_01_28_v2_nearest_demo1207" },
        { label: "Bentael · original PPO", href: "/simulator/?run=val_bentael_01_28_v2_lab_ppo_demo1207" },
        { label: "Bentael · fine-tuned commander", href: "/simulator/?run=val_bentael_01_28_v2_U1b_demo1207" },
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
          "Scans a sector to reveal where the fire really is. In this version the commander " +
          "already sees the full map, so drones act as scouts only.",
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
    reward: "r = −(value lost + village exposure + burning time + flight time + crews caught + escape − fire-out bonus) / V_norm",
    rewardNotes: [
      "Value weights per cell: village 45, cedar reserve 15, farm 10, forest 8, shrub 2, grass 1.",
      "A crew caught by fire costs as much as a village cell, the highest land value on the map.",
      "Only outcomes count, never activity: no points for drops made or lines cut, and flight time has a small cost.",
      "The 6 h limit truncates the episode, so the agent still feels the losses a running fire will cause.",
    ],
    stages: [
      {
        title: "Abstract sector MDP",
        body:
          "405 states with transitions estimated by simulation, solved exactly by value iteration and then learned by " +
          "tabular Q-learning, so the two can be compared.",
      },
      {
        title: "Full grid with PPO",
        body:
          "MaskablePPO with a CNN on the full map: a warm start that imitates the nearest-flames rule, then 72 hours of " +
          "training from easy to hard fires. Later versions add an actor that scores sectors for each unit, trained by " +
          "imitation, and a 10-minute lookahead.",
      },
    ],
  },
  evaluation: {
    baselines: [
      "Do nothing",
      "Random orders",
      "Nearest flames: every unit goes to the closest burning sector",
      "Line ahead: cut line in front of the fire's head, hold its flanks",
      "Doctrine: nearest flames, plus a guard for threatened villages",
      "Abstract decision model, solved by value iteration and Q-learning",
    ],
    metrics: [
      "Value lost",
      "Hectares burned",
      "Escape rate",
      "Mean return per fire",
      "Time to fire out",
      "Water used and flight minutes",
      "Crew safety",
    ],
    protocol: [
      "The test tiles, Damour–Mechref and Horsh Ehden, are held out geographically: no training run opens them.",
      "The test set is frozen in a committed file and tagged. Models were chosen on a separate validation set.",
      "Every policy plays the same 60 fires, so differences are measured fire by fire.",
      "Every run saves its configuration, seed and git commit, and results carry 95 % confidence intervals.",
    ],
    resultsCaption:
      "Mean return per fire on the frozen test set: 60 fires, simulator v3. Higher (closer to zero) is better. Brackets: 95 % CI.",
    resultsHeader: ["Policy", "Mean return", "Difference vs nearest flames"],
    results: [
      { cells: ["Fine-tuned commander (learned)", "−3.44 [−5.03, −1.84]", "+0.15 [−0.12, +0.42]"] },
      { cells: ["Line ahead (rule)", "−3.57 [−5.27, −1.88]", "+0.01 [−0.19, +0.21]"] },
      { cells: ["Nearest flames (rule)", "−3.59 [−5.41, −1.76]", "Reference"] },
      { cells: ["Lookahead commander (learned + planning)", "−3.70 [−5.84, −1.56]", "−0.11 [−0.48, +0.26]"] },
      { cells: ["Original PPO, 72 h (learned)", "−3.91 [−6.12, −1.70]", "−0.32 [−0.75, +0.11]"] },
      { cells: ["Do nothing", "−4.41 [−6.59, −2.22]", "−0.82 [−1.30, −0.34]"] },
    ],
    honesty:
      "No learned commander beats the nearest-flames rule on unseen fires. The learned commanders in this table tie it: " +
      "every interval against it includes zero. The refinement did pay off within the learned models: the lookahead " +
      "commander, chosen on validation as the final one, beats the original 72-hour PPO by 0.21 [0.10, 0.32]. This is the " +
      "second use of the test set, with the rules written down before any test fire was played.",
  },
  roadmap: [
    { week: "Foundations", dates: "Oct 12 – 18", goal: "Interfaces fixed, map pipeline, first fire on real terrain, first viewer", status: "done" },
    { week: "Physics", dates: "Oct 19 – 25", goal: "Rothermel spread and moisture, unit scripts, training environment, frozen test set", status: "done" },
    { week: "Simulator", dates: "to Nov 24", goal: "Simulator v3: real roads, four unit types, water control and crew safety, frozen on Nov 24", status: "done" },
    { week: "First model", dates: "Nov 25 – Dec 5", goal: "First trained commander, evaluated against the dispatch rules", status: "done" },
    { week: "Refinement", dates: "Dec 5 – 7", goal: "Fine-tuned and lookahead commanders that target the first model's weak points, tested on the same unseen fires", status: "done" },
    { week: "Open source", dates: "Dec 8", goal: "Released on GitHub under the GNU AGPL-3.0, with a live demo in the browser", status: "done" },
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
    {
      title: "One training run",
      body: "The 72-hour training used one random seed, so the variation between training runs is not measured.",
    },
  ],
};
