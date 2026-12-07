# RL experiments 2026: the master document for the report and the slides

**For:** Charbel and Antonios (writing the report and the slides), and anyone who must defend a number in front of
Dr. Trad. **Scope:** everything the commander's learning went through, from the baselines to the final test of
2026-12-07, in plain language. Every number has a source file; every RL number has the baselines next to it (rule 2);
every difference is a paired 95 % t-interval over the same fires.
**Date:** 2026-12-07. **Machine** for everything after 2026-12-05: Charbel's laptop (i7-13650HX, 16 GB, RTX 4050).
The 72 h run ran on a training PC (10 workers, CUDA).

Reading guide: §1 the problem · §2 the methods in the order we tried them · §3 how each algorithm works · §4 the
model we deploy · §5 results (val + test), curves and behaviour · §6 timeline of decisions · §7 limitations and future
work. Short answer at the top:

> **What we found.** PPO learns a commander that clearly beats doing nothing, random dispatch and an abstract-MDP
> planner, but on its own it does not beat the hand-written rule it was cloned from (nearest-flames). Imitation and
> fine-tuning tricks (DAgger, β/lr/entropy sweeps, a new unit-centric network, more PPO) closed most of the gap but not
> all of it. What did help was **planning with the learned critic**: at each decision, try four candidate orders on a
> copy of the simulator for 10 minutes and keep the one with the best reward + critic value (L1). L1 is the best
> commander on validation (−0.929 vs nearest −1.085), but its lead over nearest is not proven (the CI crosses zero) and
> rests largely on one windy fire. The test results of §5.3 are the second, labelled use of the test sets.

---

## 1. The problem as a Markov decision process

### 1.1 The task
A fire has just started somewhere in Lebanon (real terrain: Copernicus DEM 30 m, ESA WorldCover, OpenStreetMap roads,
real helibases and water points). A **commander** gives orders to a fleet of 13 unit slots (3 helicopters, 4 engines
with their crews, 3 hand crews, 3 drones) every 5 simulated minutes. The units are **scripts**: they fly, drive, walk,
drop water, cut line and refill by themselves; only the commander learns (rule 6). The task is **initial attack**:
keep the fire inside a 5.76 km window (192 × 192 cells of 30 m) for up to 6 hours. A fire that reaches the window's
edge has **escaped**.

### 1.2 State and observation
| part | shape | what is in it | why |
|---|---|---|---|
| map `grid` | 14 × 96 × 96 (the 192² window pooled 2 × 2) | 0 burning · 1 burned · 2 wet · 3 firebreak · 4 non-fuel · 5 spread potential · 6 elevation · 7 slope · 8 value (log) · 9 threat (fire arrival time) · 10 helicopter · 11 crew · 12 drone positions · 13 seen mask | everything a commander looks at on a map; burning, wet, threat and unit channels are max-pooled so one burning cell stays visible |
| status `vec` | 208 numbers | time of day (sin/cos), night flag, minutes to dark, wind speed + direction, a noisy 1 h forecast, moisture class; per slot: present, x, y, status, water, fuel, current sector, current mode | what is not on the map: the clock, the weather and each unit's state |

