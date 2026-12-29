# Training and fine-tuning

**Level: Understand.**

**In one sentence:** you start from a model that already knows a lot, change a small part of it with your demos, and judge it by more than the loss.

Commands, configs and queues are in the [Pipeline](../50-train/pipeline.md). Read [Inside SmolVLA](smolvla.md) first.

## The everyday picture

You hire a good cook who has never seen your kitchen. You do not teach them cooking from zero.
You show them where your pans are and how you like the omelette. That is **fine-tuning**.

| Approach | Start | Data needed |
|---|---|---|
| training from scratch | random numbers | very much |
| fine-tuning | a pretrained model | little |

Here the start is `lerobot/smolvla_base`, and the data is about 80 demos.

## What training does, step by step

Training is a loop. Each turn is one **step**.

| Part of a step | Meaning |
|---|---|
| take a batch | a few random moments from the demos (16 here) |
| forward pass | the model predicts; compare with the demo: the **loss** |
| backward pass | compute, for each trainable number, which way lowers the loss: the **gradient** |
| update | move each number a tiny bit that way |

```text
new_weight = old_weight - learning_rate * gradient
```

| Symbol | Meaning |
|---|---|
| `learning_rate` | how big a step to take; too big breaks the model, too small learns nothing |
| `gradient` | the direction in which the loss grows, so we go the opposite way |

Real optimizers (here AdamW) are smarter, but the idea is this one line.

## The recipe used here

| Setting | Value | In plain words |
|---|---|---|
| steps | 8000 | about 1 hour on one 24 GB GPU for SmolVLA |
| batch size | 16 | moments per step |
| learning rate | 2.5e-5 at the peak | very gentle, to keep what the model knows |
| warm-up | 1000 steps | start even gentler, then rise |
| decay | cosine | slowly get gentler again |
| chunk | 50 | actions predicted per sample |
| state hidden | 50 % | see [Imitation learning](imitation.md) |
| image changes | brightness, contrast, colour, sharpness | so light matters less; no rotation or shift |

The run file that was committed (read, not run here):

```json linenums="129" title="experiments/sg2_1223/smolvla_1223_s1.json, lines 129-142 (run name, seed, batch, steps)"
--8<-- "experiments/sg2_1223/smolvla_1223_s1.json:129:142"
```

```json linenums="148" title="experiments/sg2_1223/smolvla_1223_s1.json, lines 148-165 (optimizer and schedule)"
--8<-- "experiments/sg2_1223/smolvla_1223_s1.json:148:165"
```

A **seed** fixes the random choices. The same data with another seed gives a somewhat different model.

## Frozen and trained parts

Changing all 450 million numbers with 80 demos would need much memory and could damage what the model knows.
So most of it is **frozen**.

| Part | Base recipe |
|---|---|
| vision encoder | frozen |
| language layers and connector | frozen |
| state projection, action projections, action expert | trained |

About 98 million numbers are in the trained expert.

| What was tried | Result here (offline) |
|---|---|
| unfreeze everything | does not fit 24 GB |
| train the connector too | worse (2 seeds) |
| small add-on on the vision part (LoRA, rank 16) | small gain, near the noise |
| the same on the action expert, with its base frozen | worse: the expert needs full training |

## LoRA: small add-ons beside big layers

