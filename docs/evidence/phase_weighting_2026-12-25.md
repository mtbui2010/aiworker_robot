# Giving more training weight to the critical moments of manipulation demonstrations

Date of all readings: 2026-12-25. Papers were read as PDF text extracted with `pdftotext` (tables can lose their layout; the numbers used here were checked by hand against the extracted text).
Labels: **MEASURED** = a table or figure in the source. **CLAIMED** = stated without a shown measurement. **DERIVED** = my calculation. **GUESS** / **OPINION** = no source has this number.
pp = percentage points. ESS = effective sample size: how many equally weighted frames the weighted set is worth, in % (100% = uniform).

## 1. Short answers

**Q1. Is phase weighting supported?** Weakly to moderately. The closest test to your design (pi0.5, 600 real demos, frames near gripper events, contact and insertion upweighted) went from 52.2% to 58.9% over 90 real trials per policy. That is 47/90 against 53/90, p = 0.45 (DERIVED): a positive direction, not a proven gain. The same paper gained more from changing the demonstrations (67.8%).

**Q2. Is "3 from -4 s to +1 s around the grasp, 2 around the hand-over, 1 elsewhere" reasonable?** Yes, as an experiment arm. No paper tested these numbers. The weight 3 is inside the range that worked elsewhere (caps of 1.5 to 5), and the floor of 1 avoids the worst known failure. It should not become the default before a uniform control with several training seeds.

**Q3. Is the window in the right place?** The part before the grasp is right, and is the important part. For closed-loop VLAs an error costs most 0.5 to 1.25 s before the gripper closes, and much less at the closure itself. Starting at -4 s is wider than any tested window, but it has a reason in your setup: with a 50-step chunk at 15 fps, every frame from -3.3 s on has the grasp inside its chunk. The +1 s after the grasp has the weakest support.

**Q4. What can go wrong?** (a) Training-seed noise is larger than the effect: changing one loss weight from 1 to 0.5 gave +0.8 pp with one seed and -20.8 pp with another. (b) Too much weight starves the other phases. (c) A simple geometric rule can collapse the policy (48.5% to 2.0%). (d) Weighting repeats existing frames; it cannot add corrections that were never recorded.

**Correction to the brief.** VLA-Delta (2610.21306) does **not** weight critical moments when it fine-tunes. It pretrains with extra labels (phase, gripper change, contact), and its downstream fine-tuning uses only the plain flow-matching loss. It is evidence for auxiliary losses, not for phase weighting.

## 2. Evidence by technique

### 2a. Phase or keyframe weighting of frames (closest to your design)

