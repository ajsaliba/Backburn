/**
 * Everything the product site says, in one typed object.
 *
 * Why one file: the Express server serves it at GET /api/content and the React page renders it, so the text lives in
 * exactly one place. The site presents the PRODUCT in plain words; technical detail (methods, numbers, versions) lives in
 * the GitHub repository (D267). The `problem`, `approach` and `credits` texts are fixed by the team: change them only
 * when asked. The replays' figures in `compare` are checked against the recorded episodes by server/app.test.ts.
 * After any change here run `npm run seo:check` (skill /site-seo).
 */

export interface Stat {
  value: string;
  label: string;
}

export interface Step {
  title: string;
  body: string;
}

/** One layer of the approach: a title, a sentence and the facts ticked under it. */
export interface Layer extends Step {
  rows: string[];
}

/** One response to the same recorded fire, in the comparison. */
export interface FireResponse {
  /** The recorded episode in web/public/data/runs/index.json; its burned area and minutes are checked by a test. */
  run: string;
  name: string;
  body: string;
  burnedHa: number;
  /** Minutes until the fire was out; null = still burning when the six-hour replay ends. */
  outAfterMin: number | null;
  /** Picture of the end state: `<image>-800.avif` and `<image>-1600.avif` under client/public. */
  image: string;
}

export interface Question {
  question: string;
  answer: string;
  link?: { label: string; href: string };
}

export type SocialName = "Instagram" | "LinkedIn" | "GitHub" | "X" | "TikTok";

/** One of Backburn's own profiles, in the footer. */
export interface Social {
  name: SocialName;
  /** The full address of the profile. null = not created yet: the button stays hidden until the address is filled in. */
  href: string | null;
}

export interface Person {
  name: string;
  /** Their LinkedIn profile, shown under the name. */
  linkedin: string;
  /** Profile picture under client/public: 480 × 480 px square JPEG centred on the face (shown in a square frame). */
  photo: string;
}

export interface SiteContent {
  updated: string;
  project: {
    title: string;
    tagline: string;
    repo: string;
    /** LOOKOUT, the training-fleet console, published with the site at /lookout/ as a demo (D253). */
    lookout: string;
    social: Social[];
  };
  /**
   * What search engines and link previews show (D260): the page's <title>, meta description, canonical address and
   * social card. Written into build/client/index.html by scripts/prerender.mjs, with robots.txt and sitemap.xml.
   */
  seo: {
    /** The public address of the site, no trailing slash; canonical links and the sitemap are built from it. */
    url: string;
    /** The <title>: the product name, then the words people search for. At most 60 characters. */
    title: string;
    /** The meta description: shown under the link in search results. 70 to 160 characters. */
    description: string;
    /** What the product is, in the words people search for: must appear in the title, the description and the headline. */
    phrase: string;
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
    intro: string;
    stats: Stat[];
    context: Step[];
    whyRl: string[];
    gap: string[];
  };
  approach: Layer[];
  simulator: {
    title: string;
    intro: string;
    features: Step[];
    fleetTitle: string;
    fleet: { name: string; count: string; body: string }[];
  };
  compare: {
    title: string;
    intro: string;
    responses: FireResponse[];
    finding: string;
    more: { label: string; href: string };
  };
  lookout: {
    title: string;
    intro: string;
    points: string[];
  };
  questions: {
    title: string;
    items: Question[];
  };
  closing: string;
}

