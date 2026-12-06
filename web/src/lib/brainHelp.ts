// Brain mode explanations (D242): the words a first-time viewer needs, kept apart from the drawing code so they can be
// read and corrected in one place. Three kinds:
//   HELP      one entry per part of the panel: what it is, how to read it, why it matters
//   GLOSSARY  the terms the panel uses (sector, logit, saliency, advantage, …) in plain words
//   TOUR      the first-visit guided tour: a few steps, each pointing at one part of the panel
// Every claim here must stay true to what the panel draws (lib/brain.ts, components/BrainPanel.tsx).

export interface HelpEntry {
  title: string;
  what: string; // one sentence: what this part shows
  read: string[]; // how to read it, one point per line
  why: string; // why it matters (what to say in a demo)
}

export type HelpKey =
  | "overview"
  | "timeline"
  | "forward"
  | "orders"
  | "why"
  | "sees"
  | "saliency"
  | "sectors"
  | "evidence"
  | "modes"
  | "numbers"
  | "story"
  | "channels"
  | "conv"
  | "sectorconv"
  | "dense"
  | "architecture"
  | "critic"
  | "episode"
  | "ending"
  | "training"
  | "bc"
  | "updates"
  | "validation"
  | "settings";

export const HELP: Record<HelpKey, HelpEntry> = {
  overview: {
    title: "What Brain mode is",
    what: "A look inside the trained commander: the neural network that decides, every 5 simulated minutes, where each helicopter, engine, hand crew and drone goes and what it does there.",
    read: [
      "Every 5 sim-minutes the network gets a picture of the fire (its observation) and returns one order per unit: a sector of the map and a mode (for example DROP water, build a LINE).",
      "This panel replays those decisions one at a time and shows the network's own numbers for each: what it saw, how sure it was, and what pushed it to that order.",
      "Nothing here is computed in the browser. The numbers were recorded in Python from the real network (the brain trace), and every order is checked against the recorded episode.",
    ],
    why: "It turns the trained model from a black box into something you can question: for any order you can see what the network looked at and how confident it was.",
  },
  timeline: {
    title: "Decision timeline",
    what: "The episode's decisions, one bar per decision (one every 5 sim-minutes, up to 72 = 6 hours).",
    read: [
      "The highlighted bar is the decision on screen. Click any bar, or press < and >, to jump to it.",
      "Green bars: after that decision things went better than the critic expected (positive advantage). Orange: worse than expected. Taller bar = bigger surprise.",
      '"Stop at each decision" pauses playback on every new decision, so you can explain it before going on.',
    ],
    why: "It shows at a glance which moments of the fire surprised the network, which are the ones worth explaining.",
  },
  forward: {
    title: "Forward pass",
    what: "What happens inside the network at this decision, from the input map on the left to the orders on the right.",
    read: [
      "Input map: the 14 layers of the observation (fire, burned ground, water, fire lines, terrain, value, threat, unit positions), drawn as one picture.",
      "Conv 3×3: the first layer of filters, each looking at 3 × 3 neighbouring cells for a local pattern (a fire edge, a slope, a wet patch). Bright = strong response.",
      "Sector conv: the map squeezed to 8 × 8, one cell per sector a unit can be sent to.",
      "Dense / Actor: layers of neurons that combine everything (bright = active, dark = off).",
      "Orders: the actor's output scores become probabilities over sectors and modes; impossible choices are removed (the mask); the order shown is the selected unit's.",
      "Below, the critic: a second network that reads the same input and outputs one number, V(s), how good the situation looks.",
    ],
    why: "It shows the whole chain from pixels to an order in one row, so the audience sees that the decision is a computation, not a rule written by hand.",
  },
  orders: {
    title: "Orders at this decision",
    what: "One row per unit: the order the network gave it, how confident it was, and what the hand-written rule would have done.",
    read: [
      "Order = sector + mode. Sectors are named like a chessboard: columns A–H west to east, rows 1–8 north to south (the 8 × 8 grid over the map).",
      "first / kept / new: the unit's first order, the same sector as before, or a change of sector.",
      "Confidence = probability of the chosen sector × probability of the chosen mode. 100 % means the network had no doubt.",
      'Rule: "same" when the teacher rule (the nearest-flames dispatcher) would give the same order; otherwise the sector the rule would pick.',
      "Click a row to explain that unit below and in the 3D view.",
    ],
    why: "Disagreements with the rule are where the network has learned something of its own (or made a mistake): the most interesting rows to discuss.",
  },
  why: {
    title: "Why this unit got its order",
    what: "Three pictures and two charts that explain the selected unit's order with the network's own numbers.",
    read: [
      "Left: what the network sees. Middle: where it looked. Right: how likely each sector was.",
      "Below: which inputs the order leaned on, the probability of each mode, and a few raw numbers.",
      "At the bottom, the same facts as plain sentences.",
    ],
    why: 'Together they answer the question anyone watching will ask: "why did it send the helicopter there?"',
  },
  sees: {
    title: "What it sees",
    what: "The network's input for this decision, drawn as one map: 96 × 96 cells of 60 m (the 5.8 km window around the fire).",
    read: [
      "Grey relief = elevation. Red/orange = burning cells, dark = burned, blue = wet (water dropped), yellow lines = fire lines, warm tint = threat (fire arriving soon) and value at risk.",
      "Dots are units (the selected one is larger, with a white ring). The dashed line goes from the selected unit to the centre of the sector it was ordered to.",
      "The grid is the 8 × 8 sector grid with its letters and numbers.",
    ],
    why: "This is all the network knows: if something is not on this map (or in the small list of numbers such as wind and time), the network cannot use it.",
  },
  saliency: {
    title: "Where it looked (saliency)",
    what: "Which cells of the input mattered most for this order: if those cells changed a little, the probability of this order would change the most.",
    read: [
      "Bright cells = strong influence, dark = almost none. The scale is logarithmic, so both the strongest spots and the weaker background structure stay visible.",
      "Burning cells are outlined in fire colour underneath, so you can see whether the network looked at the fire, at the terrain ahead of it, or somewhere else.",
      "Technically: the size of the gradient of log π(order) with respect to each input cell.",
    ],
    why: "A sensible commander looks at the fire front and the ground it is heading to. If the bright spots sit there, the network attends to the right places; if not, that is worth saying too.",
  },
  sectors: {
    title: "How likely each sector",
    what: "The probability the network gave to sending this unit to each of the 64 sectors, after impossible sectors were removed.",
    read: [
      "Each square is a sector; the number is its probability in % (brighter = more likely).",
      "Thick yellow box: the chosen sector. Dashed white box: the sector the rule would choose. Dotted box: the sector the unit holds now.",
      "Hatched squares are masked: the unit is not allowed to go there now (out of reach, not a valid target for this unit type).",
    ],
    why: "It shows whether the order was a clear choice (one bright square) or a close call between several sectors.",
  },
  evidence: {
    title: "What the order leaned on",
    what: "How much each input layer pushed this order, as shares that add up to 100 %.",
    read: [
      "Each bar is one input: a map layer (burning, threat, elevation, …) or a group of numbers (the unit's own status, wind, time).",
      "Fire-coloured bars are fire inputs, blue is water, yellow the rest.",
      "Technically: the share of |gradient × input| per input (map layers measured against their mean, so a layer that is the same everywhere scores 0).",
    ],
    why: "It tells you in one glance whether the network decided from the fire itself, from the terrain, or from the unit's own state (water left, fuel, position).",
  },
  modes: {
    title: "Mode probabilities",
    what: "How likely each action mode was for this unit, after impossible modes were removed.",
    read: [
      "Helicopters: DROP water, REFILL, HOLD. Engines: LINE (cut a fire line), ATTACK (spray the fire), REFILL, RETREAT. Hand crews: LINE, RETREAT, HOLD. Drones: SCAN, HOLD, RETURN.",
      "The chosen mode is highlighted. A struck-through mode is masked (for example REFILL when the tank is already full).",
    ],
    why: "The mode is half of every order: the same sector with DROP or with HOLD are very different decisions.",
  },
  numbers: {
    title: "Raw numbers",
    what: "Three numbers from inside the network for this unit's sector choice.",
    read: [
      "Sector entropy: how spread out the sector probabilities are. 0 = one certain choice; the maximum (shown) = no preference at all.",
      "Raw logit: the network's score for the chosen sector before the keep bonus is added. Probabilities come from these scores (softmax).",
      "Keep bonus: a learned extra score on the sector the unit already holds, because changing a unit's order costs time (a crew loses the line it was building).",
    ],
    why: "Entropy is the honest confidence measure; the keep bonus explains why units often stay where they are.",
  },
  story: {
    title: "In plain words",
    what: "The same facts as the charts above, written as sentences. Every number comes from the trace.",
    read: [
      "Read it aloud in a demo: it says where the unit was sent, how sure the network was, what it leaned on and whether the rule agrees.",
    ],
    why: "A ready-made explanation of the order for someone who does not read charts.",
  },
  channels: {
    title: "Input: 14 channels",
    what: "The observation exactly as the network receives it: 14 maps of 96 × 96 cells, one per kind of information.",
    read: [
      "0 burning · 1 burned · 2 wet (water left) · 3 fire line · 4 non-fuel (rock, road, water) · 5 spread potential · 6 elevation · 7 slope · 8 value at risk · 9 threat (fire arriving soon) · 10 helicopters · 11 ground crews · 12 drones · 13 seen by drones.",
      "Bright = high value in that layer. Static layers (terrain) look the same at every decision; the fire layers change.",
    ],
    why: "These are the only eyes the network has; next to them it gets a short list of numbers (time, wind, each unit's status).",
  },
  conv: {
    title: "Convolution 3 × 3",
    what: "The first learned layer: filters that each scan the map for one small local pattern.",
    read: [
      "Each picture is one filter's response over the whole map (bright = the pattern is there). The 8 strongest filters at this decision are drawn.",
      "The bar chart on the right is the mean response of every filter; yellow bars are the ones drawn.",
      "ReLU: negative responses are set to 0, so only matches show.",
    ],
    why: 'This is where raw pixels become features such as "fire edge" or "steep uphill", learned from experience, not programmed.',
  },
  sectorconv: {
    title: "Sector convolution",
    what: "A layer that squeezes the map to 8 × 8 so that each cell describes exactly one sector (the ground an order points at).",
    read: [
      "Each small square is one channel of this layer; inside it, cell i describes sector i.",
      "Next to these the network adds an order map: a 1 where each unit is currently ordered (that is how the keep bonus knows the held sector).",
    ],
    why: "It is why the network can score sectors directly: its internal picture is aligned with the action grid.",
  },
  dense: {
    title: "Dense layers",
    what: "Fully connected layers of neurons that mix everything the earlier layers found.",
    read: [
      "Each small square is one neuron: bright = strongly active, dark = 0 (switched off by ReLU).",
      "Grid features come from the map; vector features from the list of numbers; the actor layer feeds the orders and the critic layer feeds V(s).",
    ],
    why: "Which neurons light up changes with the situation: a fire near a village activates a different pattern than a fire in empty forest.",
  },
  architecture: {
    title: "Architecture",
    what: "Every layer of the commander's network, with its output shape and number of weights.",
    read: [
      "Output = the shape of what the layer produces. Weights = the numbers learned in training. What it does = one line per layer.",
    ],
    why: "Useful when asked how big the model is and how it is built (SectorCNN with MaskablePPO actor and critic heads).",
  },
  critic: {
    title: "The critic at this decision",
    what: "The critic's view of this moment: how good the situation looked, what reward came, and whether that was a pleasant surprise.",
    read: [
      "V(s): the critic's estimate of all future reward from here. Rewards are losses (negative), so closer to 0 = a better situation.",
      "Reward r: what these 5 minutes actually cost (value burned, crews caught, flight minutes…). 0 = nothing lost.",
      "TD error δ = r + γ·V(next) − V(now): one-step surprise. Positive = better than expected.",
      "Advantage A: the surprise smoothed over the following decisions (GAE). PPO uses it to decide whether to make these orders more or less likely.",
      "Return G: the discounted reward that really came until the end of the episode.",
    ],
    why: "This is how the network learns: orders followed by a positive advantage become more likely, the others less likely.",
  },
  episode: {
    title: "Over the whole episode",
    what: "The critic's numbers for every decision of the episode, as charts.",
    read: [
      "Top: what the critic expected (V) against what really came (G). Close lines = a good critic.",
      "Middle: reward per decision (each bar is a loss).",
      "Bottom: advantage (bars) and TD error (line). The yellow vertical line is the decision on screen; click a chart to jump.",
    ],
    why: "It shows where the critic was wrong, which is exactly where training pushes the policy.",
  },
  ending: {
    title: "How the episode ended",
    what: "The outcome: fire out, escaped (reached the window's edge) or still burning at the 6-hour limit, with the area burned and value lost.",
    read: [
      "Return is the total discounted reward of the episode (closer to 0 = less lost).",
    ],
    why: "The final score the network was trained to improve.",
  },
  training: {
    title: "How this network was trained",
    what: "The four steps that produced this network, with the numbers from its training run.",
    read: [
      "1 Teacher plays: the nearest-flames rule plays many episodes and every (observation, order) pair is kept.",
      "2 Behaviour cloning: the network first learns to copy the teacher (supervised learning).",
      "3 PPO curriculum: then it learns from its own rewards by reinforcement learning, on harder and harder fires; a KL penalty keeps it near the copied policy at first.",
      "4 Validation: it is scored on frozen scenarios it never trained on, always next to the baseline rules.",
    ],
    why: "Copying first gives the network a sensible start; reinforcement learning is how it can become better than the rule it copied.",
  },
  bc: {
    title: "Behaviour cloning",
    what: "How well the network learned to copy the teacher, epoch by epoch.",
    read: [
      "Loss (left): lower = closer to the teacher. The dashed held-out line uses data the network did not train on; if it rises while the training loss falls, the network memorises.",
      "Agreement (right): the share of single orders identical to the teacher's, and the share of whole decisions (all units) identical.",
    ],
    why: "It shows the starting point of reinforcement learning.",
  },
  updates: {
    title: "PPO updates",
    what: "The health of reinforcement learning, one point per update.",
    read: [
      "Episode reward: should rise. Explained variance: near 1 = the critic predicts returns well.",
      "Entropy: how random the policy still is (it should fall slowly). KL and clip fraction: how much each update changed the policy (small = stable).",
    ],
    why: "These curves are how you tell a healthy training run from a broken one.",
  },
  validation: {
    title: "Validation, next to the baselines",
    what: "The network's mean return on frozen validation scenarios during training, with the baseline rules on the same scenarios.",
    read: [
      "Higher = less lost. The network is only better than a rule if its line is above that rule's dashed line.",
    ],
    why: "The honest comparison: an RL result is never reported without the baselines next to it.",
  },
  settings: {
    title: "Learning settings",
    what: "The main PPO settings of this run, as saved in its run folder (configs/training.yaml).",
    read: [
      "γ: how much future losses count. GAE λ: how far the advantage looks ahead. clip ε: the largest change per update.",
      "Rollout, minibatch and epochs: how much experience is collected and how often it is reused per update.",
    ],
    why: "The knobs to name when asked how the training was set up.",
  },
};

