# VLA on the SG2: what the rounds of 2026-12-12 to 2026-12-21 taught

Status of 2026-12-21. Everything here was measured offline on one dataset (59 episodes, 8 held out), on a 24 GB GPU; nothing was tried
on the real robot. Early rounds had one seed per run; the SmolVLA rounds of 12-20/21 December have 3-4 seeds. A line says "measured",
"inferred" or "guess". Scripts and checkpoints live outside this repo (`ft/analysis`, `ft/sg2_v6`); the numbers are copied here so the
lesson survives.

## 0. In plain words (read this first)

- The data does contain the rule "the bottle is here, so the left hand goes there" (a straight line on the bottle position explains
  77% of the grasp pose). A model has to learn it from the camera, but it prefers to copy "where my arm is now" (the joint state).
- **The one thing that worked: hide the joint state in half of the training samples** (SmolVLA). Four seeds with hiding give a grasp error of
  0.057-0.062 rad; three seeds without hiding give 0.087-0.095. It did not help pi0.5.
- Things that did not help: bottle coordinates in the input, masking the image, an extra task "guess where the bottle is"
  (0.060, the same as hiding alone), unfreezing the vision part of pi0.5.
- More episodes help: 13 episodes are worse than guessing the average (0.13); 51 episodes give 0.060.
- Looking early, every model finds the bottle (100 frames before the grasp: 3-4 cm from the right place). The weak part is the last
  approach (49 frames before: 4 cm for hidden-state models, 6-7 cm without hiding; a line on the bottle gets 1.8 cm).
- The handover to the right hand is the operator's free choice in the data, so a model cannot "predict it better than the average" and
  no test can say it works; only a real-robot trial can.
- What is next: a real-robot trial; more demos per bottle position; making the last approach more precise (see 5).

## Ledger: read this before proposing an experiment