The true state (every cell's fuel moisture, the exact fire front, unit routes) is larger than the observation, but
with full view the observation carries what the decision needs, so we treat it as an MDP (with drones as the only
eyes it would be a POMDP, §7).

### 1.3 Actions and masks
Per slot, a pair **(sector, mode)**: the window is cut into 8 × 8 = 64 sectors of 720 m; modes are helicopter DROP /
REFILL / HOLD, engine LINE / ATTACK / REFILL / RETREAT, hand crew LINE / RETREAT / HOLD, drone SCAN / HOLD / RETURN.
13 slots × 2 = **26 discrete choices per decision** (875 logits). The joint space is about (64 · 3)¹³ ≈ 10²⁹ orders.
**Masks** remove impossible orders before the choice (a grounded helicopter cannot DROP, an absent slot can only do
its no-op), so the agent never wastes samples on them; 0 masked orders were taken in 6.22 M training decisions.

### 1.4 Reward (contract v3, `configs/reward.yaml` `scheme: phase5`)
Per decision, in value units divided by V_norm = 1,000 (one unit, so the terms can be compared):

| term | number | why it is there |
|---|---|---|
| value lost | − value of newly burned cells (village 45 · cedar 15 · farm 10 · forest 8 · shrub 2 · grass 1); a cell put out by water counts ½ | what society loses; villages weigh most |
| village exposure | − 10 % of a village cell's value per 10 min with a burning neighbour | houses next to flames are damaged even if not "burned" |
| burning cells | − 0.02 per burning cell-minute | a long, large active front is worse than a quick one |
| helicopter flight | − 0.5 per flight minute | flying costs; a 15-min drop trip (7.5) costs less than saving one forest cell (8) |
| crew caught | − 45 per crew caught by fire (≈ one village cell) | crew safety |
| fire out | + 40 once, when no cell burns before 6 h | finishing the job |
| escape | − max(value in the fire's projected path, 2 × value lost so far, 3 × the value it reaches before 6 h) | an escape must never be a cheap way out (D225) |

**Outcomes only:** no bonus for drops or line length, because that would teach activity, not results. γ = 0.99 per
5-minute decision (a loss 6 h away still weighs 0.49).

### 1.5 Termination vs truncation
- **Terminated** (the episode really ends): no cell burning (fire out), or the fire **escaped** (a burning border cell).
- **Truncated** at 6 h (72 decisions): the fire may still burn. PPO **bootstraps** V(s) there, so the agent knows that
  an unfinished fire is not free. Treating the cut-off as termination would teach "fires stop at 6 h".

### 1.6 Curriculum
| stage | share of the run | wind | other |
|---|---|---|---|
| calm | 10 % | ≤ 10 km/h | daytime starts, grass/shrub ignitions favoured, fixed fleet |
| windy | 20 % | ≤ 15 km/h | random fleet |
| full | 70 % | ≤ 20 km/h | the real training distribution (what val-v2 and test-v2 measure) |

Why: early PPO on hard, escaping fires only sees huge losses it cannot influence; starting easy lets the critic and
the policy learn what an order does first (D210, D217).

### 1.7 The splits, and why there are five
| set | fires | where | used for |
|---|---|---|---|
| **train** | generated at every reset, never repeated | 62 tiles: 60 bank tiles + Chouf + Akkar | learning only |
| **val-v2** | 60 frozen | held-out tiles and seeds (Bentael, Akkar, Chouf), one fire, mean wind 0.8–4.4 m/s, "average" dryness; bands calm 22 / windy 19 / full 19 | **every choice**: checkpoints, settings, the final commander |
| **hard val (v1)** | 60 frozen | same places; two ignitions on some, wind shifts, 42 of 60 fires ≥ 6 m/s | checking hard conditions (38–40 % of fires escape whatever is done) |
| **test-v2** | 60 frozen | **Damour + Horsh Ehden**, never seen in training or validation; calm 28 / windy 18 / full 14 | the headline result, run with `--final` only |
| **hard test (v1)** | 60 frozen | the same test regions, 38 fires ≥ 6 m/s, two ignitions, shifts | secondary result (42–45 % escape for every policy) |

The test regions are ≥ 3 km from any training or validation region, so the claim is "generalises to **unseen
locations in Lebanon**". The v2 sets (D218) were derived from the v1 sets when the Phase 5 reward and winds were set:
same tiles, ignitions and seeds, average days. The v1 sets stay as the "hard" sets. The test sets were run **twice**
in total: once on 2026-12-05 (the 72 h PPO, choice rule committed first) and once on 2026-12-07 (this document's §5.3,
choices made on val, rules committed first, D232).

---

## 2. Every method, in the order we tried it

Each row: what it is · why we tried it · what we expected · the result (val-v2, 60 fires, mean return per fire; higher
is better; paired 95 % CI) · what it changed. Nearest scores −1.085 and do-nothing −2.645 on val-v2.

### 2.1 Baselines (rules, D6, D233)
| baseline | what it does | val-v2 | test-v2 (Dec 5) |
|---|---|---|---|
| do-nothing | no orders | −2.645 | −4.409 |
| random | random valid orders | −2.742 | −4.491 |
| **nearest** (nearest-flames) | every unit to the burning cell nearest to it; engines ATTACK, helicopters DROP | **−1.085** | **−3.587** |
| line_ahead | engines and crews cut line ahead of the head | −1.177 | −3.573 |
| doctrine | nearest + the closest engine to a new fire + a village guard | −1.084 (= nearest; its village rule never fires on val-v2) | – |

**Why:** a learned commander is only worth something if it beats what a dispatcher would do with a simple rule.
**Changed:** nearest became the teacher for behaviour cloning and the bar to beat.

### 2.2 Abstract MDP: value iteration and tabular Q-learning (D224)
**What:** the observation is compressed into 405 states (fire size × wind × fire-to-village distance × free units ×
day/dusk/night); the 5 actions are rule *strategies* (nearest, line_ahead, nearest_air, nearest_ground, do_nothing)
for the next 5 minutes. Transitions and rewards counted from 480 random-strategy episodes → **value iteration** (exact
optimum of the abstract model); **tabular Q-learning** (ε-greedy 1.0 → 0.05, α 0.1, 10 rounds × 48 episodes) on the
real simulator. **Why:** the course's tabular methods, and a check of how far a tiny model can go. **Expected:** close
to the best rule. **Result:** Q-learning −1.549, value iteration −1.906 (test-v2 Dec 5: −4.006, −4.166): better than
do-nothing, below nearest. **Changed:** showed that a 405-state abstraction loses the information that matters (where
exactly the head runs), which is why a network on the full map is needed.

### 2.3 Behaviour cloning from nearest (D207–D209)
**What:** nearest plays 12,000 decisions; the network learns −log π(nearest's order | s) and, at the same time, its
critic learns the teacher's discounted return. **Why:** PPO from scratch at ~25 decisions/s would spend days learning
that helicopters should fly to the flames. **Expected:** a clone ≈ nearest as a starting point. **Result:** the clone
scored **−1.437**, 0.35 below nearest (CI −0.55 … −0.15), found only later (Phase 2, §2.5). Per-dimension agreement
0.94 looked excellent, but it counts absent slots and modes; the clone follows only **7.6 %** of nearest's sector
*moves* and copies it mostly by leaving units in place. **Changed:** the start of the 72 h run was weaker than we
believed.

### 2.4 MaskablePPO with a BC-KL anchor: the 72 h lab run (D207–D226)
**What:** after cloning, MaskablePPO through the curriculum for 6.22 M decisions (68.95 h at 25 decisions/s, 10
workers, CUDA learner, seed 1), with a penalty β · KL(π ‖ π_BC) that keeps early PPO near the clone (β 0.5 → 0 over
the first 20 %). lr 1e-4 → 1e-5, entropy bonus 0.002 → 0.0005, target_kl 0.15, γ 0.99, GAE λ 0.95.
**Why:** PPO is the standard, stable choice for a large discrete masked action space (§3.1). **Expected:** beat nearest
after a few million decisions. **Result:** the critic learned at once (explained variance 0.83 → 0.97); the policy
improved on its clone (+0.16, CI crosses 0), peaked at 2.4–3.4 M decisions and stayed flat: best checkpoint
`full_3366240` **−1.276** on val-v2, below nearest (−0.19). **First test use (2026-12-05, test-v2):** PPO −3.909 vs
nearest −3.587, paired **−0.32 (−0.79 … −0.04)**: below nearest, above do-nothing (+0.50), random, MDP. **This is the
main RL result and stays so.** **Changed:** started the diagnosis below.

### 2.5 Validation and hidden-bug checks (Phase 2, D230)
Four checks, so that "PPO is below nearest" is not a bug: (1) masks at `predict()`: 0 forbidden picks in 210,483
choice dimensions; (2) deterministic vs stochastic play: stochastic −0.11 (CI −0.31 … +0.09), no advantage; (3)
training vs evaluation observation: identical bit for bit; (4) the BC-only clone: −1.437 (§2.3). **Result: no bug.**
**Changed:** the gap was located at the start (the clone), plus two training effects: the policy drifted when β reached
0 (at 1.24 M), and updates froze late (lr and entropy decayed: approx KL 0.0035, clip fraction 0.02).

### 2.6 The "sticky clone" diagnosis
**What we saw:** with the "keep the current sector" bonus (D209), the clone gets the sector right 88 % of the time,
almost entirely by keeping units where they are (it keeps 97 % of the time; the teacher keeps 83–93 %). When the
teacher **moves** a unit, the clone keeps it 66–88 % of the time. **Why it matters:** the decisive orders in firefighting
are the moves (send the helicopter to the new head). A policy that rarely moves looks accurate and acts late.
**Changed:** every later imitation was judged on **move recall** (share of the teacher's moves copied), not accuracy.

### 2.7 DAgger clone (D236)
**What:** Dataset Aggregation: 1,000 teacher episodes, then 3 rounds where the *learner* plays and nearest labels every
state the learner visits (46.8 k samples). **Why:** plain cloning only sees states the teacher visits; once the clone
errs it lands in states it never saw. **Expected:** a clone close to nearest. **Result:** best clone `fit3_keep4`
**−1.236**: +0.20 over the run's clone (CI +0.04 … +0.36), move recall 33 % (was 7.6 %), still −0.15 below nearest
(CI −0.25 … −0.06). **Changed:** the better starting point for the fine-tune sweep (R1).

### 2.8 Fine-tune sweep R1 / R2 (β, lr, entropy; D235, D237)
**What:** continue PPO from a saved model with constant settings (the 72 h run had stopped moving once its schedules
decayed), anchored to the start model, crash-safe (30-min checkpoints, supervisor, resume after reboot).

| run | start + anchor | β · lr · ent | decisions | policy alone | vs nearest | vs its start |
|---|---|---|---|---|---|---|
| R1 | DAgger clone | 0.1 · 1e-4 · 0.002 | 261 k | **−1.202** | −0.117 (−0.195 … −0.038) | +0.034 (tie) |
| R2 | PPO best `full_3366240` | 0.05 · 1e-4 · 0.002 | 259 k | −1.273 | −0.188 (tie) | +0.003 (same policy) |
| R3 | – | skipped (R1 and R2 answered the question) | | | | |

**Expected:** a few hours of unfrozen PPO would close the gap. **Result:** it did not: R1 +0.03 over its start.
**Changed:** but R1's **critic**, trained on R1's own play, made the best lookahead (§2.9). The useful product of
fine-tuning was the critic, not the policy.

### 2.9 Critic-guided lookahead, L1 (D231, D234, D238)
**What:** at each decision, 4 candidates (PPO deterministic, PPO sampled, nearest, line_ahead) are each played on a copy
of the simulator for 2 decisions (10 minutes) and scored r₁ + γ r₂ + γ² V(s₂) with the critic; the best one's order is
executed (§3.6, §4.3). **Why:** the critic is good (explained variance 0.97) while the actor is not; using V to choose
among good candidates is one step of policy improvement. **Expected:** better than both PPO and nearest.

| lookahead | actor + critic | val-v2 | vs nearest | vs PPO best |
|---|---|---|---|---|
| Phase 3.1 | `full_3366240` | −1.025 | +0.060 (−0.189 … +0.309) | +0.251 (+0.022 … +0.481) |
| **L1** | **R1** | **−0.929** | **+0.156 (−0.080 … +0.392)** | **+0.347 (+0.108 … +0.585)** |
| with R2 | R2 | −1.031 | +0.054 (tie) | +0.245 |

L1 − Phase 3.1 = +0.095 (+0.019 … +0.172). **One fire carries most of the lead over nearest:** on `val_akkar_01_06_v2`
(windy) L1 contains the fire at 1.1 ha where nearest loses 191 ha (+7.0 on one fire = +0.12 of the +0.156); without it
L1 − nearest = +0.040 (−0.002 … +0.081). L1 picks line_ahead 45 %, PPO 43 % of the time. Cost 2.7 s per decision on
one CPU core. **Changed:** L1 became the final commander (D238, kept by the Monday rule D242).

### 2.10 PPO-LEI: expert iteration, round 1 (D239)
**What:** let L1 play 300 training fires; **distil** its choices into the network (−log π(a_L1) + KL to the previous
policy + critic regression); PPO 2.5 h from the distilled model; score. **Why:** if the network learns to choose what
the lookahead chooses, the policy improves without the 2.7 s cost (the AlphaZero idea). **Gate (written first):** policy
alone − R1 ≥ +0.05 or lookahead − L1 ≥ +0.03. **Result:** M1 − R1 **−0.073**, LA(M1) − L1 **−0.052** (CI −0.098 …
−0.006): **failed, stopped after round 1**. Distillation raised agreement with the lookahead only from 0.30 to 0.34
whole-order. **Why it stopped:** the network could not represent the lookahead's choices (next row).

### 2.11 The representation-limit finding
Three independent attempts (BC, DAgger, distillation of L1) all hit the same ceiling: the network copies *where units
are* but not *where they should go next* (move recall ~0.3). The SectorCNN reads the map per sector, but nothing in its
input tells it which unit is where relative to which sector: the actor must learn "unit k at (x, y) → sector s" through
dense layers from a number in `vec`. **Conclusion:** more data or more PPO with the same network will not close the
gap; the network needs unit-centric inputs. This motivated U1.

### 2.12 Unit-centric network U1 / U1b (D241)
**What:** R1's policy with the **actor** replaced (critic kept exactly): a CoordConv trunk (the grid plus x / y
coordinate channels, so position is visible to the convolutions), a **crop centred on each unit**, and one shared
scorer that rates each of the 64 sectors for each unit from (sector features, the unit's crop features, offset and
distance unit → sector, "this is my current sector"), plus a small mode head. Same observation, action and mask
(contract v3). Trained by imitation on DAgger's nearest labels + LEI's lookahead games.
- **U1:** plain imitation, epoch by held-out loss: move recall 0.32 (unchanged), val-v2 **−1.163** (+0.039 vs R1,
  CI crosses 0; passed GATE A).
- **U1b:** the same with **balanced moves** (moves and stays carry equal total weight; w_move 2.14, w_stay 0.65) and the
  epoch chosen by held-out move recall: move recall **0.82** on nearest's labels (from 0.32), 0.49 on L1's; val-v2
  **−1.112**: vs R1 **+0.090 (+0.008 … +0.172)** ✔, vs nearest −0.027 (−0.081 … +0.028) **tie**. The first pure
  network policy statistically level with nearest.
- LA(U1b) −0.951 (vs L1 −0.022, tie): a better actor did not make a better lookahead.

### 2.13 B: PPO on U1b (D242, D243)
**What:** PPO fine-tune of U1b anchored to itself (β 0.1 · lr 1e-4 · ent 0.002, CUDA), planned 4.75 h, 20-fire checks.
A torch underflow made the anchor KL infinite with U1b's peaked head; fixed by computing KL from log-probabilities
(D243, accepted), restarted. The laptop went into standby 06:31–09:03, so B trained ~2.6 active hours (105 k decisions).
**Result:** B best (ft_84480, best of the 20-fire checks) **−1.107** on val-v2, level with U1b (+0.005, CI −0.083 …
+0.092); LA(B) −1.048 (worse than LA(U1b), −0.096). **Changed:** nothing beat L1; the Monday rule kept **L1**; the best
pure policy is B best / U1b (equal).

### 2.14 The final test (second test use, 2026-12-07)
See §5.3. Rules committed before the run (`docs/audit/fine_tuning/TEST2_RULES_2026-12-07.md`, commit 94fbea1).
**Result:** L1 ties nearest on both test sets (test-v2 −0.110, CI −0.477 … +0.256) and beats the 72 h PPO on test-v2
(+0.212, CI +0.100 … +0.324); no learned policy beats nearest. Final commander stays **L1**.

---

## 3. How the algorithms work (and why these, not others)

### 3.1 PPO (Proximal Policy Optimization), as MaskablePPO
- **Actor-critic.** The actor π_θ(a | s) gives a probability to each order; the critic V_φ(s) predicts the discounted
  return from s.
- **Advantage with GAE.** After a rollout, Â_t = Σ_k (γλ)^k δ_{t+k} with δ_t = r_t + γ V(s_{t+1}) − V(s_t): "how much
  better than expected was this order". λ = 0.95 trades bias (small λ) against variance (λ = 1).
- **Clipped objective.** ratio ρ = π_θ(a|s) / π_old(a|s); loss = −min(ρ Â, clip(ρ, 1 ± 0.2) Â). Once an order's
  probability has moved 20 % the gradient stops pushing it: small, safe steps on the data just collected, reused for
  several epochs. **target_kl** (0.15) stops an update early if the policy moved too far.
- **Entropy bonus** (+ c · H(π)) keeps some randomness so the agent keeps exploring.
- **Masks:** forbidden orders get logit −∞, so probability 0, in both sampling and the loss.
- **Our extra KL term:** + β · KL(π_θ ‖ π_anchor) (§3.4).
- **Strengths here:** works with 26 categorical choices and masks; stable; uses parallel simulators. **Limits:**
  on-policy, so every sample is used for a few epochs then thrown away; at 25 decisions/s a 72 h run is only 6.2 M
  decisions; credit assignment over 13 units through one return is hard.

### 3.2 Behaviour cloning (BC)
Supervised learning of the teacher's orders: minimise −log π(a_teacher | s) on the teacher's states (+ critic regression
on its returns). **Strength:** fast, safe start. **Limit:** compounding errors: the clone only sees the teacher's states,
and averages away rare but crucial decisions (the moves, §2.6).

### 3.3 DAgger (Dataset Aggregation)
Iterate: the learner plays; the teacher labels every visited state; retrain on all data so far. Fixes BC's compounding
errors by training on the learner's own mistakes. **Limit:** needs a teacher that can label any state (our rules can)
and it can only reach the teacher's level.

### 3.4 BC-KL anchor
Loss + β · KL(π_θ ‖ π_anchor), with KL(p ‖ q) = Σ_a p(a) (log p(a) − log q(a)) summed over the 26 action dimensions
(computed from log-probabilities, D243). It keeps PPO near a policy we know is decent while it looks for better orders.
In the 72 h run β fell from 0.5 to 0 over the first 20 %; in fine-tunes it was constant (0.1). **Limit:** the anchor
also holds the policy back from large improvements; when it ends, the policy can drift (as seen at 1.24 M).

### 3.5 The critic, and the lookahead as a policy-improvement step
The critic V(s) ≈ E[Σ γ^k r_{t+k}] is trained by regression on returns. Policy iteration says: given V of a policy,
the greedy choice argmax_a [r + γ V(s′)] is at least as good. Our lookahead does that over a **small, good candidate
set** with a **2-step** model rollout on the real simulator: score(c) = r₁ + γ r₂ + γ² V(s₂). Because the candidates
include nearest and line_ahead, the lookahead can only pick something worse than a rule if the critic misjudges the
two states 10 minutes later. **Limit:** needs a copy of the simulator (a perfect model of the fire); costs 4 × 2
simulated decisions per real decision; inherits the critic's errors.

### 3.6 Expert iteration (PPO-LEI)
Alternate: (1) the expert (lookahead) plays, (2) the network is trained to imitate the expert, (3) the better network
makes a better expert. Works when the network can represent the expert's choices; ours could not (§2.11).

### 3.7 Value iteration and Q-learning (abstract MDP)
- **Value iteration:** V(s) ← max_a Σ_{s′} P(s′|s,a) [R(s,a,s′) + γ V(s′)] until it stops changing; P and R counted from
  random-strategy episodes. Exact for the abstract model, so the gap to the real task is the abstraction's fault.
- **Q-learning:** Q(s,a) ← Q(s,a) + α [r + γ max_{a′} Q(s′,a′) − Q(s,a)] from real play, ε-greedy; needs no model.
- **Strength:** fully explainable tables, a lower bound on what planning over rules can do. **Limit:** 405 states
  cannot say where the head is; the actions are whole rules, so they cannot beat the best mix of rules by much.

### 3.8 Why not SAC, TD3, DDPG, DQN or RLHF
- **SAC, TD3, DDPG** are built for continuous actions (a Gaussian or deterministic output). Ours are 26 discrete
  choices with masks; discrete SAC exists but is not in SB3, and off-policy replay of 1 MB observations at our scale
  does not fit 16 GB of RAM.
- **DQN** needs one Q-value per joint action: 10²⁹ outputs. Factorising per unit breaks the joint credit; it also has no
  native action masks in SB3.
- **RLHF** learns a reward from human preferences; our reward is defined by outcomes (value, crews, escape) and is
  known, so there is nothing to learn from preferences. (Behaviour cloning already uses human-designed rules as the
  "human" signal.)

---

## 4. The current model, and how L1 decides

### 4.1 The network (R1, the one inside L1)
```
grid [14, 96, 96] ─ conv 3×3, 32 ─ ReLU ─ conv 12×12 stride 12, 64 ─ ReLU → [64, 8, 8]   (one cell per action sector)
                                                + order map [13, 8, 8] (where each unit is ordered now)
                    → flatten → Linear 256 ─ ReLU ┐
vec [208] ─ Linear 64 ─ ReLU ─────────────────────┴→ 320
actor:  own copy of the CNN → 320 → Linear 256 ─ ReLU → 875 logits + "keep current sector" bonus → 26 masked softmaxes
critic: own copy of the CNN → 320 → Linear 256 ─ ReLU → V(s)
```
- The second convolution's kernel = stride = one sector, so output cell k reads exactly sector k of the map: "sector 27"
  in the action and cell 27 of the feature map are the same piece of ground.
- Actor and critic have **separate** CNNs (with one shared CNN the critic's gradient was 1,000× the actor's, D208);
  **ReLU** heads (tanh saturated and stopped the actor's gradient, D208).
- **Keep bonus** (D209): + w_slot on the logit of each unit's current sector (learned, starts at 4), because a unit
  that is re-ordered re-plans its work from scratch.

### 4.2 U1b's additions (the best pure policy)
Same critic. The actor adds CoordConv (x / y channels), a crop of the feature map centred on each unit, and a shared
scorer per (unit, sector) that sees the offset and distance from the unit to the sector and a "current sector" flag;
trained with moves weighted as much as stays. It reads "where am I, where is the fire relative to me", which the old
actor had to infer from numbers.

### 4.3 How L1 decides at deployment
```mermaid
flowchart LR
  OBS["observation<br/>(grid + vec)"] --> C1["PPO deterministic"]
  OBS --> C2["PPO sampled"]
  OBS --> C3["nearest"]
  OBS --> C4["line_ahead"]
  C1 & C2 & C3 & C4 --> SIM["each on a copy of the simulator<br/>10 min = 2 decisions"]
  SIM --> SC["score = r₁ + γ r₂ + γ² V(s₂)<br/>(R1's critic)"]
  SC --> BEST["execute the best candidate's orders"]
```
1. Four candidate orders for all 13 units.
2. Each candidate is played on a deep copy of the environment (tiles, config and Rothermel tables shared; a copy steps
   bit-identically to the original) for 2 decisions: its own orders, then the same policy again.
3. Score = reward of the 10 minutes + γ² × the critic's value of the state reached.
4. The best candidate's first orders go to the real units (ties: the first in the order above).

**Why it is deployable in real time:** one decision costs 2.7 s on one CPU core (4 candidates × 2 simulated
decisions); a decision is due every 5 minutes, so the commander uses < 1 % of the time it has. It needs the simulator
(the same one the viewer replays) as its forecast model, fed with the current fire state, wind and units.

---

## 5. Results

### 5.1 Validation (val-v2, 60 fires): the ladder
| commander | val-v2 mean | vs nearest (95 % CI) |
|---|---|---|
| **L1 = lookahead(R1)** (final) | **−0.929** | +0.156 (−0.080 … +0.392) tie |
| LA(U1) | −0.946 | |
| LA(U1b) | −0.951 | |
| lookahead(full_3366240), Phase 3.1 | −1.025 | +0.060 tie |
| LA(B) | −1.048 | |
| doctrine | −1.084 | +0.001 tie |
| **nearest** | **−1.085** | |
| B best (PPO on U1b) | −1.107 | |
| U1b | −1.112 | −0.027 (−0.081 … +0.028) tie |
| U1 | −1.163 | −0.078 tie |
| line_ahead | −1.177 | |
| R1 | −1.202 | −0.117 (−0.195 … −0.038) worse |
| DAgger clone | −1.236 | −0.151 (−0.246 … −0.055) worse |
| R2 | −1.273 | −0.188 tie |
| lab PPO best `full_3366240` | −1.276 | −0.19 (−0.47 … +0.05) tie |
| PPO-LEI M1 | −1.275 | −0.190 (−0.315 … −0.065) worse |
| BC clone of the 72 h run | −1.437 | −0.352 (−0.551 … −0.152) worse |
| MDP Q-learning | −1.549 | |
| MDP value iteration | −1.906 | |
| do-nothing | −2.645 | |
| random | −2.742 | |

![val-v2 ladder](figures/val_v2_ladder.png)

**The journey** (every method in the order it was built; mean return per fire with its 95 % CI; the green band is
nearest's own CI). Every network alone (blue) sits at or below nearest; every network + lookahead (red) sits above it,
but inside the band: the val-v2 differences are real in the paired comparison only for a few pairs (§5.1 table), and
the per-fire spread is large. Data: `figures/journey_val_v2_2026-12-07.csv`.

![journey](figures/journey_val_v2_2026-12-07.png)

**Where the return goes** (mean of each reward term per fire, val-v2). Value lost is the largest cost for every policy;
what separates L1 from nearest is mostly *less value lost* (−0.522 vs −0.621 per fire), then less village exposure
(−0.175 vs −0.199) and fewer burning cell-minutes (−0.203 vs −0.228); L1 even flies slightly less (−0.057 vs −0.062).
Do-nothing has no flight cost and almost no fire-out bonus, but loses 2× nearest's value and 4.8× its village exposure.
Data: `figures/reward_terms_val_v2_2026-12-07.csv`.

![reward terms val-v2](figures/reward_terms_val_v2_2026-12-07.png)

### 5.2 Learning curves, checkpoint curves, behaviour checks
- **All five training runs side by side** (`figures/training_curves_2026-12-07.png`, raw values in
  `training_curves_2026-12-07.csv`; restarted runs keep only the points written after the restart). Left: the lab run;
  its training return falls at ~1.9 M decisions because the stage changes from windy to full fires (calm 0–0.62 M,
  windy –1.87 M, full after; harder fires, not worse play), its entropy rises from ~1.3 M and then falls to ~2, and its KL shrinks to 0.003 (the policy
  stops moving). Right: the four fine-tunes. R2 keeps a much higher entropy (≈ 6–8, other β), long run B keeps the
  smallest KL (≈ 0.008, the anchor holds it close to U1b), and none of the built-in evals (20 val fires, dotted =
  nearest) reaches nearest.

  ![training curves](figures/training_curves_2026-12-07.png)
- **72 h run** (`docs/audit/training_validation_2026-12-05/20261125-1532_commander_curves.png`): explained variance
  0.83 → 0.97; approx KL always ≪ 0.15 and 0.0035 at the end; the BC-KL term rises to 0.47 as β → 0 at 1.24 M; the
  in-training 12-fire eval never passed nearest and was flat from ~3 M.

  ![72 h curves](../audit/training_validation_2026-12-05/20261125-1532_commander_curves.png)
- **Checkpoints on val-v2** (60 fires): −1.452 (0.5 M) → −1.278 (2.37 M) → **−1.276 (3.37 M, chosen)** → −1.326 (final
  6.22 M): learned in ~2 M decisions, flat after.

  ![checkpoints](../audit/training_validation_2026-12-05/val_v2_checkpoints.png)
- **B checkpoints** (20 first val-v2 fires; U1b −0.504 on the same fires): 64 k −0.506 · **84 k −0.499** · 105 k −0.525.
- **Behaviour checks** (test-v2, Dec 5; what a firefighter would see): PPO re-orders 7.7 % of unit-decisions (nearest
  15.7 %), keeps 5.4 units at work per decision (nearest 5.4), drops 42 % of its water on the fire and 50 % ahead of it
  (nearest 36 / 62 %), 7 % of drops far from the fire (nearest 2 %), first unit at work after 43 min (nearest 42), crews
  caught 2 in 60 fires (nearest 7). Hidden-bug checks: §2.5.

### 5.3 The final test (second test use, after fine-tuning, chosen on val)
**Labelled: second test use (after fine-tuning, chosen on val).** Rules committed before any test fire was played
(`docs/audit/fine_tuning/TEST2_RULES_2026-12-07.md`, commit 94fbea1); full tables in
`docs/audit/fine_tuning/TEST2_2026-12-07.md`. The first test use (2026-12-05: the 72 h PPO below nearest) stays the
first result and is not replaced. Every choice (final commander L1, best pure policies U1b / B best) was made on
validation; the test changed nothing.

**Nothing changed underneath.** All six policies of the first test use reproduce their Dec 5 numbers on every one of
the 60 fires of both sets (deterministic play). Test-set files and model checksums were unchanged.

**test-v2 (headline, 60 fires, winds < 6 m/s), mean return per fire; paired difference vs nearest (95 % t-interval):**

| policy | val-v2 | test-v2 | − nearest | reading |
|---|---|---|---|---|
| **L1 = lookahead(R1), final** | −0.929 | −3.697 | −0.110 (−0.477 … +0.256), 30 w / 16 l | tie |
| lookahead(U1b) | −0.951 | −3.616 | −0.029 (−0.205 … +0.147) | tie |
| U1b (unit-centric net) | −1.112 | **−3.437** | +0.150 (−0.122 … +0.422) | tie (best mean) |
| B best (PPO on U1b) | −1.107 | −3.644 | −0.057 (−0.151 … +0.037) | tie |
| R1 (fine-tuned) | −1.202 | −3.759 | −0.173 (−0.329 … −0.016) | **loses** |
| lab PPO best (72 h) | −1.276 | −3.909 | −0.323 (−0.753 … +0.107) | tie |
| MDP Q-learning | −1.549 | −4.006 | −0.419 (−0.848 … +0.010) | tie |
| MDP value iteration | −1.906 | −4.166 | −0.580 (−1.031 … −0.128) | **loses** |
| nearest (rule) | −1.085 | −3.587 | – | – |
| line_ahead (rule) | −1.177 | −3.573 | +0.013 (−0.185 … +0.212) | tie |
| do-nothing | −2.645 | −4.409 | −0.822 (−1.304 … −0.340) | **loses** |

- **No learned commander beats nearest on test.** L1 ties nearest, as on val. Over all 60 fires it wins more fires than it
  loses (30 / 16), but one windy fire (`test_damour_test_27_v2`, −10.75 vs nearest) moves the mean below zero. Without
  that one fire (the pre-registered sensitivity check) L1 is +0.070 (+0.007 … +0.133) and lookahead(U1b) +0.055
  (+0.005 … +0.105). That is a check, not the headline. The same pattern appeared on val (L1's lead rested on one fire).
- **Learned vs the lab PPO (72 h):** L1 +0.212 (+0.100 … +0.324), 44 w / 11 l, **beats**; lookahead(U1b) +0.293
  (+0.025 … +0.562), **beats**; U1b, B best and R1 tie it. So the fine-tuning and lookahead work did improve on the 72 h
  run on unseen fires, but only up to the rule's level.
- **Where the return goes** (figure below, data in the CSV next to it): L1 loses **less** than nearest in every damage
  term (value lost −1.768 vs −1.890, village exposure −0.293 vs −0.332, burning −0.694 vs −0.731) but **more** in the
  escape term (−0.820 vs −0.509). The escape term is where the one bad fire lands. U1b has the smallest escape term
  (−0.442), which is why it has the best mean.

![test-v2 reward terms](figures/reward_terms_test_v2_2026-12-07.png)

**Hard v1 test (secondary, escape-dominated, 60 fires):** every policy ties nearest (−53.171); L1 −53.278 (−0.108,
CI −0.932 … +0.716), U1b −53.297, B best −53.072, MDP Q −53.000. 43–45 % of fires escape whatever the commander does, so
these differences are noise. In calm fires (wind < 6 m/s) L1, U1b, B best and nearest beat the lab PPO.

![paired differences vs nearest, both test sets](figures/test2_vs_nearest.png)

**Deviations from the written plan (all logged, nothing hidden):**
- **lookahead(U1b) was dropped on the hard test** by the team (2026-12-07), before any hard-test result was seen, to save
  time; it was run on test-v2 only. It had a val-v2 score (−0.951), so it was a real candidate; it lost to L1 on val.
- **Three runs did not finish and were rerun in new folders** (`ABANDONED.txt` in each): U1b on the hard test hung at
  55/60 (a pool worker died) → rerun with 3 workers; lookahead(U1b) on test-v2 hung at 57/60, was stopped by hand once
  (the user had to leave), and was lost once to a laptop bluescreen at 35/60 (bugcheck 0x4E, CPU-only run) → the 4th try
  (`_rerun3`, 4 workers) finished. Deterministic play means a rerun plays the same fires the same way.
- **Confidence intervals:** this run uses paired 95 % t-intervals (written in the rules); the Dec 5 report used bootstrap
  intervals. Same per-fire data, slightly different interval widths; the readings (beats / tie / loses) do not hinge on it.

**Results table for the slides** (every policy, val-v2 and test-v2, 60 fires each; mean return per fire with a 95 % t-interval; difference vs nearest = paired 95 % t-interval on the same fires; beats / loses only when the CI excludes 0). val-v2 chose every model, so its numbers are optimistic; test-v2 is the second, labelled test use. Data: `docs/report/figures/results_table_val_test_2026-12-07.csv`.

| policy | val-v2 mean (95 % CI) | val-v2 − nearest (paired CI) | test-v2 mean (95 % CI) | test-v2 − nearest (paired CI) |
|---|---|---|---|---|
| L1 = lookahead(R1), final | −0.929 (−1.477 … −0.382) | +0.156 (−0.080 … +0.392) tie | −3.697 (−5.838 … −1.556) | −0.110 (−0.477 … +0.256) tie |
| lookahead(U1b) | −0.951 (−1.517 … −0.386) | +0.134 (−0.105 … +0.372) tie | −3.616 (−5.581 … −1.650) | −0.029 (−0.205 … +0.147) tie |
| U1b (unit-centric net) | −1.112 (−1.723 … −0.500) | −0.027 (−0.081 … +0.028) tie | −3.437 (−5.032 … −1.841) | +0.150 (−0.122 … +0.422) tie |
| B best (PPO from U1b) | −1.107 (−1.692 … −0.522) | −0.022 (−0.130 … +0.086) tie | −3.644 (−5.546 … −1.741) | −0.057 (−0.151 … +0.037) tie |
| R1 (PPO fine-tune) | −1.202 (−1.837 … −0.567) | −0.117 (−0.195 … −0.038) loses | −3.759 (−5.698 … −1.821) | −0.173 (−0.329 … −0.016) loses |
| lab PPO best (72 h) | −1.276 (−1.899 … −0.653) | −0.191 (−0.457 … +0.075) tie | −3.909 (−6.119 … −1.699) | −0.323 (−0.753 … +0.107) tie |
| MDP Q-learning | −1.549 (−2.259 … −0.839) | −0.464 (−0.697 … −0.232) loses | −4.006 (−6.214 … −1.797) | −0.419 (−0.848 … +0.010) tie |
| MDP value iteration | −1.906 (−2.634 … −1.177) | −0.821 (−1.237 … −0.404) loses | −4.166 (−6.342 … −1.990) | −0.580 (−1.031 … −0.128) loses |
| nearest (rule) | −1.085 (−1.671 … −0.499) | – | −3.587 (−5.413 … −1.761) | – |
| line_ahead (rule) | −1.177 (−1.827 … −0.526) | −0.092 (−0.180 … −0.003) loses | −3.573 (−5.269 … −1.877) | +0.013 (−0.185 … +0.212) tie |
| do-nothing | −2.645 (−3.410 … −1.881) | −1.560 (−2.067 … −1.054) loses | −4.409 (−6.595 … −2.223) | −0.822 (−1.304 … −0.340) loses |

**Conclusion.** The final commander is **L1** (fixed on val). On unseen test fires it **ties the nearest-flames rule** and
**beats the 72 h PPO**. Reinforcement learning plus a critic-guided lookahead reached the level of a good hand-written rule,
not above it.

---

## 6. Timeline of decisions (D-numbers, `PROJECT.md` §16)
| date | D | decision |
|---|---|---|
| 2026-10-13 | – | contract v1 frozen (obs, action, reward terms) |
| 2026-10-22 | D72–D74 | contract v2: escape = terminated with a penalty, 13 fixed unit slots |
| 2026-10-24 | D89 | window 192 cells (5.76 km) |
| 2026-11-17 | D207 | COMMANDER: BC + MaskablePPO through a curriculum, reward = the contract's |
| 2026-11-20 | D208 | separate actor / critic CNN, ReLU heads, fixed reward scale |
| 2026-11-20 | D209 | order map + "keep the current sector" bonus |
| 2026-11-20 | D210–D212 | procedural training fires, 72 h budget, two training PCs (only seed 1 delivered) |
| 2026-11-24 | D216–D218 | Phase 5 reward and land values, wind curriculum, val-v2 / test-v2 frozen |
| 2026-11-24 | D221 | contract v3 (Phase 5 reward terms) |
| 2026-11-24 | D223–D226 | measured reward scale; abstract MDP; escape burn-on; BC-KL anchor + lower entropy |
| 2026-12-05 | D230 | fine-tune plan after the 72 h run (diagnosis: drift, frozen updates, noisy checkpoint choice) |
| 2026-12-05 | D231, D234 | critic-guided lookahead |
| 2026-12-05 | D232 | honest-reporting rule for a second test use |
| 2026-12-05 | D233 | doctrine baseline |
| 2026-12-05 | D235–D237 | fine-tune mode with crash safety; DAgger clone; sweep settings |
| 2026-12-06 | D238 | Monday test plan, fallback L1 |
| 2026-12-06 | D239 | PPO-LEI with written gates (round 1 failed) |
| 2026-12-06 | D240 | learner device with CPU fallback |
| 2026-12-06 | D241 | unit-centric actor (U1 / U1b) |
| 2026-12-06 | D242 | long run + Monday rule (final = L1 unless beaten with CI > 0) |
| 2026-12-07 | D243 | KL anchor from log-probabilities (accepted) |
| 2026-12-07 | D244 | second test use run as written; LA(U1b) hard test dropped; reruns after hangs/crash |

---

## 7. Limitations and future work

### 7.1 Limitations (say them before anyone asks)
- **One training seed.** Only seed 1 of the 72 h run exists; PROJECT §7 asks ≥ 5 seeds for a success claim. Every RL
  number is one run.
- **Compute.** 6.2 M decisions in 69 h on one PC (25 decisions/s); the fine-tunes ran a few hours each on a laptop
  whose GPU bluescreened under PPO, so no hyper-parameter search was affordable.
- **Validation reuse.** val-v2's 60 fires chose the checkpoint, the settings, the lookahead and the final commander,
  so val-v2 numbers are optimistic (selection). That is why the test sets exist, and why their second use is
  labelled.
- **Small sets.** 60 fires per set: paired CIs of about ±0.1–0.4; smaller differences are not claimed. L1's val lead
  over nearest rests largely on one fire.
- **US fire science on Lebanese maps.** Rothermel and Anderson fuel models are validated on US fuels; our fuels are
  mapped from land cover, not measured in Lebanon. Unit numbers (bucket, speeds, line rates) come from news and US
  tables (🔴 in `docs/knowledge/assumptions.md`).
- **The hard sets are escape-dominated.** 42–45 % of hard-test fires escape whatever the commander does; one escape
  costs more than everything else on a fire, so the hard mean ranks escapes, not tactics.
- **The lookahead needs a perfect model.** L1 plans on a copy of the simulator; in reality the forecast fire would
  differ from the real one.

### 7.2 Future work
- **Unit-centric features in the observation** (each unit's surroundings as input), instead of rebuilding them inside
  the actor (U1b showed they matter).
- **Longer PPO** from U1b (B had 2.6 h), with the same anchor, on a machine that does not sleep.
- **More seeds** (≥ 5) for every claim.
- **Expert iteration at scale** now that the network can represent moves (U1b move recall 0.82): distil L1 into U1b.
- **Drones as sensors** (POMDP): the commander sees only what drones and crews see; needs memory (recurrent or
  belief map).
- **Reinforcement waves**: units arriving over time from farther bases; the commander decides when to call them.
- **Live-mode lookahead**: run L1 in the viewer's live mode, with the forecast fed from the current state.

---

## Sources
- First test use and the 72 h run: `docs/audit/TRAINING_VALIDATION_2026-12-05.md`, tables in
  `docs/audit/training_validation_2026-12-05/`.
- Fine-tune phases: `docs/audit/fine_tuning/` (PHASE1–3, SWEEP_R1/R2, LEI_ROUND_1, GATE_A, U1B, B_REPORT,
  TEST2_RULES_2026-12-07, TEST2_2026-12-07).
- How training works: `docs/how-training-works.md`; decisions: `PROJECT.md` §16.
