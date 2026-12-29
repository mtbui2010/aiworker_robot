# 10. Classic policies and VLAs

**Level: Understand.**

**In one sentence:** eight older ideas (behaviour cloning to OpenVLA) explain almost every robot model you meet today.

![How the classic ideas follow each other](img/learn-d-classic-line.svg)

*A reading order of ideas, simplified. It is not a citation graph.*

## The words first

A **policy** is the program that looks at the robot's sensors and says what to do next. Think of a driving
instructor who only ever says "steer a bit left now". Here the instructor is a neural network.

| Word | Plain meaning |
|---|---|
| Observation | what the policy sees now: camera images, joint angles, maybe a text |
| Action | the command it returns: joint angles, hand pose, gripper |
| Demonstration | one recording of a person doing the task with the robot |
| Behaviour cloning | train the policy to output what the person did |
| VLA | vision-language-action model: images and a sentence in, actions out |
| Action chunk | many future actions predicted in one go |
| Open weights | you can download the trained network |

Read [Imitation learning](imitation.md) first if "behaviour cloning" is new.

## Three ways to write an action

Most differences between models are in the last step: how the network writes down the action.

![Three ways to write an action](img/learn-d-actions.svg)

| Style | Picture it as | Good | Bad |
|---|---|---|---|
| Plain numbers (regression) | "turn to 31.4 degrees" | simple, fast | averages two different good ways |
| Tokens (words) | "say bin number 168" | a language model can do it | coarse or slow for fast control |
| Diffusion / flow | "start with noise, clean it up" | keeps several good ways | several network passes per chunk |

**Averaging is the classic trap.** Half your demos pass a cup on the left, half on the right.
A network that minimises squared error learns "go through the middle", into the cup.

## Behaviour cloning: ALVINN and DAgger

**Idea.** Show the machine what a person did, and train it to do the same.