| idea | result | where |
|---|---|---|
| Show the policy only the table (head image outside the table painted grey) | tried, **no consistent gain**: do not propose again | section 2, 3.5 |
| Bottle coordinates in the state; auxiliary "guess the bottle" task | tried, no gain | section 3 |
| Unfreeze or LoRA the vision part | tried (pi0.5), no gain; full unfreeze does not fit 24 GB | section 2 |
| Hide the joint state in 50% of training samples | tried, **works** (SmolVLA); the standard recipe | section 3.4 |
| Merge older data of another style (v4 + v5) | tried, about the same | section 2 |
| MuJoCo co-training, flat look and 3D room | tried, no clear gain over real only | section 6 |
| Real share 29% / 50% / 80% / 100% | tried, no share clearly beats real only | section 6 |
| Sim bottle places outside the demos; sim/real task label; MMD feature alignment | tried offline, no gain (places outside the demos not measurable offline) | section 6 |
| 90% sim with 1000 episodes (and a 29% control) | tried, **no gain** offline (E5 4.7 / 5.2 cm, E6 4.5 / 5.2) | section 6 |
| Heavier sampling around grasp (x3) and handover (x2) | tried, 3 seeds, **no gain**: do not propose again | section 6 |
| Only the newest day's demos, with and without sim | tried, **much worse** (7.1 cm on the newest day): keep both days | section 6 |
| Auxiliary phase / next-gripper-event loss (StaKe); slow and recovery demos (STAIR) | not tried | section 7 |
| Why sim does not help (causal probes, 2 seeds, 14 held-out, offline, 2026-12-26) | sim images are not read like real ones (hand moves 8.5-13 cm on swap, mostly height); frozen vision does **not** lose the bottle (probes 3-3.7 cm at every stage); co-trained experts do not use what they have; a moved bottle is followed about half inside the demo places and a fifth outside, co-training no better | `ft/sg2_1223/dissect/causal` |
| Heavier sampling of the early approach (first 5 s) | **not trained: do not propose**: training error there (2.2-2.8 cm) is already below the demonstrator spread (3.5-5.7 cm), so it is not underfit; the first 2 s do not depend on the bottle | `ft/sg2_1223/dissect/causal` |
| Re-fit the sim camera mounts to close the real/sim gap | tried offline, **no camera fault found**: the re-fit did not shrink the real/sim hand difference (9-15 cm); suspected appearance (bottle, light, scene); next cheap test: swap appearance parts one at a time | `ft/sg2_1223/dissect/causal` |
| Demos that start off-course and correct towards the bottle (so the arm's own pose stops giving the goal away) | not tried; inferred next step from the probes | `ft/sg2_1223/dissect/causal` |
| Replace one part of the sim image with the real one (bottle, arm, background, colour) | tried: no single part removes more than a third of the real/sim hand difference; colour matching under 1 cm; next: all three together | `ft/sg2_1223/dissect/causal` |
| Old-data models scored on the 33 newest-day demos | 7.6-8.3 cm (3.6-4 on their own day); lift 5 cm lower explains part (ACT), the rest grows with distance to old bottle places | `ft/sg2_1223/old_on_new` |
| Where the grasp error comes from (occlusion, nearest demo, arm against bottle, table map; 14 held-out) | the policy does use the bottle (removing it moves the hand 8-12 cm, control 0.5); not better than looking up the nearest demo (4.0-5.8 cm against 2.9, pixel fit 1.6); worst cases reach short and high; own arm in real images no more than control; in sim the co-trained models follow the arm's heading near the grasp | `ft/sg2_1223/dissect/bottleneck` |
| Running many CPU probes beside training | **stops training** (RAM guard, 5 GB): one model process at a time, keep 15 GB free | `ft/sg2_1223/plan/logs/status.log` |
| Train the vision-to-language connector (rest of the VLM frozen) | tried, 2 seeds, **worse** (grasp 4.0 / 7.0 cm against 3.6 / 4.7 frozen, old / new day): do not propose again at this learning rate; a lower one is untried | `ft/sg2_1223/results.md` |
| LoRA on the vision tower, rank 16, real only | tried, 2 seeds, small gain (3.1 / 4.2 cm against 3.6 / 4.7), near the noise | `ft/sg2_1223/results.md` |
| LoRA on vision AND action expert (rank 64, base expert frozen) | tried, 2 seeds, **worse** (3.7 / 5.8 cm against 4.0 / 5.1 with the full expert): the expert needs full training | `ft/sg2_1223/results.md` |
| Vision LoRA rank 64 | tried, 2 seeds, **no gain** (4.0 / 5.1 cm): do not go larger on 78 demos | `ft/sg2_1223/results.md` |
| Vision LoRA rank 16 with sim co-training | tried, 2 seeds: 3.6 / 3.8 cm against 4.5 / 5.0 frozen; against real only with LoRA 3.1 / 4.2 (mixed): sim stops hurting, a gain is not shown | `ft/sg2_1223/results.md` |
| Train the SmolVLA action expert in fp32 | **not tried**: in our checkpoints 129 of 145 expert tensors are bf16 (checked 2026-12-27); a preprint reports bf16 losing small updates (<https://arxiv.org/abs/2610.31859>) | |
| Relative (delta) actions instead of absolute joints | not tried; the literature's best fit for new places (<https://arxiv.org/abs/2509.18644>) | |
| Corrections where the policy fails, against plain demos at the same places | not tried (<https://arxiv.org/abs/2605.10821>) | |
| Paste real parts into the sim image (bottle, arm, background) | one at a time: none removes more than a third; all together: stopped before a result, not measured | `ft/sg2_1223/dissect/causal` |
| fp32 expert, relative joint actions, a table strip held out (11 runs) | started 2026-12-27 19:00, no result yet | `ft/sg2_1223/plan/chain_fp32rel.sh` |
| Where position precision is lost (linear probe per vision layer) | best from block 5 to 11 (3.4 cm); the connector reads 0.7 cm worse on training episodes, inside noise on held-out | `ft/sg2_1223/dissect/layers` |
| Any checkpoint on the real robot, scored per stage | first runs 2026-12-28: 3 to 13 runs per model, **too few to rank the models** | section 11 |

## 1. What the data is

- 59 episodes of "bin the green bottle", 15 fps, cameras head (848x480) and wrist_l, wrist_r, 16-D state and action.
- **The LEFT arm grasps the bottle in all 59 episodes.** Both grippers open and close in every episode (range 0.7 to 1.0), so "the arm
  whose gripper moves most" is arbitrary; one analysis chose the right arm for 53 episodes and drew a false conclusion (see 4).
- The gripper closes (value high, about 1.0) around frame 121 of 375 (median); some episodes start with the gripper closed, so the grasp
  frame is the first RISING crossing of the middle value.
- Bottle positions in the head image: x 76-380 of 848, y 319-414 of 480 (a band in the lower left, found by green-blob detection on the
  first frame); nearest-neighbour median 10 px, about 1-2 demos per position. The owner recorded as many positions as the robot can reach.
- **The data has the rule "bottle here, so the arm goes there"** (measured): the left-arm grasp pose against the bottle position, straight
  line, R2 0.77 leave-one-out; error 0.045 rad against 0.101 for always predicting the mean pose; episodes with near bottles grasp alike
  (pose distance 0.25 rad) and far ones differ (0.64 rad).

## 2. Results (8 held-out episodes, grasp pose error of the left arm, radians)

The grasp-time probe asks the policy 49 frames before the grasp and compares step 49 of the chunk with the recorded grasp pose.
Reference: mean pose 0.101, straight line on the bottle 0.045, floor (recorded action against the recorded pose) 0.050.
"state" and "cams" = how much the predicted pose changes when the joint state, or the three cameras, of another episode are put in
(the recorded difference between the two grasp poses is 0.155).

| run | grasp error | state | cams |
|---|---|---|---|
| ACT (state in) | 0.070 | 0.038 | 0.162 |
| ACT without state | 0.074 | 0.000 | 0.168 |
| SmolVLA frozen VLM, step 2000 | 0.123 | 0.081 | 0.103 |
| SmolVLA + bottle coordinates in the state | 0.072 | 0.138 | 0.046 |
| SmolVLA + head image masked | 0.061 | 0.108 | 0.080 |
| **SmolVLA, state hidden 50% of the time (step 2000)** | **0.050** | **0.037** | **0.124** |
| pi0.5 v5 (frozen vision, step 5000) | 0.063 | 0.151 | 0.080 |
| pi0.5 v6 (LoRA on vision+language+expert, step 5000) | 0.076 | 0.126 | 0.078 |
| pi0.5 state hidden 50% (step 2000 / 3000) | 0.074 / 0.093 | 0.110 / 0.097 | 0.074 / 0.097 |

More SmolVLA rounds (grasp error at the fixed steps 2000 / 3000, same probe, measured):

| run | seeds | grasp error 2000 / 3000 | state swap | cams swap |
|---|---|---|---|---|
| hidden 50% | 4 | 0.050-0.069 / 0.057-0.062 | 0.036-0.038 | 0.108-0.124 |
| not hidden | 3 | 0.086-0.105 / 0.087-0.095 | 0.095-0.111 | 0.066-0.095 |
| hidden 25% / 75% / 100% | 1 each | 0.046 / 0.068 / 0.074 and 0.062 / 0.066 / 0.067 | 0.059 / 0.024 / 0.028 | 0.104-0.135 |
| hidden 50% + auxiliary task (guess the bottle x, y) | 3 | 0.059-0.074 / 0.057-0.064 | 0.032-0.036 | 0.110-0.125 |
| hidden 50%, 25% of the episodes (13) | 2 | 0.126-0.131 / 0.132-0.135 | 0.023-0.027 | 0.126-0.133 |
| hidden 50%, 50% / 75% of the episodes (26 / 38) | 1 each | 0.079 / 0.092 and 0.095 / 0.100 | 0.028-0.030 | 0.104-0.109 |
| hidden 50%, long run (8000 steps), at 3000 | 1 | 0.105 (cm ruler: 8.4 cm at lead 49; 4.7 cm at step 8000) | 0.03 | 0.12 |

- The hiding level: 25-50% is as good as it gets; 75-100% is not better. The difference between 25% and 50% is inside the noise.
- Against the recorded action instead of the recorded pose the order is the same (hidden 0.057-0.062, not hidden 0.075-0.085).
- Seeds: the SD of the hidden runs at 3000 is 0.002 and the gap to not hidden is 0.03; the long 8000-step run swings between checkpoints (0.057 to 0.105),
  so always fix the step before looking.

The centimetre ruler (`ft/analysis/probe_cm.py`; gripper position from the URDF forward kinematics, 8 draws per ask, 8 validation episodes):

| 49-100 frames before the grasp | bias of hidden / not hidden / ACT | baselines |
|---|---|---|
| lead 100 (7 episodes) | 3.1-3.4 / 3.7-3.8 / 3.4 cm | line on the joint state 15 cm, stay 15, line on the bottle 3.0, nearest demo 4.1 |
| lead 49 | 4.0-4.5 / 6.0-7.1 / 3.8 cm | line on state 4.9, stay 7.3, line on bottle 1.8, nearest demo 2.5 |

- At lead 100 every model, hidden or not, sits with the "knows where the bottle is" baseline (inferred: the head camera is what moves the
  prediction: head-image share 0.5 not hidden, 0.7 hidden, 0.85 ACT; state share 0.17-0.21 not hidden, 0.03-0.05 hidden).
- The handover (right hand, 10-20 frames before it closes): hidden 2.5-3.1 cm, line on the arm's own state 2.0-2.4, mean pose 4.8: not a
  gross failure; the event order "right closes, then left opens" holds for every model but also for the mean chunk, so it tells nothing.
- Sampling noise of SmolVLA: 1.1-1.9 cm between draws (ACT: none).

- eval loss, same family only: pi0.5 v5 best 0.0790 at 1500; v6 best 0.0831 at 2000 (0.0906 at 5000); SmolVLA best at 1500-2000 (the hidden-state run still falling at 3000).
- Peak GPU: pi0.5 v5 19.5 GB, v6 17.3 GB, ACT 9 GB, SmolVLA 8 GB. Not possible on 24 GB: pi0.5 full unfreeze at batch 16, 8 and 4 (22.9-23.9 GB),
  pi0.5 LoRA on all linear layers with a fully trained expert (peak 23.1-23.6 GB), SmolVLA with everything unfrozen (23.9 GB).
- Speed: ACT 20000 steps about 1.5 h; SmolVLA 3000 steps about 30 min; pi0.5 LoRA about 4.9 s/step (5000 steps need 6.7 h).

### Merged data (2026-12-22): SmolVLA hidden 50%, v4 + v5, step 8000, 2 seeds
- 149 episodes (98 of v4, 51 of v5 without the 8 held-out), one prompt "bin the bottle". Stills were only 18% (v4) and 12% (v5) of the
  frames, mostly short; trimming them cut 1.7% and 0.4%. v4 is longer because the arm moves more slowly (grasp at 13 s against 8 s).
- Grasp error on the 8 v5 held-out: 0.071 / 0.067 rad, against 0.057-0.062 for v5 only (average pose 0.101). Worse in joint space.
- Gripper position (cm ruler): at 49 frames before the grasp 3.9 / 3.8 against 4.0-4.1; handover 2.1-2.6 against 2.5-3.3; at 100 and 60
  frames 3.1-3.7 and 2.5-2.8 against 3.1-3.3 and 2.1-2.4. So about the same: more data of another style gave no clear gain.
- The state share of the swap test rose to 0.16-0.19 (head 0.48-0.49): v4 starts vary, so the state says something again.
- Steps 3000 and 5000 were not scored; the robot has not run it (alias `sg2-smolvla-all`, seed 2).

## 3. Lessons (what to do, what not to do)

1. **Measure at the right moment.** The first-frame "reach pose" test gave held-out skill near 0 for every model and led to the wrong claim
   "the data has no bottle information". The arm grasps around frame 121, so a 50-step chunk from frame 0 does not reach it. Use the
   grasp-time probe (`ft/analysis/probe_grasp.py`, `GRASP_AHEAD=49`).
2. **Check the premise of a test on the data first.** Before blaming a model, compute whether the recorded target depends on the input
   (`grasp_pose.py`: R2 0.77). A test whose target does not depend on the bottle cannot show that a model follows the bottle.
3. **Models differ in what they listen to** (measured with the swap test): ACT follows the cameras and ignores the joint state;
   pi0.5 and SmolVLA follow the joint state at least as much as the cameras (state 0.11-0.15 against cameras 0.05-0.10). Because the
   actions are absolute joint positions, some state use is normal; compare rows with each other, never with 0.
4. **Hiding the joint state during training (probability 0.5, replaced by the dataset mean) helped SmolVLA a lot** (0.123 to 0.050, state
   swap 0.081 to 0.037, bottle-shift follow 0.03 to 0.12-0.14) **and did not help pi0.5** (0.074 and 0.093 against 0.063 and 0.076), although
   pi0.5 did listen less to the state. One seed: the pi0.5 swing between steps 2000 and 3000 shows the noise.
5. **Bottle coordinates in the state, and masking the head image, did not help consistently** (ACT 0.074 and 0.084 against 0.070; pi0.5
   with coordinates 0.086 against 0.063; SmolVLA looked better only against an unusually bad baseline). Do not spend more GPU on them.
6. **Eval loss is a weak guide.** SmolVLA hidden-state loss kept falling to step 3000 while the grasp error was best at 2000; pi0.5 hidden-state loss
   fell to 0.0873 while the grasp error got worse (0.074 to 0.093). Use the loss to stop wasting GPU, choose the checkpoint by the grasp probe.
7. **Do not trust small gaps.** 8 validation episodes and one seed: a gap under about 0.01 rad (or under 0.2 in skill) is noise. Repeat with
   other seeds before building on a difference.
8. **LoRA on the vision tower did not help by itself** (v6 0.076 against v5 0.063 with the vision frozen); SmolVLA with a frozen VLM was the
   best once the state was hidden. Unfreezing the "eyes" is not the first thing to try.
9. **Do not run a probe on top of a training run** whose guard stops at 23.2 GB: a probe added about 10 GB and killed two smoke runs (lost 1 h).
   `run_object.sh` and `run_grasp.sh` now refuse above 14 GB used. Plan the order: train, then probe.
10. **Check which arm moves before analysing "the arm".** Ask the owner or read the data: "the arm with the larger gripper range" was wrong.
11. **Estimate time from a measured step time, not from memory.** pi0.5 LoRA at 4.9 s/step turned a planned 3 h into 5 h and the 5 h cap cut the
    hidden-state run at step 3200 of 5000 (the learning-rate schedule did not finish).
12. **Wrap, do not patch, the training library.** State hiding is a small wrapper (`train_statedrop.py`) that patches the dataset in the
    training process only (the training dataset is the only one with image transforms); it was tested on CPU (55% hidden in training, 0% in validation).

13. **Repeat before you believe.** Four seeds showed that hiding helps SmolVLA (non-overlapping ranges) and that one lucky checkpoint
    (0.050) overstated it; one long run also swung between checkpoints. Fix the step in advance and read ranges, not single numbers.
14. **Measure in centimetres of the hand, not in joint angles.** The same error in radians can be 1.6 cm or 3.9 cm at the gripper. Ask early
    (100 frames before) and late (49) to see where a model stops following the bottle.
15. **A criterion that a trivial answer also passes tells nothing** (the order "right closes, left opens" holds for the mean chunk too; a
    gain over the mean pose is easy at the grasp). Run every baseline through the same test.
16. **An extra learning task is not automatically a gain:** guessing the bottle position from the image left the grasp error at 0.060.
17. **The handover pose is the operator's free choice**: it follows neither the bottle (R2 0.02) nor the grasp pose (R2 -0.02), only the
    current arm state. Do not expect a model to beat the mean there; judge it on the robot.

## 4. Mistakes of this analysis (so they are not repeated)

- Said "the bottle moves in a narrow band, record more positions on the right and far side": the owner had already recorded the whole
  reachable range; the real limit is demos per position, not range.
- Said "the arm grasps with the same pose whatever the bottle position": the first run picked the right arm for 53 episodes; with the
  left arm the correlation is strong (Spearman 0.64).
- Said pi0.5 "hardly looks at the scene" from the head-image swap alone: swapping only the head image changes little for every model;
  swapping all three cameras (the wrist cameras matter most) or moving only the bottle gives the real picture.
- Claimed MolmoAct2 would not fit 24 GB: it is 5.44 B parameters stored as fp32 (21.8 GB on disk), about 11 GB in bf16.

## 5. What to do next

1. Done: the hiding level (25-50% is enough), four seeds (hiding helps SmolVLA), the auxiliary task (no gain), the learning curve (more
   episodes help), the centimetre ruler. Use hidden 50%, SmolVLA, fixed step 3000 as the standard recipe.
2. Try the real robot with SmolVLA hidden 50% and pi0.5 v5 (step 5000): 24 trials, 3 positions never seen (20 trials only separate gaps of
   about 30 points). Score every stage (grasp, handover, drop) separately; the hidden-state policy sees the real state at run time, so check
   that its motion is smooth (not measured). Needs the owner at the E-STOP and a vlaserve alias for the new checkpoint (not set up).
3. Make the last approach more precise (4 cm at 49 frames before, a line on the bottle gets 1.8 cm). Cheapest first: the `steps` option of
   `vla_bin` (run only the first N actions of each chunk, so the policy looks again sooner; merged, untested; first measure the jump at a
   chunk border offline: SmolVLA draws differ 1-2 cm, vla_bin has no blending); then more demos per bottle position (the learning curve
   says more episodes help; inside the reachable range the density is 1-2 per position).
4. Not now: more demos from varied start poses (the condition "not hidden copies the state at 100 frames" was not met); pi0.5 hiding levels;
   masks and coordinates; the auxiliary task.
5. On a machine with about 192 GB of GPU: `docs/powerful_machine_plan.md`.

## Not verified

- No real-robot trial of any checkpoint; pi0.5 has one seed per setting; the hiding levels other than 50% and the learning-curve levels
  50% and 75% have one seed each.
- The forward kinematics come from the URDF and are not checked against the real robot (the lift height is not in the state);
  the centimetre baselines differ a little from an independent calculation (line on the state at lead 100: 15 cm here, 9.9 cm there).
- The nearest train bottle is 9-19 px from each validation bottle, so the tests cannot show how a model handles a really unseen position.
- The bottle position comes from green-blob detection on the first head frame, and the head camera pose between episodes is unknown;
  edited images (bottle painted out or moved) look unnatural and only the head camera is edited.
- Reasons given for pi0.5 not benefiting (small LoRA change of the vision part, schedule cut short) are guesses.

## 6. Rounds of 2026-12-23 to 2026-12-25 (merged days and MuJoCo co-training)

Data: 78 real training episodes (51 of 12-18, 27 of 12-23), 14 held out (8 old day, 6 new day), prompt "bin the green bottle".
SmolVLA, frozen VLM, state hidden 50%, 8000 steps, 2 seeds. Scripts and all rows: `ft/sg2_1223` (`plan/`, `results.md`).
Measure: left-hand error in cm, asked 3.3 s (49 frames) before the grasp; offline only, gaps under about 0.5 cm are noise.

| run | old day | new day |
|---|---|---|
| real only | 3.6 | 4.7 |
| + 200 sim, flat look | 3.9 | 4.6 |
| + 200 sim, 3D room with the grasp 3.8 cm too high | 4.7 | 6.9 |
| E0: + 200 sim, 3D room fixed (29% real) | 4.5 | 5.0 |
| E1: 50% real / 80% real | 4.3 / 3.4 | 5.1 / 5.8 |
| E2: + sim bottle places outside the demos | 4.7 | 5.6 |
| E3: sim samples labelled in the task text | 4.4 | 5.5 |
| E4: MMD alignment of real and sim features | 4.5 | 5.1 |

ACT, real only, one seed: 4.0 / 4.0.

Later rounds (same measure, old / new day): E5 (1000 sim, 10% real) 4.7 / 5.2; E6 (1000 sim, 29% real) 4.5 / 5.2;
E7 (27 newest demos + sim) 18.5 / 7.1; E8 (27 newest demos only) 17.7 / 7.1; E9a (real only, grasp x3 and handover x2,
3 seeds) 4.1 / 4.9; E9b (E5 data, same weights, 3 seeds) 4.5 / 5.7.

Closed loop in the MuJoCo room scene (2026-12-26, seed 2, 50 episodes per cell; **favours sim-trained models and says
nothing about the real robot**; files in `ft/sg2_1223/sim_eval_1226`). Successes of 50, inside / outside the demos' bottle
places: real only 10 / 4, E9a 12 / 1, E0 24 / 9, E1-80 24 / 12, E2 19 / 25, E6 35 / 20. Among sim-trained models more sim
data (E6) is best inside, and sim places outside the demos (E2) is best outside. Many handover failures are the client
stopping the run on a right-arm "jump".

Lessons:
- **Measure the sim against the real poses before training on it.** The room look first lifted the hand to make the wrist picture
  match, and the policy learned that height. `dissect/pose_stats.py`: keep the grasp shift within 1 cm and the spread within 1 cm.
- **Copy every recording day of the real set** (lift, start pose, bottle places, approach pace), by its share (`config.json` "days").
- **Why the grasp is off** (`dissect/grasp_error`, real-only and 80%-real): training episodes 1.8 cm, held-out 3.6 / 4.7 cm, a
  quadratic fit on the bottle pixel 1.9 / 1.3 cm. Not sampling noise (1 draw against 8 draws: 3.79 / 3.63) and not underfitting.
  The reach is short, a little high and to the right. One far bottle is 15 cm off at 49 frames and 2-3 cm at the grasp.
  Inferred: the image has the position, the policy does not turn it into an accurate hand position at new places with 78 demos.

## 7. What the literature supports (read 2026-12-24/25; numbers are the papers', not reproduced)

Sim-to-real co-training (deep research, 5 main papers, none with two arms plus a frozen VLA):
- Co-training real + sim and sweeping the sampling share have the best evidence; good shares often lean to sim (50-99%), but too
  little real fails. More sim helps and then saturates. It helps less when real-only is already good.
  <https://arxiv.org/html/2503.22634v2> <https://arxiv.org/html/2503.24361v2> <https://arxiv.org/html/2602.12628v4>
- Camera alignment and a domain label: weak evidence. MMD / adversarial alignment alone: no reliable gain. 3DGS scenes and RL in
  sim: weak or costly. Controller lag, action alignment, residual policies: not checked.

Heavier weight on critical moments:
- STAIR (real, pi0.5, 90 trials): upweighting near gripper events 52 to 59% (p = 0.45); slow approach and recovery demos 68%.
  <https://arxiv.org/abs/2606.15587>
- SCRIM (learned criticality, real, 25 trials) 56 to 76-88%; distance-based weights in sim collapsed success. <https://arxiv.org/abs/2610.17709>
- StaKe (auxiliary phase and next-event losses, real, 4 tasks x 10 trials) 40 to 62%. <https://arxiv.org/abs/2606.26801>
- One seed proves nothing (<https://arxiv.org/abs/2612.03212>); weight at most about 3; do not weight in the sampler and the loss.
- A robot gain of 50 to 70% needs about 93 trials per policy to see.

## 8. What teams report in practice (deep research, 2026-12-27; mostly unreviewed preprints, sources not re-opened)

- Still frames at the start of demos can make a policy refuse to move (3/110 successes, 49/150 after cutting them). We already cut.
  <https://arxiv.org/html/2610.37170v1>
- Few demos favour pi0.5 (expert only trained), about 100 or more favour ACT (same source, one SO-101 task).
- A low-rank LoRA on the action expert failed there (4/110 against 130/200 for the full expert).
- 10 robot trials do not separate two policies (the same checkpoint differs by 2/10 between runs); use 25-30 per cell or more.
- LeRobot advice, not measured: fixed cameras, one grasp style, about 10 episodes per object place. <https://huggingface.co/docs/lerobot/il_robots>
- Two arms, three cameras: sim co-training helped some models and hurt others. <https://arxiv.org/html/2605.29710>
- No source on compositing real pixels into sim, or on choosing camera resolution.

## 9. Gates before training with sim

See the skill `vla-sim-data` (motion, image, trainable vision, coverage, share and steps, real robot). On 2026-12-27 the image
gate is not passed: swapping real for sim images moves the hand 8-14 cm.

## 10. pi0.5 against SmolVLA (counted from our checkpoints, 2026-12-27)

Parameters, millions: total 4143 / 450; action expert 691 / 98; vision 412 / 86; language and connector 3038 / 264.
- State hiding helped SmolVLA and hurt pi0.5 (one seed). Guess: pi0.5 writes the state into the prompt as numbers, so a mean state
  reads as a real but wrong pose instead of "no information"; hiding there would have to drop the numbers. Not tried.
- With a larger GPU: keep the whole expert trainable and add a low-rank (16) vision LoRA; do it only if the pi0.5 baseline on the
  merged data beats SmolVLA. Gradient checkpointing may already fit it in 24 GB (it took SmolVLA's vision LoRA from 23.8 to 9 GB);
  not measured.

## 11. First real-robot runs (2026-12-28)

Files: `ft/real_1228` (`labels.csv`). **The labels were assigned by an agent looking at the recorded images**, not by the owner
at the robot. "Full" = grasp, hand-over and bottle in the bin. Unclear runs (the operator took the bottle) are not counted.

| model (vlaserve alias `sg2-...`) | full / counted | unclear |
|---|---|---|
| top01-base (absolute, real only) | 2 / 2 | 1 |
| top02-rel (relative) | 10 / 13 | 0 |
| mix (`vla_bin_mix`) | 8 / 10 | 1 |
| act-1223 | 2 / 5 | 0 |
| top04-lora (vision LoRA) | 6 / 7 | 0 |
| top05-lora-sim | 3 / 4 | 0 |
| top08-sim1000 | 3 / 4 | 0 |
| top09-strip-rel | 5 / 5 | 0 |

- **n is small** (4 to 13 runs): no ranking follows, except that ACT's misses (3 of 5, all at the grasp) are worth a repeat.
- **The models were not run at matched bottle places**, and `steps` (20 to 40) and `smooth` (0.3 / 0.5) differ between runs.
- No model with both vision LoRA and relative actions existed, so that combination was not tried.
