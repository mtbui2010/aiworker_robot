# Experiment scripts

**Level: Internals.** For someone re-running or checking a training result; read [Train a policy](../50-train/index.md) first.

**In one sentence:** every script folder and script in `aiworker_robot/experiments/`, one line each.

They are **records**: copied from the training PC, most run once on one 24 GB GPU, and **not re-run after the copy**.
To run one, set `FT_ROOT` and `WORK_ROOT` and copy the folder's content into `$FT_ROOT`
([First rounds](../50-train/first-rounds.md), "Before the first round").

| Folder | Holds | Story |
|---|---|---|
| [`.`](#top-folder) | scripts of another project, and checkpoint pruning | - |
| [`analysis/`](#analysis) | probes on the first data set (v5) | [Diagnosis](../50-train/diagnosis.md) |
| [`sg2_aug/`](#sg2_aug-sg2_v4-sg2_v5) | round 1: augmentation on / off | [First rounds](../50-train/first-rounds.md) |
| [`sg2_v4/`, `sg2_v5/`](#sg2_aug-sg2_v4-sg2_v5) | rounds 3 and 4 | [First rounds](../50-train/first-rounds.md) |
| [`sg2_v6/`](#sg2_v6) | rounds 5-10 | [First rounds](../50-train/first-rounds.md) |
| [`sg2_all/`](#sg2_all) | round 11: merged data | [First rounds](../50-train/first-rounds.md) |
| [`sg2_1223/`](#sg2_1223) | the 12-23 data: build, train, score | [Data](../50-train/data.md), [Simulation](../50-train/simulation.md) |
| [`sg2_1223/plan/`](#sg2_1223plan) | co-training and model variants, with their queues | [Simulation](../50-train/simulation.md), [Model changes](../50-train/model-changes.md) |
| [`sg2_1223/dissect/`, `old_on_new/`, `sim_eval_1226/`](#sg2_1223dissect-old_on_new-sim_eval_1226) | diagnosis | [Diagnosis](../50-train/diagnosis.md) |
| [`real_1228/`](#real_1228) | reading the logs of the real-robot runs | [Real robot](../50-train/real-robot.md) |

## Top folder

`round1.sh`, `round2.sh`, `train1.sh`, `eval1.sh` and `probe.sh` fine-tune a language model (Qwen3-VL-8B) for a
**different project** (`symbolic_robot`). They are not SG2 policy rounds.

| Script | What it does |
|---|---|
| `README.md` | what the folder holds and how to set the two variables |
| `round1.sh` | language-model round 1: base answers, train, adapter answers |
| `train1.sh` | second start of that round: train, then answers on the dev set |
| `eval1.sh` | scores that round's adapter and the unquantised base model |
| `round2.sh` | language-model round 2: with refusal rows, train and probe |
| `probe.sh` | refusal probe of base and adapter |
| `prune_old_checkpoints.py` | lists (with `--yes` removes, for good) intermediate checkpoints no server alias uses |

## analysis

| Script | What it does |
|---|---|
| `bottle_map.py` | finds the green bottle in the first head frame of each episode |
| `fk_sg2.py` | gripper position in cm from the arm joints and the URDF |
| `grasp_pose.py` | grasp frame and arm pose per episode; line fit of pose on bottle position |
| `grasp_pairs.py` | do near bottles give similar grasp poses? |
| `probe_grasp.py` | grasp error, bottle edits and swap test, asked before the grasp |
| `probe_object.py` | first-frame tests: does the policy follow the bottle or replay a path? |
| `probe_cm.py` | the ruler in cm, with baselines and swaps |
| `probe_ckpt.py` | first swap probe of one checkpoint (start, 1/3, 2/3 of a demo) |
| `probe_lib.py` | helpers to ask a served policy with edited camera frames |
| `probe.py` | served policy: paint a label on the bottle, hide patches and cameras |
| `probe2.py` | served policy: hide patches of the wrist cameras |
| `probe3.py` | served policy: move the bottle in the head image |
| `label.py` | finds the bottle cap and paints a white label under it |
| `label_check.py` | picture sheet to check the cap detection and label |
| `sanity.py` | same seed gives the same answer; replay matches the log |
| `merge_lora.py` | merges a pi0.5 LoRA adapter into its base and saves a full checkpoint |
| `show_arms.py` | prints which arm and gripper moves in some episodes |
| `show_gripper.py` | prints gripper values to check the found grasp frame |
| `show_grid.py`, `show_wgrid.py` | draws the hidden-patch results on the head / left wrist images |
| `run_grasp.sh`, `run_object.sh`, `run_cm.sh` | run one probe over checkpoints, under a RAM limit, only with a free GPU |
| `run_probe.sh`, `probe_all.sh` | run `probe_ckpt.py` on one checkpoint / several |

## sg2_aug, sg2_v4, sg2_v5

| Script | What it does |
|---|---|
| `sg2_aug/make_configs.py` | smoke, augmented and not-augmented configs on v3 |
| `sg2_aug/train.sh` | trains one config offline, log in `logs/` |
| `sg2_aug/run_all.sh` | both runs, then the server alias |
| `sg2_aug/finish_aug.sh`, `then_noaug.sh` | replacement queues used when the plan changed mid-run |
| `sg2_aug/add_alias.py` | adds the best-loss checkpoint to the `vlaserve` alias file |
| `sg2_v4/make_configs.py` | v4 config with 16 fixed eval episodes |
| `sg2_v4/train.sh` | trains one v4 config |
| `sg2_v5/make_configs.py` | v5 config, 51 train and 8 held out |
| `sg2_v5/train.sh` | trains one v5 config |

## sg2_v6

| Script | What it does |
|---|---|
| `make_configs.py` | pi0.5 v6 (LoRA) and v7 (all trained) configs |
| `make_b8.py` | batch-8 versions of the large pi0.5 configs |
| `make_grid_configs.py` | ACT without state, pi0.5 LoRA on all layers, SmolVLA all trained |
| `make_act_config.py` | ACT on v5 |
| `make_smolvla_config.py` | SmolVLA on v5, with the camera names mapped |
| `make_variant_data.py` | data copies with bottle coordinates, masked head image, or both |
| `make_variant_configs.py` | ACT configs on those copies |
| `make_variant_configs2.py` | SmolVLA and pi0.5 configs on those copies |
| `make_statedrop_configs.py` | state-hiding configs for SmolVLA and pi0.5 |
| `make_statedrop_levels.py` | configs for other hidden shares |
| `make_seed_configs.py` | seed repeats with and without hiding |
| `make_aux_configs.py` | extra-task runs and the learning curve |
| `make_long_config.py` | one 8000-step run |
| `train_statedrop.py` | training wrapper that hides the joint state |
| `train_aux.py` | the same plus the "where is the bottle" loss |
| `test_statedrop.py` | checks that hiding happens in training only |
| `early_stop.py` | stops a run when eval loss keeps rising |
| `run_guarded.sh` | one training with RAM scope and GPU/RAM guard |
| `queue.sh`, `queue2.sh` | queues of smoke test plus training |
| `stage_statedrop.sh`, `stage_aux.sh` | one training and its three probes |
| `night_chain.sh`, `chain_after_pi05.sh`, `chain_levels.sh`, `chain_seeds.sh`, `chain_aux.sh`, `chain_cm.sh` | night queues that start when the previous one ends |

## sg2_all

| Script | What it does |
|---|---|
| `check_meta.py` | compares the metadata of the v4 and v5 sets |
| `measure.py` | still frames, pauses, length and grasp time before and after the cut |
| `sweep.py` | tries several "still" limits |
| `trim_plan.py` | decides which still frames to cut |
| `build_all.py` | builds the merged, trimmed set |
| `verify_all.py` | checks the built set against its sources |
| `make_configs.py` | two seeds of SmolVLA on the merged set |
| `train_save_at.py` | training that saves only chosen steps |
| `run_guarded.sh`, `chain_all.sh` | guarded training and the two-seed queue |
| `eval.sh` | the three probes on the v5 held-out episodes |
| `probe_prompt.py` | runs a probe with another task sentence |
| `infer_check.py` | one inference on a few frames as a quick check |

## sg2_1223

| Script | What it does |
|---|---|
| `check_body.py` | head, lift and start pose per recording day |
| `check_pauses.py` | gaps in the leader command in the raw recordings |
| `check_raw.py` | stream starts and gaps of raw episodes |
| `make_manifest.py` | export list of the 12-23 episodes |
| `trim_plan.py` | which still frames to cut |
| `build_1223.py` | train (78) and held-out (14) sets |
| `verify_1223.py` | checks both sets and draws frames and joints |
| `build_cotrain.py` | real + flat-look sim set and configs |
| `build_room.py` | real + first 3D-room set and configs |
| `build_p119.py` | 78 demos + lag-corrected policy episodes |
| `make_configs.py` | real-only SmolVLA, ACT and pi0.5 configs |
| `train_statedrop.py`, `train_save_at.py` | training with state hiding / chosen save steps |
| `lib.sh` | GPU wait, guarded training, scoring (sourced by the queues) |
| `smoke.sh` | 20-step check of training and scoring |
| `chain.sh`, `chain_sim.sh`, `chain_room.sh` | queues: real only, + flat sim, + room sim |
| `eval_1223.py` | grasp and hand error of one checkpoint, old and new day |
| `make_results.py` | writes `results.md` from the score files |

## sg2_1223/plan

Sets, configs and sampling:

| Script | What it does |
|---|---|
| `build_plan.py` | co-training sets (real + room2, + outside places) and configs |
| `build_more.py` | the set with 800 extra sim episodes |
| `build_rb.py` | sets of the newest day only |
| `build_phase.py` | sampling weights around grasp and handover |
| `build_act_pi.py` | ACT and pi0.5 run configs |
| `build_lc.py` | 20 / 40 / 60 demo subsets |
| `build_simonly.py` | sim-only set and its episode lists |
| `config_fp32rel.py` | configs for the fp32 and relative-action runs |
| `strip.py` | chooses the table strip held out of training |
| `shift_commands.py` | moves the commands of a copy of raw episodes earlier in time |
| `gen_cpu.py`, `gen_inside.py` | sim generation on the CPU; held-out places of the sim-only study |

Training variants (the library is changed at run time, not on disk):

| Script | What it does |
|---|---|
| `train_plan.py` | real share, task suffix for sim samples, MMD loss |
| `train_e9.py` | weighted sampling around grasp and handover |
| `train_ap.py` | the same switches for ACT and pi0.5 |
| `connector.py`, `train_connector.py` | trainable vision-to-language connector |
| `lora.py`, `train_lora.py`, `train_lora_rank.py` | LoRA on the vision tower |
| `lora_expert.py`, `train_lora_both.py` | LoRA on the action expert as well |
| `fp32rel.py`, `train_fp32rel.py`, `train_lora_rel.py` | fp32 expert, relative joint actions, with LoRA |
| `phase.py`, `train_phase.py` | actions switch between absolute and relative by phase |
| `phase_self.py`, `train_self.py` | the model says which form its chunk uses |
| `rel20_rule.py` | fixed rule that chose the hiding share before results existed |
| `serve_phase_self.py` | builds the folder the server loads for such a checkpoint |

Scoring and checks:

| Script | What it does |
|---|---|
| `eval_connector.py`, `eval_lora.py`, `eval_lora_rank.py`, `eval_lora_both.py`, `eval_lora_rel.py` | score a checkpoint with its added parts verified as loaded |
| `eval_fp32rel.py`, `eval_phase.py`, `eval_self.py`, `eval_self_lora.py` | score the fp32, relative and phase variants |
| `eval_sim.py` | hand error of a sim-only model on sim episodes |
| `eval_train_g49.py` | error on the training episodes (learning curve) |
| `extra_asks.py`, `run_extra_asks.sh` | carry and release moments |
| `stitch.py` | what mixing an absolute and a relative model by phase would give |
| `check_fp32rel.py`, `check_phase.py`, `check_self.py` | CPU checks before training |

Queues (each resumes, waits for the one before, and honours `sg2_1223/STOP`):

| Script | What it runs |
|---|---|
| `common.sh`, `common_lora.sh`, `common_ap.sh` | shared settings, sourced by the queues |
| `smoke_plan.sh`, `smoke_lora.sh`, `smoke_act_pi.sh` | short checks before the long runs |
| `chain_plan.sh` | E0-E4 |
| `chain_more.sh` | E5, E6 |
| `chain_e9.sh`, `chain_e9_s3.sh` | phase-weighted sampling, third seed |
| `chain_rb.sh` | E8, E7 |
| `chain_act_pi.sh`, `chain_pi_retry.sh` | ACT and pi0.5 on the same data; retry of stopped pi0.5 runs |
| `chain_connector.sh` | trainable connector |
| `chain_lora.sh`, `chain_lora64.sh` | vision LoRA rank 16 / 64 |
| `chain_lora_seeds.sh` | not used |
| `chain_lora_rel.sh`, `chain_fp32rel.sh`, `chain_rel20.sh` | fp32 and relative actions, with LoRA, with 20 % hiding |
| `chain_phase.sh`, `chain_self.sh` | phase-mixed actions |
| `chain_p119.sh`, `run_p119.sh` | 119-episode runs; `run_p119.sh` runs as a user service |
| `chain_lc.sh` | learning curve |
| `chain_simonly.sh` | sim-only study |
| `chain_resume.sh` | restarts the remaining queues in order |

## sg2_1223/dissect, old_on_new, sim_eval_1226

| Script | What it does |
|---|---|
| `dissect/common.py` | shared loading of data sets and event frames |
| `dissect/check.py` | are the sim sets the same motion; are frozen weights equal? |
| `dissect/probe_inputs.py` | error per phase and joint; swap one input at a time |
| `dissect/features.py` | what the image encoders hold; how far sim frames are from real |
| `dissect/pose_stats.py` | sim against real poses and timing |
| `dissect/bias_check.py` | is a constant offset the extra error of sim-trained models? |
| `dissect/report.py` | tables from the probe files |
| `dissect/run.sh` | runs one of these offline under a RAM limit |
| `old_on_new/eval_old.py` | scores an old-data model on the 12-23 demos, CPU |
| `old_on_new/run.sh`, `queue.sh`, `control.sh`, `extra.sh` | run those scores in lanes, plus a same-day control |
| `old_on_new/watch.sh`, `skip_rest.sh` | watch memory; drop jobs not started yet |
| `old_on_new/show_sets.py` | which episodes each run trained on |
| `old_on_new/split.py` | summary table, error split into offset and rest |
| `old_on_new/spread.py` | scatter between draws |
| `old_on_new/check6.py` | CPU scores against the stored GPU scores |
| `old_on_new/bench.py`, `bench2.py` | CPU speed of one chunk, and fp32 |
| `sim_eval_1226/chain.sh` | every model on inside and outside places, closed loop in sim |
| `sim_eval_1226/run_eval.py` | the closed-loop run with those two sets of places |
| `sim_eval_1226/summarize.py` | success with 95 % interval, failure stages, paired differences |

### Sub-studies in `dissect/`

`causal/` (why sim images are read differently):

| Script | What it does |
|---|---|
| `dump.py`, `render.py`, `predict.py`, `analyze.py` | steps 0-3: joints and frames, paired sim images, predictions, tables |
| `analyze_lib.py` | shared by the small tables |
| `bias.py`, `paired.py` | signed error real against sim; paired differences with a range |
| `control.py`, `control_render.py` | controls: clean renders, loop equivalence |
| `early.py`, `early_table.py` | is the early approach learned? |
| `measure.py`, `measure_np.py`, `meas_real.py`, `match_report.py`, `edge_match.py`, `wrist_look.py` | where the bottle is in real and sim images |
| `fit_cam.py`, `fit_check.py`, `fit_check2.py`, `fit_check3.py`, `render_fit.py`, `render_px.py`, `m1_fit.py` | re-fit of the sim camera mounts and its checks |
| `m3b.py`, `m3b_render.py` | moved bottle, asked early in the reach |
| `seed1.py`, `seeds.py` | the same tests on the other training seed |
| `hybrid_images.py`, `hybrid_masks.py`, `hybrid.py`, `hybrid_table.py` | paste one real part into the sim image |
| `pairs.py`, `pairs_table.py` | paste two or three parts |

`grasp_error/`, `bottleneck/`, `layers/`:

| Script | What it does |
|---|---|
| `grasp_error/predict.py`, `analyze.py` | training against held-out error, head-image edits |
| `grasp_error/outlier.py`, `per_episode_table.py` | the far bottle that fails; per-episode table |
| `bottleneck/render.py` | images with a swapped arm pose or one thing hidden |
| `bottleneck/predict.py`, `run_predict.py`, `progress.py`, `bench.py` | CPU predictions, restarted when RAM allows, counted and timed |
| `bottleneck/existing.py` | bottle removal from predictions already on disk |
| `bottleneck/analyze.py`, `pace.py` | tables; is the error a wrong place or a late hand? |
| `bottleneck/__init__.py` | marks a results folder so it does not clash with a Python package name |
| `layers/layers.py` | linear probe of bottle position on every vision layer |

## Config files

| Fact | Value |
|---|---|
| What | `*.json` beside the scripts: the training configs as run |
| Folders | `sg2_aug`, `sg2_v4`, `sg2_v5`, `sg2_v6`, `sg2_all`, `sg2_1223` |
| Name | the file name is the run name |
| Before use | write your folders over `$FT_ROOT` and `$WORK_ROOT` |

## real_1228

| Script | What it does |
|---|---|
| `common.py` | loads the real runs: end file, step table, images, gripper events |
| `scan.py` | one line per run |
| `events.py` | gripper events with measured value and hand positions |
| `demos.py` | reference values from the demos |
| `blob.py` | the bottle in a head frame |
| `position.py` | bottle place of each run against the grasp point |
| `grip.py` | how high on the bottle it was gripped |
| `sheets.py` | picture sheets of the key moments |
| `check.py` | crops of the box, or frame sequences, to judge a moment |
| `extra.py` | further checks after the grasp and at the handover |
| `labels.py` | writes `labels.csv` and the report numbers |
| `replay.py` | where each model would have closed the hand, on logged observations (CPU) |
| `replay_report.py` | compares those points with the bottle |

## Sources and status

<!-- no-code: sources list -->

| Read | Not run |
|---|---|
| `experiments/` (the folder this page lists) | every script: not re-run after the copy |
