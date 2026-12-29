# Inside SmolVLA: from pictures and words to joint motion

**Level: Understand.**

**In one sentence:** SmolVLA reads three pictures, a sentence and 16 joint angles, then turns random noise into the next 50 actions.

SmolVLA is the model this project mostly uses. It is a small **VLA** (vision-language-action model) from Hugging Face.
The facts below come from the [paper](https://arxiv.org/abs/2506.01844) and from the LeRobot 0.6.1 source
(`lerobot/policies/smolvla/`). For other models see [Classic](classic-models.md) and [Newest VLAs](recent-models.md).

## The big picture: a reader and a hand

Picture two people working together.

| Person | Job | In SmolVLA |
|---|---|---|
| the reader | looks at the scene, reads the order, understands | the **VLM** (vision-language model) |
| the hand | turns that understanding into motion | the **action expert** |

![Cameras, text and state become tokens; the VLM reads them; the action expert turns noise into a chunk](img/learn-c-smolvla.svg)

A **token** is one item in a sequence that a network reads: a list of numbers. A word piece is one token.
A small square of an image can be one token too.

| Part | Size | Trained by us? |
|---|---|---|
| whole model | about 450 million numbers | |
| vision encoder | about 86 million | no |
| language layers and connector | about 264 million | no |
| action expert | about 98 million | **yes** |

The counts were taken from this project's checkpoints. The paper says about 450 million, about 100 million in the expert.

## Images become tokens

Each camera image is resized to 512 x 512 pixels. Its shape is kept; the rest is filled with black.
The pixel values are then moved to the range -1 to 1.

A **vision encoder** (SigLIP) turns the image into a grid of small feature vectors. That is too many to read quickly.
A trick called **pixel shuffle** packs neighbouring vectors together. The paper reports 64 tokens per image.

| Step | What happens |
|---|---|
| resize with padding | 848 x 480 head image becomes 512 x 512 |
| encode | patches of the image become vectors |
| pixel shuffle and connector | 64 tokens in the size the language layers use |

The model was pretrained with camera names `camera1`, `camera2`, `camera3`. Our configs rename our cameras to these.

```json linenums="194" title="experiments/sg2_1223/smolvla_1223_s1.json, lines 194-198 (camera rename)"
--8<-- "experiments/sg2_1223/smolvla_1223_s1.json:194:198"
```

The resolution matters. A bottle that is 40 pixels wide in the camera image is even smaller after the resize.

## Words and joint state become tokens

The task sentence is cut into word pieces by a **tokenizer**. A new line is added at its end. At most 48 tokens are kept.

The **state** is the 16 measured joint angles. It is first **normalised**: subtract the average, divide by the spread,
using numbers computed from the training data. Then it is padded with zeros to 32, and one linear layer turns it
into **one token**.

```text
normalised = (value - mean) / std
```

| Symbol | Meaning |
|---|---|
| `value` | a joint angle |
| `mean` | the average of that joint over the training data |
| `std` | the standard deviation: how much it usually varies |

A consequence: if the state is replaced by the average, the normalised value is 0, "no information".
This project uses that trick in training. See [Imitation learning](imitation.md#a-trap-copying-where-my-arm-is-now).

Actions are normalised the same way, and turned back into angles at the output.

## The VLM reads

The image tokens, text tokens and the state token form one row. The VLM processes it with **attention**.

Attention, in plain words: each token looks at other tokens and takes what is relevant to it.
It asks with a **query**, others offer a **key** (what I am about) and a **value** (what I can give).

SmolVLA uses the first 16 layers of the SmolVLM2 language model, which saves about half of the computation.
An **attention mask** stops the image and text tokens from looking at the state token.

| Token group | May look at |
|---|---|
| images and text | images and text |
| state | images, text, itself |
| actions | everything before them, and earlier actions |

The base recipe keeps the whole VLM **frozen**: its numbers do not change in training.

## The action expert writes

The expert is a smaller transformer, 0.75 times as wide as the VLM, with the same number of layers.
It works on 50 action tokens, one per future time step.

Its layers alternate between two kinds (in the code: every second layer is the first kind):

| Layer kind | The action tokens look at | Why |
|---|---|---|
| self-attention, shared with the VLM | the VLM's tokens and earlier actions | make the motion consistent over time |
| cross-attention | only the VLM's keys and values | read the scene |

"Earlier actions only" is called **causal**: step 10 may look at steps 1 to 10, not at step 30.

## Flow matching: from noise to motion

Predicting one "best" motion averages different ways of doing a task. See the obstacle example in
[Imitation learning](imitation.md#the-maths-in-one-line). **Flow matching** avoids this.

Picture a crowd of dots scattered at random, and a wind that blows them into the shape of the real motions.
The network learns the wind. To get a motion, drop one random dot and follow the wind.

![Start from noise, take small steps along the predicted velocity, end with actions](img/learn-c-flow.svg)

### In training

For each sample, the code does this:

1. take the real action chunk `a` from a demo;
2. draw random noise `e` of the same size;
3. draw a time `t` between 0 and 1;
4. mix them: `x_t = t * e + (1 - t) * a`;
5. ask the network for the velocity at `x_t`;
6. the right answer is `e - a`.

```text
loss = average of ( v(x_t, t, observation) - (e - a) )^2
```

| Symbol | Meaning |
|---|---|
| `a` | the demo's actions, 50 x 32 (16 real columns, 16 padding) |
| `e` | random noise, same shape |
| `t` | 1 means pure noise, 0 means pure action |
| `x_t` | the mix the network sees |
| `v` | the network's answer: the direction from action to noise |

Only the 16 real columns count in the loss. Steps beyond the end of an episode are not counted either.
The time `t` is not uniform: it is drawn from a Beta(1.5, 1) distribution, so noisy mixes come up more often.

### When running

Start with pure noise at `t = 1`. Take 10 equal steps to `t = 0`:

```text
x  <-  x - 0.1 * v(x, t, observation)
```

This is **Euler integration**: walk a small step in the current direction, ask again.

The images and text are read by the VLM **once** per chunk. Its keys and values are stored.
Only the small expert runs 10 times. That is why this is fast enough for a robot.

The noise is new each time, so two calls on the same view give slightly different chunks.
Here two draws differed by about 1.1 to 1.9 cm at the hand.

## The output is an action chunk

| Item | Value |
|---|---|
| chunk | 50 actions of 16 joint values |
| duration at 15 per second | 3.3 s |
| units after un-normalising | radians |

The robot does not wait for the chunk to end. It asks for a new one while the old one still runs.
The client is `ChunkExecutor` of the repository `vlaserve` (not part of this repo). By default it asks when half of the chunk is left.

This repo's skill receives each action of the chunk and checks it before sending:

```python linenums="415" title="aiworker_robot/skills/vla_bin.py, lines 415-435 (act)"
--8<-- "aiworker_robot/skills/vla_bin.py:415:435"
```

## Where it learned before it met us

| Stage | Data | Learns |
|---|---|---|
| VLM training (by others) | images and text from the web | what things look like and what words mean |
| SmolVLA pretraining | 481 community robot datasets, about 22.9 thousand episodes | how robot arms move in general |
| our fine-tuning | about 80 demos of one task | this robot, this table, this bottle |

The downloaded weights are `lerobot/smolvla_base`. Fine-tuning is the next page: [Training](training.md).

## What this design means for you

| Design choice | Consequence |
|---|---|
| frozen VLM | the model cannot learn to see finer details than it already does |
| only one state token | the state is small but powerful: it can be copied |
| images at 512 x 512 | tiny objects are hard |
| flow matching | keeps different ways of doing a task; output varies between calls |
| chunk of 50 | smooth, but slow to react |

In this project the policy does use the bottle: removing it from the image moved the hand 8 to 12 cm (offline test).
It was still not better than copying the most similar demo. See [Diagnosis](../50-train/diagnosis.md).

## Common mistakes

| Mistake | What happens | Do instead |
|---|---|---|
| serving with other camera names or order | each camera slot gets the wrong view | keep the same `rename_map` |
| serving a task sentence never trained on | unclear behaviour | use the trained sentence exactly |
| using normalisation statistics of another dataset | actions are shifted or scaled | keep the processor files with the checkpoint |
| expecting the same chunk twice | the noise differs | compare averages, or fix the random seed |
| reading "VLA" as "understands any instruction" | it was trained on one sentence here | test other sentences before trusting them |

## Try it: flow matching on one number

Pure Python. Two good moves exist: -1 (left) and +1 (right). Their average, 0, is bad.
For this tiny case the best possible velocity can be computed exactly, so no training is needed.
Run `python3 flow.py`.

```python
"""Flow matching on one number: walk from noise (t=1) to an action (t=0) in Euler steps."""
import random

random.seed(1)
ACTIONS = [-1.0, 1.0]  # two equally good moves: pass the obstacle left or right


def velocity(x, t):
    """The best possible network for this data: the average of (noise - action) over the pairs that can land at x."""
    weights = [2.718281828 ** (-((x - (1 - t) * a) ** 2) / (2 * t * t)) for a in ACTIONS]
    total = sum(weights)
    mean_action = sum(w * a for w, a in zip(weights, ACTIONS)) / total
    return (x - mean_action) / t


def sample(noise, steps=10):
    x, dt = noise, -1.0 / steps
    for step in range(steps):
        x += dt * velocity(x, 1.0 + step * dt)
    return x


print('mean of the data (what plain MSE regression predicts):', sum(ACTIONS) / len(ACTIONS))
print('flow samples:', [round(sample(random.gauss(0, 1)), 2) for _ in range(8)])
```

Output of this exact script:

```text
mean of the data (what plain MSE regression predicts): 0.0
flow samples: [1.0, 1.0, 1.0, -1.0, -1.0, 1.0, -1.0, -1.0]
```

Every sample is a real move, never the useless average. Then try `steps=1`: what do you get, and why?

## Next

[Training and fine-tuning](training.md)