export interface GlossaryEntry {
  term: string;
  plain: string;
}

/** Terms used in the panel, alphabetical. Plain words first; the exact definition where it helps. */
export const GLOSSARY: GlossaryEntry[] = [
  {
    term: "Action mask",
    plain:
      "The list of orders that are impossible right now (a sector out of reach, REFILL with a full tank). Their probability is set to 0 before the network chooses.",
  },
  {
    term: "Activation",
    plain:
      "The output of a neuron or filter for this input. After ReLU it is 0 (off) or positive (on); brighter pictures mean stronger activations.",
  },
  {
    term: "Actor",
    plain:
      "The part of the network that outputs the orders (a probability for every sector and mode of every unit).",
  },
  {
    term: "Advantage (A, GAE)",
    plain:
      "How much better (positive) or worse (negative) things went after a decision than the critic expected, smoothed over the next decisions with λ. PPO makes orders with a positive advantage more likely.",
  },
  {
    term: "Behaviour cloning (BC)",
    plain:
      "Supervised learning where the network copies a teacher's orders. Used as the starting point before reinforcement learning.",
  },
  {
    term: "Brain trace",
    plain:
      "The file this panel reads: every decision's inputs, activations, probabilities, saliency and critic numbers, recorded in Python from the real network (scripts/train_commander.py --explain).",
  },
  {
    term: "Channel",
    plain:
      "One layer of the input map (for example burning cells or elevation). The network sees 14.",
  },
  {
    term: "Clip ε",
    plain:
      "PPO's limit on how much one update can change the probability of an order (for example 0.2 = at most 20 %), which keeps learning stable.",
  },
  {
    term: "Confidence",
    plain: "Probability of the chosen sector × probability of the chosen mode.",
  },
  {
    term: "Convolution",
    plain:
      "A small learned filter slid over the whole map; it responds where its pattern appears.",
  },
  {
    term: "Critic",
    plain:
      "A second network that estimates V(s), how good the current situation is. It is only used for learning; the orders come from the actor.",
  },
  {
    term: "Decision",
    plain:
      "One moment when the commander gives orders: every 5 simulated minutes, at most 72 per episode (6 hours).",
  },
  {
    term: "Dense layer",
    plain:
      "A layer in which every neuron is connected to every input of the layer before.",
  },
  {
    term: "Entropy",
    plain:
      "How spread out a probability distribution is: 0 = one certain choice; ln(number of choices) = no preference.",
  },
  {
    term: "Episode",
    plain:
      "One fire from ignition to its end: fire out, escaped, or the 6-hour limit.",
  },
  {
    term: "Evidence share",
    plain:
      "How much one input pushed an order, as a share of 100 % (from |gradient × input|).",
  },
  {
    term: "γ (gamma)",
    plain:
      "The discount: a loss one decision later counts γ times as much as a loss now (0.99 here).",
  },
  {
    term: "Keep bonus",
    plain:
      "A learned extra score for the sector a unit already holds, so the network only moves a unit when it is worth the lost work.",
  },
  {
    term: "KL divergence",
    plain:
      "A measure of how different two policies are. Used to keep updates small and to keep the network near the copied teacher at first.",
  },
  {
    term: "Logit",
    plain:
      "A raw score from the network before it becomes a probability (higher score = higher probability, via softmax).",
  },
  {
    term: "Mode",
    plain:
      "What a unit does in its sector: DROP, REFILL, HOLD (helicopter); LINE, ATTACK, REFILL, RETREAT (engine); LINE, RETREAT, HOLD (hand crew); SCAN, HOLD, RETURN (drone).",
  },
  {
    term: "Observation",
    plain:
      "Everything the network is given at a decision: the 14-channel map plus a vector of numbers (time, wind, forecast, each unit's status).",
  },
  {
    term: "Policy (π)",
    plain:
      "The rule that turns an observation into orders; here, the actor network.",
  },
  {
    term: "PPO",
    plain:
      "Proximal Policy Optimization: the reinforcement learning method used. It nudges the policy towards orders with positive advantage, a limited amount per update.",
  },
  {
    term: "ReLU",
    plain:
      "The switch inside each neuron: negative values become 0, positive values pass.",
  },
  {
    term: "Return (G)",
    plain:
      "The discounted sum of the rewards that really came after a decision, until the end of the episode.",
  },
  {
    term: "Reward",
    plain:
      "The score of each 5-minute step: minus what was lost (value burned, villages exposed, crews caught, helicopter flight minutes, a large penalty if the fire escapes), plus a bonus when the fire is out. The exact terms and weights are in configs/reward.yaml. A loss or 0, except the bonus.",
  },
  {
    term: "Saliency",
    plain:
      "How strongly each input cell influenced an order: the size of the gradient of log π(order) with respect to that cell.",
  },
  {
    term: "Sector",
    plain:
      "One square of the 8 × 8 grid laid over the map (about 720 m across). Orders send units to a sector. Named A1 (north-west) to H8 (south-east).",
  },
  {
    term: "Teacher rule",
    plain:
      "The hand-written dispatcher the network first copied (nearest flames: send each unit to the closest fire).",
  },
  {
    term: "TD error (δ)",
    plain:
      "One-step surprise: r + γ·V(next) − V(now). Positive = the step went better than the critic expected.",
  },
  {
    term: "V(s), value",
    plain:
      "The critic's estimate of all future (discounted) reward from this situation. Rewards are losses, so closer to 0 = better.",
  },
];