export const content: SiteContent = {
  updated: "2026-12-24",
  project: {
    title: "The wildfire response simulator built on real terrain",
    tagline:
      "Backburn shows how a fire moves across the hills of Lebanon, and what changes when helicopters, engines, ground " +
      "crews and drones are sent to meet it.",
    repo: "https://github.com/ajsaliba/Backburn",
    lookout: "/lookout/",
    social: [
      { name: "Instagram", href: null },
      { name: "LinkedIn", href: null },
      { name: "GitHub", href: "https://github.com/ajsaliba/Backburn" },
      { name: "X", href: null },
      { name: "TikTok", href: null },
    ],
  },
  seo: {
    url: "https://backburn-site.ajsaliba.workers.dev",
    title: "Backburn: wildfire response simulator on real terrain",
    description:
      "Backburn is a free wildfire response simulator. Replay fires in 3D on real Lebanese terrain and compare how " +
      "each response changes the outcome.",
    phrase: "wildfire response simulator",
    image: "/images/hero-map.jpg",
    imageAlt: "The Backburn simulator's 3D map of the Chouf terrain with a burned perimeter, engine crews and helicopters",
    googleSiteVerification: "2W13JVStpqnSL2rq3ho3mg5cbk2TxkUfJeRmXLZRnms",
    keywords: [
      "Backburn",
      "wildfire response simulator",
      "wildfire simulator",
      "wildfire simulation",
      "wildfire containment",
      "firefighting simulation",
      "Lebanon wildfires",
      "reinforcement learning",
      "open source",
    ],
  },
  credits: {
    title: "Designed and built by",
    body:
      "The simulator, the learning setup, the baselines, the evaluation, the viewers and this site were designed " +
      "and built by Antonios Saliba and Charbel Chaaya.",
    people: [
      {
        name: "Antonios Saliba",
        linkedin: "https://www.linkedin.com/in/antonios-saliba-070a19299/",
        photo: "/images/team/antonios-saliba.jpg",
      },
      {
        name: "Charbel Chaaya",
        linkedin: "https://www.linkedin.com/in/charbel-chaaya-51738b325/",
        photo: "/images/team/charbel-chaaya.jpg",
      },
    ],
  },
  problem: {
    intro:
      "We simulate a wildfire on real terrain and train one learning commander that decides, every five simulated " +
      "minutes, where to send a small fleet with limited water, fuel and daylight. It is judged against standard " +
      "dispatch rules on maps, fires and winds it never trained on. Backburn is open source under the GNU AGPL-3.0: " +
      "the simulator, the training code, the viewer and this website are all on GitHub.",
    stats: [
      { value: "4", label: "unit types under one commander" },
      { value: "30 m", label: "grid cells on real elevation and land cover" },
      { value: "60", label: "Lebanese terrain tiles in the training bank" },
      { value: "6 h", label: "per episode, one decision every 5 min" },
    ],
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
  approach: [
    {
      title: "Terrain",
      body: "Copernicus DEM elevation and ESA WorldCover land cover become 30 m tiles with fuel, value and water points.",
      rows: ["30 m cell size", "192 cells per side of the window around the fire", "8 × 8 command sectors"],
    },
    {
      title: "Fire",
      body: "An in-house Rothermel (1972) spread model with moisture, wind, slope, spotting and a crown-fire proxy.",
      rows: ["Rothermel rate of spread", "16 spread directions", "Moisture, wind and spotting", "Crown-fire proxy"],
    },
    {
      title: "Units",
      body: "Helicopters, engines, hand crews and drones are scripts: given a sector and a mode, they fly, drive, drop, cut and refill.",
      rows: ["Helicopter × 3", "Engine crew × 4", "Hand crew × 3", "Drone × 3"],
    },
    {
      title: "Commander",
      body: "The only learner. Every 5 minutes it reads a map of the fire and gives each unit a sector and a mode.",
      rows: ["1 min physics step", "5 min decision step", "≤ 72 decisions per episode"],
    },
    {
      title: "Evaluation",
      body: "60 frozen fires on held-out terrain, played by every policy, with baselines and 95 % confidence intervals.",
      rows: ["Value lost", "Hectares burned", "Escape rate"],
    },
  ],
  simulator: {
    title: "Watch a fire and its response, minute by minute",
    intro:
      "Open the simulator in your browser and choose a recorded fire. The hills, roads and villages are real places in " +
      "Lebanon. Up to six hours of fire play back at the speed you set.",
    features: [
      {
        title: "Follow the fire",
        body: "Fly in to the fire line, check the wind behind it and see how much land has burned so far.",
      },
      {
        title: "Ride along with a crew",
        body: "Click any helicopter or crew to follow it. You see its current order, the water it has left and where it is going.",
      },
      {
        title: "Ask why",
        body:
          "When the AI commander leads, open Brain mode. It lists every order, how confident the commander was, and what " +
          "a simple dispatch rule would have done.",
      },
    ],
    fleetTitle: "The fleet",
    fleet: [
      { name: "Helicopters", count: "3", body: "Drop water ahead of the fire and refill at nearby sources. They stay on the ground at night." },
      { name: "Engine crews", count: "4", body: "Reach the fire by road, spray from the truck, then walk in to cut firebreaks." },
      { name: "Hand crews", count: "3", body: "Go where trucks cannot and clear a line with hand tools." },
      { name: "Drones", count: "3", body: "Scout the fire from the air." },
    ],
  },
  compare: {
    title: "One fire, four responses",
    intro:
      "This fire starts in the hills of Bentael. The wind and the terrain are the same every time, and only the " +
      "decisions change. Pick a response to see where the fire ended up.",
    responses: [
      {
        run: "val_bentael_01_28_v2_do_nothing_demo1207",
        name: "No response",
        body: "Nobody is sent. This is what the fire does by itself.",
        burnedHa: 60.8,
        outAfterMin: null,
        image: "/images/compare-none",
      },
      {
        run: "val_bentael_01_28_v2_nearest_demo1207",
        name: "Closest flames first",
        body: "A simple dispatch rule: every unit goes to the flames nearest to it.",
        burnedHa: 12.4,
        outAfterMin: 186,
        image: "/images/compare-rule",
      },
      {
        run: "val_bentael_01_28_v2_lab_ppo_demo1207",
        name: "First AI commander",
        body: "Learned to command by practising in the simulator for 72 hours.",
        burnedHa: 15.9,
        outAfterMin: null,
        image: "/images/compare-ai-first",
      },
      {
        run: "val_bentael_01_28_v2_U1b_demo1207",
        name: "Refined AI commander",
        body: "Built on the first one, and better at telling when a unit should move.",
        burnedHa: 13.3,
        outAfterMin: 214,
        image: "/images/compare-ai-refined",
      },
    ],
    finding:
      "This is one fire. Over 60 test fires the AI had never seen, the refined commander did about as well as the " +
      "closest-flames rule. It has not beaten it yet.",
    more: { label: "Read the full results on GitHub", href: "https://github.com/ajsaliba/Backburn/blob/main/docs/FINAL_MODELS.md" },
  },
  lookout: {
    title: "Lookout keeps watch while the AI trains",
    intro:
      "Training a commander takes days, often on several computers. Lookout puts all of them on one screen, so you know " +
      "how far each has got and which one needs you.",
    points: [
      "See progress and time left for every computer",
      "Get a warning when one falls behind",
      "Pause, resume or stop training from your own desk",
    ],
  },
  questions: {
    title: "Questions people ask",
    items: [
      {
        question: "What is Backburn?",
        answer:
          "A wildfire response simulator. It recreates a fire on a real piece of Lebanese terrain, sends a small " +
          "firefighting fleet to it, and records what happens so you can replay it and compare responses.",
      },
      {
        question: "Can it be used on a real fire?",
        answer:
          "No. Backburn is made for study, teaching and discussion. It does not forecast real fires and must not be used " +
          "to direct crews.",
      },
      {
        question: "How close is it to reality?",
        answer:
          "The fire follows a published model that fire scientists have used for decades. Some inputs are estimates, " +
          "such as Lebanon's vegetation types and how fast crews work. Use it to compare responses with each other, and " +
          "don't read a single replay as a prediction.",
      },
      {
        question: "Where do the maps come from?",
        answer:
          "Elevation and land cover come from the public Copernicus and ESA WorldCover satellite datasets. Roads and " +
          "places come from OpenStreetMap.",
      },
      {
        question: "Do I need to install or pay for anything?",
        answer:
          "No. The simulator and the Lookout demo open in your browser. Backburn is open source under the GNU AGPL-3.0, " +
          "so you can also download it and run your own fires.",
      },
      {
        question: "Where are the technical details?",
        answer: "In the GitHub repository: how the fire, the units and the AI work, every result, and the code itself.",
        link: { label: "Open the repository", href: "https://github.com/ajsaliba/Backburn" },
      },
    ],
  },
  closing: "Pick a fire and press play",
};