A layer multiplies its input by a big table `W`. **LoRA** keeps `W` frozen and adds two small tables beside it
([Hu et al., 2021](https://arxiv.org/abs/2106.09685)).

![The input goes through the frozen table and through two small trained tables; the results are added](img/learn-c-lora.svg)

```text
output = W x + up(down(x))
```

| Symbol | Meaning |
|---|---|
| `W` | the frozen table of the layer |
| `down` | squeezes the input to `r` numbers |
| `up` | expands them back to the output size |
| `r` | the **rank**: how small the middle is (16 here) |

For a 768 x 768 layer: `W` has 589,824 numbers, the two small tables with `r = 16` have 24,576, about 4 %.

`up` starts at zero, so at the first step the model behaves exactly like the original.

```python linenums="15" title="experiments/sg2_1223/plan/lora.py, lines 15-23 (one adapter)"
--8<-- "experiments/sg2_1223/plan/lora.py:15:23"
```

In this project the vision LoRA has 48 adapted layers and 1,179,648 numbers.

!!! warning "A loader can drop the add-on without any error"
    A program that does not build the adapters ignores their numbers and runs the base model.
    Merge the adapter into `W` before serving, or load with the adapter code. See [Model changes](../50-train/model-changes.md).

## Memory

A GPU holds the model, the gradients and the intermediate results.

| Lever | Saves | Costs |
|---|---|---|
| freeze parts | gradients of those parts | those parts cannot learn |
| smaller batch | intermediate results | noisier steps |
| gradient checkpointing | intermediate results | recompute, so slower |
| 16-bit numbers (`bfloat16`) | half the memory | very small updates can vanish |
| LoRA | gradients of the big table | limited change |

Measured here: SmolVLA about 8 GB, ACT about 9 GB, pi0.5 LoRA about 17 to 20 GB.

## What the loss tells, and what it does not

The **loss** is the number training pushes down. It is an average over all moments and all joints.

| The loss can tell you | The loss cannot tell you |
|---|---|
| training runs and learns something | whether the hand reaches the bottle |
| the run went wrong (loss grows or is NaN) | which of two good checkpoints is better on the robot |
| the model starts to memorise (held-out loss rises) | whether the model looks at the camera |

Most moments of a demo are easy motion through the air. The grasp is a short, hard part.
A model can get a better average and still be worse exactly where it matters.

Two findings from this project:

| Run | What happened |
|---|---|
| SmolVLA, state hidden | loss still fell at step 3000, but the grasp error was best at 2000 |
| pi0.5, state hidden | loss fell to 0.0873 while the grasp error got worse (0.074 to 0.093) |

Also note: a flow-matching loss includes random noise and random times. A single logged value jumps around.

## A ladder of measurements

![Training loss, then held-out loss, then hand error in cm, then robot trials](img/learn-c-judge.svg)

| Level | Question | Cost |
|---|---|---|
| training loss | is it running? | free |
| held-out loss | is it memorising? | cheap |
| hand error in cm at hard moments | does it reach the right place? | minutes, offline |
| robot trials | does it do the task? | hours, needs a person at the E-stop |

**Hand error in cm** works like this: ask the policy at a fixed moment before the grasp, convert its joints to a hand
position with [kinematics](kinematics.md), and compare with the demo. See [Diagnosis](../50-train/diagnosis.md).

## How big is a real difference?

Two runs that differ only in the seed give different numbers. A gain smaller than that is not a gain.

| Rule used here | |
|---|---|
| gaps under about 0.5 cm | noise |
| 1 seed | a hint only |
| checkpoint | fix the step **before** looking at results |
| one long run | swung between 0.057 and 0.105 rad from checkpoint to checkpoint |
| robot trials | 10 trials do not separate two policies (a finding reported by others, not measured here) |

Always compare with simple **baselines**: "always go to the average pose", or "copy the nearest demo".
If your model does not beat them, it has not learned what you hoped.

## One change at a time

| Step | Why |
|---|---|
| write down the question and the expected result | so you cannot fool yourself later |
| change exactly one thing | otherwise you do not know what helped |
| same held-out episodes, same measure | comparable numbers |
| record failures too | nobody tries them again |

This project keeps a ledger of tried ideas: [Lessons](../50-train/lessons.md). Read it before a new experiment.

## Common mistakes

| Mistake | What happens | Do instead |
|---|---|---|
| choosing the checkpoint with the lowest training loss | a memorised model | use held-out measures |
| choosing the checkpoint on the same held-out set you report | the number is too good | fix the step in advance |
| training longer "to be safe" | memorising, worse on new places | watch the held-out measure |
| no smoke test | an hour lost on a wrong path | run 20 steps first |
| running a probe on a full GPU during training | the training dies | one after the other |
| comparing losses of different model families | the losses mean different things | compare hand error |

## Try it: the average can lie

Pure Python. Two fake policies, errors over 50 future steps; the last 10 are the grasp. Run `python3 loss.py`.

```python
"""Two fake policies: the one with the lower average loss misses the grasp."""


def mse(errors):
    return sum(e * e for e in errors) / len(errors)


# error (rad) at each of 50 future steps; step 40-49 is the grasp
a = [0.02] * 40 + [0.10] * 10  # very good in free air, poor at the grasp
b = [0.06] * 40 + [0.03] * 10  # mediocre in free air, good at the grasp

for name, errors in (('A', a), ('B', b)):
    print('%s: loss %.4f   error at the grasp %.3f rad' % (name, mse(errors), sum(errors[40:]) / 10))

full, rank = 768 * 768, 16
print('LoRA on one 768x768 layer: %d numbers instead of %d (%.1f%%)' % (2 * 768 * rank, full, 100 * 2 * 768 * rank / full))
```

Output of this exact script:

```text
A: loss 0.0023   error at the grasp 0.100 rad
B: loss 0.0031   error at the grasp 0.030 rad
LoRA on one 768x768 layer: 24576 numbers instead of 589824 (4.2%)
```

A has the lower loss and would be picked by it. B is the one that grasps.

## Next

[Running it on the real robot](on-robot.md)