export interface TourStep {
  title: string;
  body: string;
  target?: string; // data-tour id of the part to point at
  tab?: "decision" | "network" | "critic" | "training"; // the tab to open first
}

/** The first-visit tour (D242): short, in the order a newcomer needs it. */
export const TOUR: TourStep[] = [
  {
    title: "Welcome to Brain mode",
    body: "This shows how the trained commander (a neural network) decides, every 5 simulated minutes, where each unit goes and what it does. Six short steps show you around; you can reopen this tour any time with the Guide button.",
  },
  {
    title: "1 · Move through the decisions",
    body: 'Each bar is one decision. Click a bar, use the arrows, or press < and >. Green bars went better than the network expected, orange worse. Tick "Stop at each decision" to pause on every one.',
    target: "timeline",
  },
  {
    title: "2 · The orders",
    body: "One row per unit: where it was sent (a sector such as D4) and what to do there (a mode such as DROP), how confident the network was, and whether the hand-written rule agrees. Click a row to explain that unit.",
    target: "orders",
    tab: "decision",
  },
  {
    title: "3 · Why that order",
    body: "Three pictures: what the network sees, where it looked (saliency), and how likely each sector was. Below them, what the order leaned on, the mode probabilities, and the same facts in plain words.",
    target: "why",
    tab: "decision",
  },
  {
    title: "4 · Inside the network",
    body: "The forward pass at the top shows the decision flowing through the layers. The Network tab shows every layer in detail.",
    target: "forward",
    tab: "decision",
  },
  {
    title: "5 · How it learns",
    body: "The Critic tab shows the numbers PPO learns from (expected value, reward, advantage). The Training tab shows how the network was trained and how it compares with the baseline rules.",
    target: "tabs",
  },
  {
    title: "6 · Help is everywhere",
    body: 'Every box has an ⓘ button that explains it. "Explain all" opens every explanation at once, and the Glossary lists every term (logit, entropy, advantage…). That\'s it: enjoy exploring.',
    target: "helpbar",
  },
];
