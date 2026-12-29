# 11. The newest VLAs

**Level: Understand.**

**In one sentence:** as of 29 December 2026 the newest models add faster action output, slow and fast parts, and
predicted video; many of the strongest ones cannot be downloaded.

![Timeline of recent model releases](img/learn-d-recent-timeline.svg)

*A few milestones, not every release. Read [page 10](classic-models.md) first.*

## Read this before the list

| Label on this page | Meaning |
|---|---|
| Claim | the maker's own test; **vendor claim, not independently checked** |
| Not reported | the source opened for this page does not say |
| Open | code and/or weights can be downloaded; always read the licence |

This field changes every month. Treat the page as a snapshot and re-check before you choose.

## Three ideas behind the new models

### Flow matching and action tokens

**Flow matching** is a cousin of diffusion: start from noise and move it step by step to a good action chunk.
**FAST** instead turns a chunk into a few tokens, so a language model can write it.

| FAST step ([16 Jan 2025](https://arxiv.org/abs/2501.09747)) | Plain meaning |
|---|---|
| normalise | put every joint on the same scale |
| cosine transform (DCT) | describe the curve as a sum of waves |
| round | drop the tiny waves |
| BPE | glue common number runs into single tokens |

The authors report up to 5 times shorter training with π0. Speed is the price of tokens: they report about
100 ms per chunk for flow π0 and about 750 ms for π0-FAST on an RTX 4090.

### A slow part and a fast part

A large model is slow but understands the sentence. A small one is fast but narrow. So some robots run both.

![Slow and fast parts of one robot model](img/learn-d-dual.svg)

*The numbers are those Figure reports for Helix 02. GR00T uses a similar two-part design.*

### World action models

A VLA answers "what should I do". A **world action model** (WAM) also predicts **what the camera will see next**,
as video, together with the actions.

![A VLA next to a world action model](img/learn-d-wam.svg)

| | VLA | World action model |
|---|---|---|
| Output | actions | future video and actions |
| Why it might help | language knowledge | learns how things move |
| Cost | smaller | often much larger |
| Examples | π0.5, SmolVLA | DreamZero, Cosmos 3, GR00T 2 |

## Physical Intelligence: the π family

| Model | Date | New idea | Weights |
|---|---|---|---|
| [π0](https://arxiv.org/abs/2410.24164) | Oct 2024 | VLM plus a small flow "action expert" | open |
| [π0-FAST](https://arxiv.org/abs/2501.09747) | Jan 2025 | actions as compressed tokens | open |
| [π0.5](https://arxiv.org/abs/2504.16054) | 22 Apr 2025 | says a sub-task, then moves; learns from web data too | open |
| [π*0.6](https://arxiv.org/abs/2511.14759) | 18 Nov 2025 | also learns from its own trials (RECAP) | no release found |
| [π0.7](https://arxiv.org/abs/2604.15483) | 16 Apr 2026 | the prompt also says *how* to do it | no release found |
| π1 (unconfirmed, press only) | 16 Dec 2026 | pre-trained with actions from the start | not released (press) |

### π0 and π0.5 (the ones you can run)

| Question | Answer |
|---|---|
| In | 2 or 3 camera images, a sentence, joint state (π0) |
| Out | a chunk of 50 actions (π0) |
| Action form | π0: flow, 10 steps. π0.5: FAST tokens in pretraining, then a flow expert for robot use |
| Size and data | π0: about 3.3 billion parameters, about 10,000 hours of robot data |
| Speed | π0: about 73 ms per chunk on an RTX 4090; π0.5 drives arms at 50 Hz |
| Open | [openpi](https://github.com/Physical-Intelligence/openpi): π0, π0-FAST, π0.5; code Apache-2.0, plus Gemma terms |
| Hardware | more than 8 GB to run, more than 22.5 GB for LoRA, more than 70 GB for full fine-tuning (openpi) |
| Pick it when | you have a 24 GB GPU and want a strong open base |

The models build on Google's Gemma family. openpi ships a separate Gemma licence file: read it too.

This repo fine-tunes π0.5 from the LeRobot base:

```json linenums="137" title="experiments/sg2_1223/pi05_1223_s1.json, lines 137-144 (pi0.5 policy settings)"
--8<-- "experiments/sg2_1223/pi05_1223_s1.json:137:144"
```

### π0.7 and π1 (read, do not plan around)

| Question | π0.7 | π1 (**unconfirmed: press reports only**) |
|---|---|---|
| In | up to 4 cameras with history, state, sentence, sub-task, goal pictures | text, images, video, robot data |
| Out | 50 actions; 15 or 25 executed | actions and predicted video frames |
| Action form | flow expert, 5 steps | a generation part, plus a value part for learning from reward |
| Size | about 5 billion parameters | not reported |
| Claim | follows new instructions in unseen places | task horizon about 7 minutes (π0.7: 39 seconds) |

**Task horizon** is not time without help. It is the length of task (in expert teleoperator time) at which the
model completes, on average, half of the steps.

The [π1 page](https://www.pi.website/blog/pi1) could **not be opened** for this course (too many requests).
Everything about π1 here comes from press reports
([i-SCOOP](https://www.i-scoop.eu/physical-intelligence-pi1/), [AI Insider](https://theaiinsider.tech/2026/12/17/physical-intelligence-unveils-%CF%801-robot-ai-model-raises-1-5b-at-20-6b-valuation/)).

**Access without weights:** a hosted API beta for fine-tuning and running π models was announced in
October 2026 ([press report](https://theaiinsider.tech/2026/10/14/physical-intelligence-opens-pi-api-beta-for-robot-model-training-and-deployment/)).
It needs an application. That report names π0 and π0.5.
A later [press report](https://www.i-scoop.eu/physical-intelligence-pi1/) says π1 is offered through it to selected partners (unconfirmed).

## NVIDIA: the GR00T series

| Version | Date | Main change |
|---|---|---|
| [N1](https://arxiv.org/abs/2503.14734) | 18 Mar 2025 | open humanoid model with a slow and a fast part |
| [N1.5](https://research.nvidia.com/labs/gear/gr00t-n1_5/) | 11 Jun 2025 | frozen VLM, learns from human video |
| [N1.6](https://research.nvidia.com/labs/gear/gr00t-n1_6/) | 15 Dec 2025 | twice as deep action head, relative actions |
| [N1.7](https://huggingface.co/blog/nvidia/gr00t-n1-7) | 17 Apr 2026 | 20,854 hours of human video, new VLM backbone |
| [GR00T 2](https://research.nvidia.com/labs/gear/gr00t-2/) | Nov 2026 | a world action model |

| Question | N1.7 (runnable today) | GR00T 2 (announced) |
|---|---|---|
| In | images, sentence, state | recent video, sentence, state |
| Out | action chunks (horizon 40) | future video and action chunks |
| Action form | flow; relative hand poses | diffusion over video and actions |
| Open | [code Apache-2.0](https://github.com/NVIDIA/Isaac-GR00T), weights NVIDIA Open Model License | page says "code available in December"; weights and licence not reported |
| Hardware | 16 GB+ to run, 40 GB+ to fine-tune | 30-minute fine-tune on one RTX 5090; a lighter version runs on a Unitree G1 |
| Claim | more human video gives better task completion | 40 % on 50 tasks new to that robot; 95 % after 5 demos each and LoRA |
| Pick it when | humanoid or dexterous hands, big GPU | wait for the release |

On 29 December 2026 the public repository still showed N1.7 as the latest version.

## SmolVLA: the small one

| Question | Answer, from [the paper](https://arxiv.org/abs/2506.01844) (2 Jun 2025) |
|---|---|
| Idea | a VLA small enough for one consumer GPU, trained on community data |
| In | sentence, one or more cameras, robot state |
| Out | a chunk of 50 continuous actions |
| Action form | flow expert, 10 steps |
| Size | about 450 million parameters, about 100 million in the action expert |
| Open | [weights Apache-2.0](https://huggingface.co/lerobot/smolvla_base), code in LeRobot |
| Hardware | trains on one GPU, runs on consumer GPUs or CPUs (authors) |
| Pick it when | small GPU, many experiments, a learning project |

It is the main model of this repo. How it works inside: [page 12](smolvla.md).

```json linenums="87" title="experiments/sg2_1223/smolvla_1223_s1.json, lines 87-93 (SmolVLA policy settings)"
--8<-- "experiments/sg2_1223/smolvla_1223_s1.json:87:93"
```

## Google DeepMind: Gemini Robotics

| Release | Date | What it added |
|---|---|---|
| [Gemini Robotics](https://deepmind.google/blog/gemini-robotics-brings-ai-into-the-physical-world/) | 12 Mar 2025 | a VLA built on Gemini 2.0, plus a reasoning model (ER) |
| [1.5](https://arxiv.org/abs/2510.03342) | paper 2 Oct 2025 | thinks in words before acting; learns across robot bodies |
| [2](https://deepmind.google/blog/gemini-robotics-2-brings-whole-body-intelligence-to-robots/) | 30 Jul 2026 | whole-body humanoid control, ER 2, on-device model |
| [2.5](https://deepmind.google/blog/gemini-robotics-2-5-accelerates-real-world-physical-intelligence/) | 10 Nov 2026 | their newest and most capable VLA (claim), for partners |

| Question | Answer |
|---|---|
| In and out | images and sentence in, motor commands out |
| Action form | not reported in the pages opened |
| Open | no open weights; the VLA goes to early or trusted partners |
| ER 2 | a planning model, available in Google AI Studio |
| Hardware | On-Device 2 runs on the robot; needs not reported |
| Pick it when | you are a partner, or only need a planner above your own controller |

## Figure: Helix

| Release | Date | What it added |
|---|---|---|
| [Helix](https://www.figure.ai/news/helix) | 20 Feb 2025 | slow part (7-9 Hz) and fast part (200 Hz) on board |
| [Helix 02](https://www.figure.ai/news/helix-02) | 27 Jan 2026 | adds a 1 kHz whole-body layer; touch and palm cameras |
| [Helix 2.5](https://www.figure.ai/news/helix-2-5-zero-shot-30-home-generalization) | 17 Sep 2026 | pretrained on Figure's large human-behaviour dataset |
| [The Loop](https://www.figure.ai/news/introducing-the-loop-real-world-reinforcement-learning-at-fleet-scale) | 22 Dec 2026 | 400 robots learning from their own trials |

| Question | Answer |
|---|---|
| In | cameras, sentence, body state, later also touch |
| Out | Helix: 35 values of the upper body; Helix 02: full-body joint targets |
| Open | no code, no weights; only for Figure's robots |
| Claim | Helix 2.5 zero-shot success rose from 9 % to 56 % in 30 unseen homes (both Figure's own runs) |
| Pick it when | you cannot; read it for the layered design |

## Other 2026 releases worth knowing

| Model | Date | Kind | Open | Note |
|---|---|---|---|---|
| [DreamZero](https://arxiv.org/abs/2602.15922) | 17 Feb 2026 | WAM, 14B | [code Apache-2.0](https://github.com/dreamzero0/dreamzero), [DROID weights CC BY-NC 4.0](https://huggingface.co/GEAR-Dreams/DreamZero-DROID) | at least 2 GPUs (tested on data-centre GPUs) |
| [MolmoAct2](https://github.com/allenai/molmoact2) (Ai2) | 5 May 2026 | VLA, flow | Apache-2.0, code and data | about 12 GB to run in bf16 ([LeRobot](https://huggingface.co/blog/lerobot-release-v060)) |
| [Cosmos 3](https://arxiv.org/abs/2606.02800) (NVIDIA) | Jun 2026 | WAM, Nano and Edge policies | [OpenMDW-1.1](https://huggingface.co/docs/lerobot/cosmos3) | Edge LoRA about 21 GB, Nano LoRA about 64 GB |
| [FLUX 3 Action](https://huggingface.co/blog/black-forest-labs/flux-3-action) | 23 Sep 2026 | WAM, 7B | [code Apache-2.0](https://github.com/black-forest-labs/flux-action) | weights: [own licence](https://huggingface.co/black-forest-labs/flux-3-action-droid/blob/main/LICENSE.md), non-commercial; commercial use of outputs only below US$5M yearly revenue |
| [Praxis-1](https://runway.com/news/company-news/praxis-1-is-now-available) (Runway) | 11 Nov 2026 | WAM, 27B | Apache-2.0 | claims 46.2 % against 28.0 % for π0.5 on its chosen benchmark |
| [SPAR](https://arxiv.org/abs/2612.22941) | 14 Dec 2026 | VLM that outputs hand targets | [code and weights](https://github.com/manyuan97/spar), Apache-2.0 | authors' paper; not reviewed here |

The LeRobot library added several of these in
[v0.6.0](https://huggingface.co/blog/lerobot-release-v060) (7 Jul 2026) and
[v0.7.0](https://huggingface.co/blog/lerobot/lerobot-release-v070) (5 Nov 2026).

## Comparison: what can you actually use?

| Model | Action form | Weights | GPU to run | GPU to fine-tune |
|---|---|---|---|---|
| SmolVLA | flow | open, Apache-2.0 | consumer GPU or CPU | one GPU; 8 GB peak in this repo |
| π0.5 | flow | open | over 8 GB | LoRA over 22.5 GB |
| MolmoAct2 | flow | open, Apache-2.0 | about 12 GB | LoRA fits 24 GB (LeRobot) |
| GR00T N1.7 | flow | open, NVIDIA licence | 16 GB+ | 40 GB+ |
| Cosmos 3 Edge | video and action | open | 15 GB (10 sim environments) | LoRA 21 GB |
| Praxis-1 | video and action | open | not reported as a number | not reported |
| π0.7, π1 (π1 unconfirmed) | flow (π0.7) | no release found | - | hosted API, partly (press) |
| Gemini Robotics | not reported | closed | - | partners |
| Helix | joint targets | closed | - | - |

| Your situation | Sensible start |
|---|---|
| 8 to 12 GB GPU, learning | SmolVLA, with [ACT](classic-models.md) as the baseline |
| 24 GB GPU, few dozen demos | SmolVLA first, then π0.5 LoRA |
| 40 GB+ and dexterous hands | GR00T N1.7 |
| curious about world models | Cosmos 3 Edge |
| commercial product | check every weight licence before the first experiment |

**What this repo measured** (offline, 59 episodes, few seeds, not a general ranking): SmolVLA with the joint state
hidden in half the samples had a somewhat lower grasp error than the π0.5 runs. Real robot runs were too few to rank.
See [Lessons](../50-train/lessons.md) and [Model changes](../50-train/model-changes.md).

## Common mistakes

| Mistake | Better |
|---|---|
| Choosing by the newest date | choose by GPU, licence and your robot |
| Believing one vendor's benchmark table | look for the same model in someone else's test |
| Thinking "open weights" means "any use" | read the weight licence, not only the code licence |
| Forgetting latency | a 750 ms model needs chunks longer than 750 ms |
| Assuming a base model works on your arms | plan demos and fine-tuning: [data](data.md), [training](training.md) |
| Mixing up "announced" and "released" | look for the download before you plan |

## Try it

Pure Python. A model that takes too long leaves the arm with no new command.

```python
def covers(chunk_steps, rate_hz, latency_s):
    """True if one chunk lasts longer than the time to compute the next one."""
    return chunk_steps / rate_hz > latency_s

for name, latency in [("flow, 0.1 s", 0.1), ("tokens, 0.75 s", 0.75)]:
    for steps in (16, 50):
        print(name, "| chunk", steps, "at 50 Hz |", covers(steps, 50, latency))
```

Work out the four answers by hand first, then run it.

??? note "Answers and two reading questions"
    A 16-step chunk lasts 0.32 s: it covers 0.1 s but not 0.75 s. A 50-step chunk lasts 1.0 s: it covers both.

    1. Open one model in the tables. Find its date, its licence and one number. Is the number a claim?
    2. Why does a chunk that covers the latency still react late? (The new images arrive only at the next call.)

## Sources and status

Links were opened on **2026-12-29**, except the π1 page (blocked). Press reports are marked above.
All performance numbers are the makers' own, except the repo measurements. No model here was run for this page.
Paper dates are the first arXiv submission.

**Next:** [12. Inside SmolVLA](smolvla.md)
