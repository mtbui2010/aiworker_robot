# Train a policy on the AI Worker, from scratch

**Level: Use.** For a new reader of the training work: follow the table from step 1.

**In one sentence:** one task, "bin the green bottle", from an empty setup to a policy that drives the real FFW-SG2, with every round, its result and its mistakes.

| You want | Start at |
|---|---|
| to train from scratch | [Pipeline](pipeline.md), with [Data](data.md) |
| to know what worked | [Lessons](lessons.md) |
| to run a policy on the robot | [Real robot](real-robot.md) |

## The path

| Step | Page | You get |
|---|---|---|
| 1 | [Set up](../30-software/setup.md) | the package, the sim, the real robot modes |
| 2 | [Dashboard and demos](../30-software/dashboard-and-demos.md) | control from the UI, recorded episodes |
| 3 | [Pipeline](pipeline.md) | export, train, score, serve |
| 4 | [Data](data.md) | datasets, cleaning, command lead |
| 5 | [First rounds](first-rounds.md) | pi0.5, SmolVLA, ACT |
| 6 | [Diagnosis](diagnosis.md) | why the hand misses |
| 7 | [Simulation](simulation.md) | sim data and co-training |
| 8 | [Model changes](model-changes.md) | LoRA, relative actions, combined model |
| 9 | [Real robot](real-robot.md) | running the policies |
| 10 | [Lessons](lessons.md) | what helped, what did not |

<!-- no-code: a table of contents -->

## How to read the numbers

| Point | Meaning |
|---|---|
| Error in cm | hand position against the recorded demo, on episodes not trained on |
| Noise | gaps under about 0.5 cm are not a result (1 to 3 seeds) |
| Real-robot labels | assigned by an AI agent from recorded images, not by a person; small counts |
| Scripts | copied to `aiworker_robot/experiments/`, not re-run after the copy |
| Photos | people are blurred |

<!-- no-code: reading notes -->

## Sources and status

| Item | State |
|---|---|
| Summarises | the pages listed in the path table |
| Not run | the scripts in `experiments/`, after they were copied into the repository |

<!-- no-code: sources list -->