| Source | Weights and window | Setting | Result | Fit to you |
|---|---|---|---|---|
| Liu et al., "Perfect Demo Makes Poor Teacher" (STAIR), CoRL 2026, [2606.15587](https://arxiv.org/abs/2606.15587) | Weight lambda within radius r of key moments (gripper open/close, contact, insertion, placement), else 1. **The values of lambda and r are not given in the paper.** | Real dual-arm PiperX, 6 tasks, 100 demos per task, trained as one mixture; 15 trials per task (90 per policy); no repeat of training seeds | MEASURED. pi0.5: 52.2 -> 58.9%. Own flow-matching VLA: 50.0 -> 56.7%. By difficulty (pi0.5): easy 90 -> 90, middle 56.7 -> 66.7, hard 10 -> 20 | **Best match**: flow matching, 600 demos, real, two arms. Frozen vision encoder: not stated |
| Same paper, data instead of weights | New demos: slower near contact, and/or small offsets with recovery | pi0.5, same protocol | MEASURED. Slow only 58.9%, recovery only 64.4%, both 67.8% (47/90 vs 61/90, p = 0.048, DERIVED) | Same. Needs new recording |
| Yang et al., "Not Where You Think", [2612.03212](https://arxiv.org/abs/2612.03212), Sec. S6.1 | Loss weight 0.5 on grasp/release (the 5 actions centred on a gripper command) or on free motion | OpenVLA-OFT, L1 loss, LoRA rank 32, 497 demos, LIBERO-Long (sim), 500 episodes per model, **2 seeds** | MEASURED. Uniform 85.0 / 85.4%. Grasp/release at 0.5: 85.8 / **64.6%**. Free motion at 0.5: **63.0** / 85.4% | Demo count matches; not flow matching. **The seed decides the result** |
| Yu et al., FrameSkip, [2605.13757](https://arxiv.org/abs/2605.13757) | Keeps the top 20% of frames by action change, visual change, progress and gripper change; 5 pruned batches to 1 full batch, after 5000 uniform warm-up steps. About 26:1 between kept and dropped frames (DERIVED) | Flow-matching DiT + Qwen3-VL-4B; three sim benchmarks; large sets (24K demos for RoboCasa-GR1) | MEASURED. Average 66.50 -> 76.15%. RoboCasa-GR1 47.8 -> 59.5. **Random 20% of frames: 66.83 average, no gain.** Adding gripper preservation to the other cues: +1.64 | Flow matching, but sim and mostly much more data |
| Wen et al., ICML 2021, [2106.06452](https://arxiv.org/abs/2106.06452) | Weight 5 on the top 10% of frames where a policy that sees only past actions fails; or softmax with temperature 0.1-0.2 | Driving and MuJoCo sim, policies with observation history | MEASURED. CARLA 33.0 -> 43.4%, only equal to the single-frame policy (42.7). W = 4 / 5 / 6: 41.9 / 43.4 / 41.3. HalfCheetah with the step weight: 615 -> 470 (worse) | Different regime; useful for the weight size and the failure mode |

### 2b. Learned criticality or value

| Source | Weights | Setting | Result | Fit |
|---|---|---|---|---|
| Ciftci et al., SCRIM, CoRL 2026, [2610.17709](https://arxiv.org/abs/2610.17709) | Softmax of a learned "how much does a small error hurt here" score; ESS 40.6 to 69.7% in sim. ESS on the robot not given | Real Franka, pi0.5, chunk 16, 70 and 100 demos, 25 trials per task; needed 50 and 150 extra robot rollouts | MEASURED. Real: 56 -> 76% (p = 0.23) and 56 -> 88% (p = 0.025) (p DERIVED). Sim, 100 rollouts: average 48.5 -> 61.5; no gain on PegInsertion (26 -> 25) | Demo count and flow matching match; costly to build |
| Same paper, simple rules at the same ESS | Close to object / slow motion | Sim, 4 tasks | MEASURED. Average 48.5% uniform; **distance to object 2.0%; slow motion 34.0%** | Warning against geometric rules without a floor |
| Chen et al., SARM, ICLR 2026, [2509.25358](https://arxiv.org/abs/2509.25358) | Weight 0 to 1 from predicted progress over a 25-action chunk | T-shirt folding, 200 h of data, 12 trials per task | MEASURED. 8 -> 83% and 0 -> 67% | Mostly removes bad data; little to gain on clean demos |
| Li et al., GR-BC, [2610.20504](https://arxiv.org/abs/2610.20504); Fang et al., HABC, [2606.17043](https://arxiv.org/abs/2606.17043); Han et al., DexHiL, [2603.09121](https://arxiv.org/abs/2603.09121) | GR-BC: range 0.5 to 1.5. HABC: 0 to 2. DexHiL: human corrections = 50% of samples | Real robots, using robot rollouts and human corrections | MEASURED. HABC 36 / 44 / 12 -> 92 / 88 / 38%. DexHiL tissue task 15/20 -> 19/20 | A later stage, once you have failed rollouts |

### 2c. Weights by speed, and slowing or resampling

| Source | Weights | Setting | Result | Fit |
|---|---|---|---|---|
| Peng et al., AttenA+, [2605.13548](https://arxiv.org/abs/2605.13548) | Per action step inside the chunk, larger when the hand is slow; clipped to [1/c, c], mean near 1 | LIBERO sim; real Franka with OpenVLA-OFT, 50-100 demos, 50 trials per task | MEASURED. pi0.5 on LIBERO 96.85 -> 97.95. Real 92.5 -> 97.0% (185/200 vs 194/200, p = 0.07, DERIVED). LIBERO-Goal: c = 2 gives +0.1 to +1.1, **c = 5 gives -2.5 to 0.0** | The real demos were recorded on purpose at 1/3 speed near contact |
| Kim et al., ESPADA, [2512.07371](https://arxiv.org/abs/2512.07371) | Free motion sped up 4x, precise parts 2x. Precise = segments labelled by a language model, plus gripper events padded by 2 frames | **Real ROBOTIS AI Worker**, ACT, 5 tasks, 10-30 trials each | MEASURED. 76.3 -> 90.0% at 2.26x speed; entropy-based DemoSpeedup 36.0% | Same robot family; ACT, not a flow-matching VLA |
| Arachchige et al., SAIL, CoRL 2025, [2506.11948](https://arxiv.org/abs/2506.11948) | No training weight: slows the robot when the predicted chunk contains a gripper change | Real and sim | One section read; the effect of this part alone was not extracted | Cheap run-time alternative |

**Sources disagree on slow motion as a sign of importance**: AttenA+ gains with it, SCRIM loses 14.5 pp on average with it. Likely reasons (OPINION): AttenA+ clips its weights, and its real demos were slow exactly where it mattered.

### 2d. Weighting steps inside the action chunk

| Source | Result | Fit |
|---|---|---|
| "Mixture of Horizons", [2511.19433](https://arxiv.org/abs/2511.19433), Table 4 | MEASURED. pi0.5, LIBERO, chunk 30, early steps weighted more: average 97.7 -> 98.1, but **long tasks 95.4 -> 94.4** | Little to win; it hurts the long tasks |
| AttenA+ (above) | Per-step weight by speed: about +1 pp on LIBERO | Small, near the ceiling |

I found no test of a per-step gripper-event weight inside a 50-step chunk.

### 2e. Separate coarse and fine policies

| Source | Result | Fit |
|---|---|---|
| Xu et al., Move-Then-Operate, ICML 2026, [2604.23620](https://arxiv.org/abs/2604.23620) | MEASURED. Two flow-matching experts with a learned switch: 68.9%, +24.1 pp over pi0; RoboTwin2 sim, 8 tasks, 50 demos per task, 100 trials per task | Promising, but a new architecture; no real-robot result found in the text |
| SPHINX, [2412.05426](https://arxiv.org/abs/2412.05426) (abstract and a few numbers only) | CLAIMED in the abstract: 86.7%, +41.1% over the next best, 440 real trials | Needs point clouds and extra labels |

### 2f. Auxiliary losses (phase, next gripper event, contact)

| Source | Weight and window | Setting | Result | Fit |
|---|---|---|---|---|
| Xu et al., StaKe, [2606.26801](https://arxiv.org/abs/2606.26801) | Two extra training outputs: phase, and joint pose at the next gripper change. Loss weight **0.01** each; phase label widened by **K = 25 frames, about 1 s** | pi0.5, **chunk 50**, 50 demos per task, whole model trained. Sim: 10 two-arm tasks, 100 episodes. Real: 4 tasks, 10 trials each | MEASURED. Sim 52.4 -> 59.8, gain on all 10 tasks; **Handover Block 55 -> 63**. Real 40.0 -> 62.5%. K = 0 / 15 / 20 / 25 / 30: 83.0 / 81.0 / 83.5 / 86.0 / 83.5 | **Second best match**: same chunk length, two arms, few demos, labels come from the gripper signal |
| Lu et al., VLA-Delta, [2610.21306](https://arxiv.org/abs/2610.21306) | Class-weighted labels for phase, gripper change and contact, in **pretraining only** (about 484 h of robot data) | LIBERO, RoboTwin; real: 5 tasks x 40 trials | MEASURED. The structured labels alone: 96.45 -> 96.90 on LIBERO. Real 68.0%, 5.5 pp above pi0.5 | Not reproducible at your scale |
| TA-VLA, [2509.07962](https://arxiv.org/abs/2509.07962) | Also predicts joint torque | Real, pi0, 20 trials per task | MEASURED. Torque prediction alone: button 5/20 -> 11/20, charger 0/20 -> 10/20 | Only if you record a usable torque or current signal |

**Your own data disagrees in part.** A local test of an auxiliary bottle-position loss (weight 0.1, SmolVLA, 3 seeds) showed no gain in offline grasp error. StaKe predicts a different target, so this is a caution, not a refutation.

## 3. Known failures

1. **Seed noise hides the effect.** Same recipe, two seeds: 85.8% against 64.6% (2612.03212, Table S36). STAIR states that its intervals do not cover training seeds. No robot comparison above that I read repeats the training seeds.
2. **Loss of other phases.** Wen et al.: with a high weight the car "fails even to follow its lane sometimes". Halving the free-motion weight cost 22.0 pp in one of two seeds. AttenA+ gets worse at a cap of 5.
3. **Wrong frames.** Distance to object: 48.5 -> 2.0% (SCRIM). My reading: after the grasp the hand stays at the object, so the whole carry gets the weight and the approach is starved. A fixed time window with a floor of 1 avoids this.
4. **Weight at the contact, not before it.** 2612.03212: a push of about 4 cm costs 34.1 pp in the approach and 13.6 pp at the grasp (6 policies, LIBERO-Long). For pi0.5: 19.6 and 11.0, with the peak 0.9 s before closing. Limits: mostly sim; the gap was not significant on SimplerEnv, and shrinks on RoboCasa. On a real robot with pi0.5: 16 of 96 failures in the approach, 4 at the grasp; no longer significant without the inverted-gripper test.
5. **Another view on which phase fails.** FrameSkip's Figure 2 shows failure rates of 16.5% (align), 31% (grasp), 4.5% (transport), 48.5% (release). "Where runs fail" and "where an error is costly" are different questions. Your own failure log should decide.
6. **Copycat effect.** The policy repeats its recent motion instead of looking. Shown for policies with observation history. If yours sees one frame plus the joint state, the related risk is leaning on the joint state. Weighting is not shown to fix that.
7. **The effect may fade with long training.** Byrd and Lipton, ICML 2019, [1812.03372](https://arxiv.org/abs/1812.03372) (abstract and introduction only): in deep classifiers importance weights matter early, and the effect diminishes over epochs. Not tested on flow-matching policies.
8. **Added recovery data can also hurt.** 2612.03212 retrained with artificial recovery segments: fewer failures after a push (-13.5 and -31.4 pp), but normal success fell by 12.8 and 27.2 pp. STAIR's human recovery demos helped. Use human ones, and check normal success.

## 4. Your design, in numbers (DERIVED)

Assumptions: 15 fps and 50-step chunks (3.33 s), from your local docs; episode lengths and grasp times from your two recording styles; hand-over window taken as +-1.5 s, because the brief only says "around". The hand-over times (15 s and 22 s) are my placeholders. Script: `/tmp/claude-1000/s/358533931124/scratchpad/code/weight_calc.py`.

| Episode | Grasp window, share of frames -> share of draws | ESS | A weight-1 frame is seen |
|---|---|---|---|
| 25 s, grasp at 8.1 s | 20% -> 39% | 78% | x0.66 as often |
| 33.5 s, grasp at 13.2 s | 15% -> 33% | 78% | x0.72 as often |
| Same episodes with weight 5 | 52% and 45% of draws | about 60% | x0.52 and x0.59 |

- **3/2/1 is mild.** ESS 78% is closer to uniform than anything SCRIM selected (41-70%), and far milder than FrameSkip.
- **A frame weight is not an action weight.** A frame brings its next 50 actions. In the 25 s case the actions at the grasp get about 2.0x the average weight, those 2 s before it 1.45x, and those 3 s after it still 1.18x. The real emphasis is smoother and later than the window suggests.
- **Why -4 s is defensible.** Frames before -3.3 s do not contain the grasp in their chunk. Your own probe also shows the problem starting there: at 100 frames before the grasp the policy is near the simple reference (3.2-3.4 against 3.0 cm), at 49 frames it is not (4.0-4.5 against 1.8 cm).

## 5. What to change

**Do now**
1. **Keep 3 / 2 / 1 with the floor of 1 as one arm, and train a uniform control**: same data, same number of steps, at least 3 seeds each. Without this the result cannot be read.
2. **Do not go above 3.** Gains elsewhere were found with caps of about 1.5 to 5, and 5 was already harmful in one of the two studies that tested it.
3. **Define the hand-over by its two events**: the receiving gripper closes, the giving gripper opens. Suggested window: 2 s before the first to 0.5 s after the second (GUESS; no paper tests a hand-over window).
4. **Take the event from the gripper command**, not from the measured gripper position, which lags.
5. **Remove standing-still frames inside the windows first.** Your sets have 12.7-19.1% still frames; weight 3 would triple the hesitation just before the grasp.
6. **Weight once**: in the sampler or in the loss, not both. In openpi the loss is a plain mean over the chunk, so a sampler needs no model change. LeRobot's main branch has a per-sample weighting hook; check that your installed version has it.
7. **Log the held-out loss per phase** (approach, grasp, carry, hand-over, release). This is how you see another phase being lost.

**Test next**
- A shorter window, -2 s to +0.5 s at weight 3, only if the first arm shows a gain. The measured cost peak lies inside it.
- StaKe's two auxiliary outputs at loss weight 0.01. Closest published setting to yours after STAIR.
- 20-30 new demos with a slow approach and small human corrections. STAIR's largest gain came from this kind of data (with 100 per task; whether 20-30 is enough is a GUESS).
- Weight on the final release, only if your failure log shows failures there.

**Ignore for now**: learned criticality (needs extra robot rollouts), per-step chunk weights, two-expert models, VLA-Delta-style pretraining.

## 6. Cheap experiment

| Step | What | Settles it | Stop if |
|---|---|---|---|
| 1. Offline | Uniform vs 3/2/1, 3 seeds each. Measure hand error in cm on held-out demos, asked 49 frames before the grasp and 10 frames before the hand-over, plus loss per phase | The 3 weighted runs are all better than the 3 uniform runs at the grasp, and no other phase gets worse | The ranges overlap: drop weighting, move the effort to new demos |
| 2. Robot | Best checkpoint of each, alternating runs, same object places, outcome logged per phase | See trial counts below | After 20 trials each the weighted one is not ahead |

Trials per policy for a two-sided 5% test with 80% power (DERIVED): 50 -> 80% needs 38; 50 -> 70% needs 93; 50 -> 60% needs 387. An effect of STAIR's size (52 -> 59%) needs about 790. **A normal robot test cannot confirm a gain that small.** This is why the offline measure comes first. It is only a proxy: an offline gain does not prove a robot gain.

## 7. Unknown or contested

- No paper found tests weight 3 with a -4 s to +1 s window, a separate hand-over weight, or phase weighting with a **frozen vision encoder**. GUESS: with a frozen encoder weighting can sharpen the action part, but cannot add visual detail the encoder does not carry, so expect the lower end of published gains.
- STAIR's lambda and r are unpublished, so its result cannot be copied exactly.
- Whether slow motion marks importance is contested (AttenA+ against SCRIM).
- Most 2026 sources are recent preprints or conference papers; I found no independent reproductions.

## 8. Coverage and sources

All read 2026-12-25.
- **Main text read, appendix in part:** 2606.15587, 2610.17709, 2106.06452, 2605.13548, 2605.13757, 2606.26801, 2610.21306; 2612.03212 (main text plus S6.1, S5.9 and push timing; its supplement is very long).
- **Only the relevant sections or tables:** 2511.19433, 2604.23620, 2512.07371, 2506.11948, 2509.25358, 2610.20504, 2606.17043, 2603.09121, 2509.07962.
- **Abstract, introduction or a few lines only:** 2412.05426, 1812.03372, 2506.05064 (DemoSpeedup), 2605.15536 (SkiP), 2508.06319 (balanced behaviour cloning), 2603.22760 (SG-VLA), 2610.26507 (cross-arm timing), 2306.17237 (HYDRA), 2307.14326 (AWE), 2605.28231 (ProgVLA).
- **Code checked:** openpi [`pi0.py`](https://github.com/Physical-Intelligence/openpi/blob/main/src/openpi/models/pi0.py) and [`train.py`](https://github.com/Physical-Intelligence/openpi/blob/main/scripts/train.py); LeRobot [`lerobot_train.py`](https://github.com/huggingface/lerobot/blob/main/src/lerobot/scripts/lerobot_train.py), main branch.
- **Could not open:** AnchorRefine (2604.17787): the download gave no readable PDF.
- **Local, read-only:** `docs/real_data_pi05.md` and the VLA report data (`datasets_style.csv`, `round_16_table1.csv`, `rounds.yaml`). No project details were sent to any search service.