**ALVINN** (conference 1988) was a small three-layer network that learned to follow a road.
Camera and laser range data went in, a steering direction came out
([Pomerleau, NIPS paper](https://proceedings.neurips.cc/paper/1988/hash/812b4ba287f5ee0bc9d43bbf5bbe87fb-Abstract.html)).

**The weak point** is drift. A small error puts the robot in a place no demonstration showed.
There it errs more, and so on. The errors pile up.

**DAgger** ([Ross, Gordon, Bagnell, submitted 2 Nov 2010, AISTATS 2011](https://arxiv.org/abs/1011.0686)) attacks this.
Let the policy drive, ask the expert what they would have done in those places, add that data, train again.

| | Behaviour cloning | DAgger |
|---|---|---|
| Data | demonstrations only | plus corrections where the policy goes |
| Expert needed | once | during every round |
| Action form | plain numbers | plain numbers |
| Pick it when | a first baseline | you can correct the robot safely |

## ACT (April 2023)

**Idea.** Predict a whole chunk of future joint targets, not one step. The policy then makes fewer decisions,
so there are fewer chances to drift.

![ACT from images to smoothed commands](img/learn-d-act.svg)

| Question | ACT, from [the paper](https://arxiv.org/abs/2304.13705) (23 Apr 2023) |
|---|---|
| In | 4 camera images (480 x 640) and 14 joint positions of two arms |
| Out | a chunk of k absolute joint targets, size k x 14 |
| Action form | plain numbers, trained with L1 loss (average absolute error) |
| Trick 1 | a CVAE: a training-only encoder gives a "style" value `z`, so human variation is not averaged away |
| Trick 2 | temporal ensembling: ask again every step and average the overlapping chunks |
| Size and speed | about 80 million parameters; about 5 hours training and 0.01 s per call on an RTX 2080 Ti |
| Claim | 80 to 90 % success on 6 hard tasks from about 10 minutes of demos (authors' tests) |
| Open | [code, MIT](https://github.com/tonyzhaozh/act); you train your own weights |
| No text input | one model per task |

**Pick it when** you have one task, tens of demos and a small GPU. It is the cheapest serious baseline.

In this repo, ACT is trained with a chunk of 50 steps:

```json linenums="87" title="experiments/sg2_1223/act_1223_s2.json, lines 87-93 (ACT policy settings)"
--8<-- "experiments/sg2_1223/act_1223_s2.json:87:93"
```

`chunk_size` is how many steps are predicted. `n_action_steps` is how many are executed before asking again.

## Diffusion Policy (March 2023)

**Idea.** Start with a random chunk of actions. Let the network remove the noise step by step,
guided by the camera images. Different noise can end on different, equally good paths.

| Question | Diffusion Policy, from [the paper](https://arxiv.org/abs/2303.04137) (7 Mar 2023) |
|---|---|
| In | the last few observations (images, robot state) |
| Out | a predicted chunk; only the first part is executed, then it replans |
| Action form | continuous numbers, denoised (diffusion) |
| Executed part | 8 steps worked best for most tasks the authors tried |
| Speed | 0.1 s per chunk with 10 denoising steps on an RTX 3080 (authors) |
| Claim | 46.9 % average improvement over earlier methods on 12 tasks (authors' tests) |
| Open | [code and checkpoints, MIT](https://github.com/real-stanford/diffusion_policy) |

The paper also found position commands work better than velocity commands for this method.

**Pick it when** one task can be done in several different ways and ACT gives hesitant, "middle" motions.

## RT-1 (December 2022)

**Idea.** Treat robot control like language: a large Transformer, a lot of real data, actions as tokens.

| Question | RT-1, from [the paper](https://arxiv.org/abs/2212.06817) (13 Dec 2022) |
|---|---|
| In | 6 recent camera images and a text instruction |
| Out | 11 values: arm (7), base (3), mode switch (1) |
| Action form | each value cut into 256 bins; the bin number is the token |
| Rate | 3 Hz |
| Data | about 130,000 episodes, over 700 instructions, 13 robots, 17 months |
| Claim | 97 % success on seen tasks, 76 % on unseen (authors' tests) |
| Open | [code and 3 checkpoints, Apache-2.0](https://github.com/google-research/robotics_transformer); repository archived April 2025 |

**Pick it** today only to study it. Its lesson lasts: much varied data beats clever tricks.

## RT-2 (July 2023)

**Idea.** Take a model that already learned from the web (a vision-language model) and teach it to
answer with actions. It already knows what a "can" or a "rock" is.

| Question | RT-2, from [the paper](https://arxiv.org/abs/2307.15818) (28 Jul 2023) |
|---|---|
| In | camera image and instruction |
| Out | actions written as text tokens (256 bins per value) |
| Base | PaLI-X (5 or 55 billion parameters) or PaLM-E (12 billion) |
| Training | robot data and web questions mixed together ("co-fine-tuning") |
| Speed | the 55B model ran at about 1 to 3 Hz |
| Claim | about twice RT-1 on unseen objects and places (authors, about 6,000 trials) |
| Limit | no new motions beyond those in the robot data (authors) |
| Open | no official weights found |

This paper gave the name **VLA**. You cannot run it. **Pick it** as the reference for what a VLA is.

## Open X-Embodiment and RT-X (October 2023)

**Idea.** One lab's data is small. Pool the data of many labs and many robot bodies into one format.

| Question | Answer, from [the paper](https://arxiv.org/abs/2310.08864) (13 Oct 2023) |
|---|---|
| Data | over 1 million real trajectories, 22 robot types, 527 skills |
| Models | RT-1-X and RT-2-X: RT-1 and RT-2 trained on the pooled data |
| Claim | RT-1-X 50 % higher mean success than the labs' own methods on small datasets |
| Also reported | on large datasets RT-1-X did not beat RT-1 |
| Claim | RT-2-X reached about 3 times RT-2 on skills seen only in other robots' data |
| Open | [code Apache-2.0, data CC BY 4.0](https://github.com/google-deepmind/open_x_embodiment); RT-1-X checkpoints are described there |

**Pick it** as pretraining data. Each included dataset has its own citation list; read its terms.

## Octo (May 2024)

**Idea.** A small, open, general policy that you fine-tune to your robot.

| Question | Octo, from [the paper](https://arxiv.org/abs/2405.12213) (20 May 2024) and [project page](https://octo-models.github.io/) |
|---|---|
| In | camera images, robot state, and a sentence or a goal picture |
| Out | a chunk of actions |
| Action form | a diffusion head on a Transformer |
| Size | Octo-Small 27M and Octo-Base 93M parameters |
| Data | about 800,000 episodes from Open X-Embodiment |
| Open | [code MIT, weights on Hugging Face](https://github.com/octo-models/octo); weight licence: check the model page |
| Hardware | about 13 to 17 predictions per second on an RTX 4090 (authors); memory need not reported |

**Pick it** to see how one policy takes new cameras and action spaces. Newer models are stronger.

## OpenVLA (June 2024) and OFT (February 2025)

**Idea.** An open VLA of the RT-2 kind that anybody can download and fine-tune.

| Question | OpenVLA, from [the paper](https://arxiv.org/abs/2406.09246) (13 Jun 2024) and [repository](https://github.com/openvla/openvla) |
|---|---|
| In | a camera image and an instruction |
| Out | 7 values for one arm and gripper |
| Action form | 256 bins per value, as tokens |
| Size and data | 7 billion parameters, about 970,000 demonstrations |
| Claim | 16.5 % higher success than the closed RT-2-X over 29 tasks (authors) |
| Open | code MIT; weights come from Llama 2 and follow its community licence |
| Hardware | LoRA fine-tuning about 72 GB at batch 16, about 27 GB with small batches |

**OFT** ([27 Feb 2025](https://arxiv.org/abs/2502.19645)) is a better fine-tuning recipe: continuous actions, chunks,
all outputs at once. The authors report LIBERO (a simulation test) rising from 76.5 % to 97.1 %.

**Pick it** to compare against published work. For two arms and fast control, use newer flow models.

## All classics side by side

| Model | Date | Text input | Action form | Weights | Smallest hardware reported |
|---|---|---|---|---|---|
| ACT | 2023-04 | no | numbers, chunk | train your own | one 11 GB GPU |
| Diffusion Policy | 2023-03 | no | diffusion, chunk | example checkpoints | RTX 3080 |
| RT-1 | 2022-12 | yes | 256 bins | yes | not reported |
| RT-2 | 2023-07 | yes | 256 bins as text | not found | cloud-size model |
| RT-X | 2023-10 | yes | as RT-1 / RT-2 | RT-1-X described | not reported |
| Octo | 2024-05 | yes | diffusion, chunk | yes | RTX 4090 used |
| OpenVLA | 2024-06 | yes | 256 bins | yes | about 27 GB for LoRA |

| Your situation | Start with | Why |
|---|---|---|
| one task, few demos, small GPU | ACT | cheap, fast, strong baseline |
| one task, several ways to do it | Diffusion Policy | keeps the modes apart |
| many tasks, told by a sentence | a current VLA, see [page 11](recent-models.md) | classics are behind |
| reading papers | RT-1, RT-2, OXE | they set the vocabulary |

These are starting points, not proof. Only trials on your robot decide.

## What this repo does with a chunk

Whatever model makes the chunk, the robot code must still limit each step.
Here a target is cut to a speed limit, and a target that is too far stops the run.

```python linenums="117" title="aiworker_robot/skills/vla_bin.py, lines 117-136 (limit_action)"
--8<-- "aiworker_robot/skills/vla_bin.py:117:136"
```

See [Safety](safety.md) and [Running it on the real robot](on-robot.md).

## Common mistakes

| Mistake | Why it hurts | Do instead |
|---|---|---|
| "Bigger model is always better" | on few demos a small policy can match or beat it | run ACT first |
| Comparing success rates across papers | different robots, tasks, trial counts | compare only in one setup |
| Reading "open" as "free to use" | code and weights can have different licences | check both |
| Mixing absolute and delta actions | the arm jumps or barely moves | read the action definition of the data |
| Ignoring speed | a 3 Hz model cannot do fast contact | check the control rate |
| Trusting training loss | it does not say the robot succeeds | test on the robot or a simulator |

## Try it

Pure Python, no robot. Save this as `actions.py` in an empty folder and run `python3 actions.py`.

```python
import math

# Half of the demos pass an obstacle on the left (-1), half on the right (+1).
demos = [-1.0] * 50 + [+1.0] * 50
print("mean of the demos: %.2f" % (sum(demos) / len(demos)))

# RT-1 style: cut [-1, 1] into 256 bins and keep the bin number.
x = 0.3137
b = int((x + 1.0) / 2.0 * 256)
print("value %.4f -> token %d -> value %.4f" % (x, b, -1.0 + (b + 0.5) * 2.0 / 256))

# Compression idea of FAST (page 11): a smooth chunk, cosine transform, round.
N = 50
chunk = [0.8 * (3 * (t / (N - 1)) ** 2 - 2 * (t / (N - 1)) ** 3) for t in range(N)]

def scale(k):
    return math.sqrt((1 if k == 0 else 2) / N)

def wave(t, k):
    return math.cos(math.pi * (t + 0.5) * k / N)

quant = [round(50 * scale(k) * sum(chunk[t] * wave(t, k) for t in range(N))) for k in range(N)]
back = [sum(scale(k) * quant[k] / 50 * wave(t, k) for k in range(N)) for t in range(N)]
print("non-zero coefficients: %d of %d" % (sum(q != 0 for q in quant), N))
print("largest error after rebuilding: %.4f rad" % max(abs(a - c) for a, c in zip(chunk, back)))
```

| Output line | What it shows |
|---|---|
| `mean of the demos: 0.00` | the average goes straight into the obstacle |
| `value 0.3137 -> token 168 -> value 0.3164` | binning loses a little precision |
| `non-zero coefficients: 3 of 50` | a smooth motion needs only a few numbers |
| `largest error after rebuilding: 0.0050 rad` | and almost nothing is lost |

The output above comes from running this code. Then change `256` to `16` in both places and watch the error grow.

## Sources and status

All links above were opened on 2026-12-29. Success numbers are the authors' own; none was independently checked.
Nothing here was run on a robot.

**Next:** [11. The newest VLAs](recent-models.md)
