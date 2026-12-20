# VLA on the SG2: what the rounds of 2026-12-12 to 2026-12-20 taught

Status of 2026-12-20. Everything here was measured offline on one dataset (59 episodes, 8 held out) with one random seed per run, on a
24 GB GPU; nothing was tried on the real robot. A line says "measured", "inferred" or "guess". Scripts and checkpoints live outside this
repo (`ft/analysis`, `ft/sg2_v6`); the numbers are copied here so the lesson survives.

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

- eval loss, same family only: pi0.5 v5 best 0.0790 at 1500; v6 best 0.0831 at 2000 (0.0906 at 5000); SmolVLA best at 1500-2000 (the hidden-state run still falling at 3000).
- Peak GPU: pi0.5 v5 19.5 GB, v6 17.3 GB, ACT 9 GB, SmolVLA 8 GB. Not possible on 24 GB: pi0.5 full unfreeze at batch 16, 8 and 4 (22.9-23.9 GB),
  pi0.5 LoRA on all linear layers with a fully trained expert (peak 23.1-23.6 GB), SmolVLA with everything unfrozen (23.9 GB).
- Speed: ACT 20000 steps about 1.5 h; SmolVLA 3000 steps about 30 min; pi0.5 LoRA about 4.9 s/step (5000 steps need 6.7 h).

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

## 4. Mistakes of this analysis (so they are not repeated)

- Said "the bottle moves in a narrow band, record more positions on the right and far side": the owner had already recorded the whole
  reachable range; the real limit is demos per position, not range.
- Said "the arm grasps with the same pose whatever the bottle position": the first run picked the right arm for 53 episodes; with the
  left arm the correlation is strong (Spearman 0.64).
- Said pi0.5 "hardly looks at the scene" from the head-image swap alone: swapping only the head image changes little for every model;
  swapping all three cameras (the wrist cameras matter most) or moving only the bottle gives the real picture.
- Claimed MolmoAct2 would not fit 24 GB: it is 5.44 B parameters stored as fp32 (21.8 GB on disk), about 11 GB in bf16.

## 5. What to do next

1. Find the best hiding level for SmolVLA (25, 75 and 100 percent are queued; 50 percent is done) and look at the whole curve with early stopping.
2. Try the real robot with the two checkpoints that predict the grasp best and differ most: pi0.5 v5 (step 5000) and the SmolVLA with hidden
   state; 24 trials, 3 positions never seen (20 trials only separate gaps of about 30 points). A hidden-state policy sees the real state at run
   time; check that its motion is still smooth (not measured).
3. If more data is wanted: more demos per position inside the reachable range (the rule is there; the density is low).
4. On a machine with about 192 GB of GPU: `docs/powerful_machine_plan.md`.

## Not verified

- No real-robot trial of any checkpoint; no seed repeats; the hiding probability was tried at 0.5 only (levels are queued).
- The bottle position comes from green-blob detection on the first head frame, and the head camera pose between episodes is unknown;
  edited images (bottle painted out or moved) look unnatural and only the head camera is edited.
- Reasons given for pi0.5 not benefiting (small LoRA change of the vision part, schedule cut short) are guesses.
