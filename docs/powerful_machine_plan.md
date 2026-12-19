# Plan for a larger GPU machine (about 192 GB)

Status: proposal written 2026-12-19 from runs on a 24 GB GPU. Nothing here has run on a larger machine. The training scripts, configs
and probes named below live on the training machine (`/media/cwroh-b/ws/ft`), not in this repo.

## What the 24 GB machine showed (sg2_bin_v5_green: 59 episodes, 51 train and 8 validation, prompt "bin the green bottle")

| model | level | peak GPU | lowest eval loss (step) | head-image swap effect (rad) | action error vs recorded (rad) |
|---|---|---|---|---|---|
| pi0.5 v5 | vision and language frozen, expert trained | 19.5 GB | 0.0790 (1500) | 0.013 / 0.017 (steps 1500 / 5000) | 0.077 / 0.068 |
| pi0.5 v6 | LoRA r=16 on q and v of vision, language, expert | 17.3 GB | 0.0831 (2000) | 0.019 / 0.026 (steps 2000 / 5000) | 0.074 / 0.071 |
| pi0.5 v7 | everything unfrozen | out of memory at batch 16, 8 and 4 | - | - | - |
| ACT | from scratch | 9 GB | not comparable (other loss) | 0.071 / 0.070 | 0.076 / 0.074 |
| SmolVLA | vision frozen, expert trained | 8.5 GB | 0.2536 (2000), rises to 0.34 | 0.027 / 0.030 | 0.078 / 0.071 |

Swap effect = mean absolute change (radians) of the 50-step action chunk when the head camera image is replaced by the image of
another validation episode, same noise seed. 0 means the policy ignores the scene. It is an indirect measure: bottle and box change
together, 8 validation episodes, one seed, no robot trials.

Calibrated probe (same 24 episode-moments, same noise seed; mean absolute change of the action chunk in radians). The true
difference between the recorded actions of the two episodes is 0.145; it includes the different arm poses, so an ideal policy would
change less than that when only the images are swapped. Compare the rows with each other, not with 0.145 as a target.

| checkpoint | head image only | all 3 cameras | joint state only |
|---|---|---|---|
| pi0.5 v5, step 1500 / 5000 | 0.013 / 0.017 | 0.062 / 0.065 | 0.079 / 0.084 |
| pi0.5 v6 LoRA, step 2000 / 5000 | 0.019 / 0.026 | 0.076 / 0.085 | 0.072 / 0.076 |
| ACT, step 20000 | 0.070 | 0.108 | 0.029 |
| SmolVLA, step 2000 / 8000 | 0.027 / 0.030 | 0.049 / 0.053 | 0.077 / 0.079 |

Reading: ACT follows the cameras most and the joint state least; the pi0.5 and SmolVLA runs change at least as much when only the
state is swapped as when all cameras are swapped, so they lean on the joint state (consistent with the state-shortcut idea, not proof).
Among the pi0.5 runs the LoRA run follows the cameras more than the frozen one. The head camera alone matters little for every
model; the wrist cameras carry most of the image effect.

Data facts: the bottle sits in a narrow band of the head image (x 76 to 380 of 848, y 319 to 414 of 480, lower left; the median
distance to the nearest other bottle is 10 px), so each position has only one or two demos; the box position varies more.
No bottle was recorded on the right or far side of the table.

## Why a larger machine is not the first fix

- The three most likely causes of "the policy replays a path" are data spread, the joint-state shortcut and long open-loop chunks
  (50 steps at 15 fps = 3.3 s), not the fine-tuning level (a literature review of 2026-12-19; the numbers are from simulation or
  other robots, not measured here). A bigger GPU does not fix the data.
- Record first: the bottle on a grid of about 12 positions, 6 to 10 demos each, three positions kept for test only, robot close to
  the table, one motor configuration.

## Runs worth doing on about 192 GB

All runs: same dataset and the same 8 validation episodes, image augmentation on (rotation and shift off, the bottle position must
stay readable), save every 500 steps, pick the checkpoint by the probe and the robot, not by eval loss alone.

| run | why | memory (estimate, not measured) |
|---|---|---|
| pi0.5 full fine-tuning | openpi states more than 70 GB for full fine-tuning; it did not fit 24 GB | weights, gradients and Adam about 30 GB plus activations |
| MolmoAct2 full fine-tuning (5.44 B parameters, stored fp32) | the author reports it beating pi0.5 at new object positions (CLAIMED, 20 trials per cell) | about 16 bytes per parameter, near 90 GB, plus activations |
| pi0.5 LoRA on all linear layers plus fully trained expert, large batch | the middle level; compare with full | below full |
| SmolVLA full, several seeds | cheap noise estimate for every comparison | small |
| GR00T N1.7 (optional) | needs 40 GB or more; reported behind pi0.5 on two real-robot tables | about 40 GB |

Seeds: at least 2 per level, otherwise a 0.003 difference of eval loss cannot be told from noise.

## Checks

- Probe (calibrated) per checkpoint: noise floor, all cameras swapped, only the state swapped, and the true action difference of the
  two episodes; a policy that follows the scene shows a swap effect near the true difference.
- Real robot: 20 trials per arm only separates large gaps (20 percent against 70 percent needs about 14 per arm; 40 against 70 percent
  needs about 42 per arm). Use positions on a grid and keep three positions never seen in training.
- Stop a run early when, at a quarter of the steps, its scene response is below the baseline's.

## Not verified

- No run on a larger machine; memory numbers are estimates; the loader code for MolmoAct2 and pi0.5 on other GPU vendors is untested.
- The evidence on freezing, LoRA and full fine-tuning with tens of demos is mixed and mostly from simulation or other robots.
- eval loss is a weak guide: on other robots hold-out loss rose while the policy improved.
