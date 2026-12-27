# VLA policies, 2025 to late 2026: practical directions for a small dual-arm team

All sources read 2026-12-27. Setup assumed: own dual-arm robot, 80 to 1000 demos, one 24 GB GPU, SmolVLA with a frozen vision encoder.
Target failure (called **the failure** below): the policy does not reach accurately to object places it has not seen.

Labels: **MEASURED** = table or figure in the source. **CLAIMED** = stated, no measurement shown. **DERIVED** = my calculation. **GUESS / OPINION** = no source has it.
"Real" = real robot. "pp" = percentage points. "EEF" = end effector (the hand). Not repeated here: sim co-training, phase weighting, state hiding, auxiliary losses (settled in `docs/vla_lessons.md` section 7 and `docs/evidence/phase_weighting_2026-12-25.md`).

## 1. Short answers

1. **Families.** Open and usable on 24 GB: SmolVLA, pi0.5 (LoRA or expert only), GR00T N1.7 (with a community low-memory optimizer). The newest closed models (pi0.7, pi1) have no public weights that I could find; GR00T 2 was not released on 2026-12-22.
2. **Recipes.** The change that best fits the failure is **relative actions** (predict motion from the current hand pose, not absolute joint targets). Three independent studies agree on the direction. Your runs use absolute joint targets, and your docs list relative actions as "not done".
3. **A likely fault in your own training, found on the way.** LeRobot's default SmolVLA recipe stores the trained weights in a low-precision format (bf16) that rounds away small updates. Your checkpoints show it. See section 2.
4. **World models.** Moving fast, but the best real numbers come from teams with 180 to 200 demos per task and large GPU clusters. Not a 24 GB topic yet.
5. **Human video.** Helps most when robot data is scarce, but the recipe needs accurate 3D hand labels. Not first.
6. **Real-world RL and corrections.** The strongest real evidence for unseen places. The simple form (record about 20 human corrections, retrain) is within your reach; the RL forms need more engineering.
7. **Evaluation.** Clean benchmark scores no longer separate models. The field is moving to scoring by stage, shifted object places, and blind A/B tests.
8. **Products.** VLAs do run in production in narrow picking work, wrapped in classical software. I found no independently measured VLA deployment for dual-arm factory pick and place.

## 2. Do this check first: half-precision training

**Source.** Singh, "Full-Weight VLA Fine-Tuning Without an fp32 Master Copy Silently Erases Most Updates", Oct 2026, [2610.31859](https://arxiv.org/abs/2610.31859). One author, preprint, simulation only (LIBERO-Object), 2 to 3 seeds, 500 tries per run.

| Setting (454 demos) | LeRobot default storage | fp32 copy of the trained weights |
|---|---|---|
| SmolVLA, lr 1e-4, runs the full 50-step chunk | 59.3% | 69.5% (+10.2 pp) |
| SmolVLA, lr 1e-4, replans every 10 steps | 88.4% | 92.6% (+4.2 pp) |
| SmolVLA, lr 1e-5 (undertrained) | 4.3% | 49.3% |
| pi0.5 with the documented bf16 flag, lr 2.5e-5 | 89.0% | 97.7% (+8.7 pp) |

**Your files (MEASURED here, read-only, CPU):**
- `ft/sg2_1223/runs/smolvla_1223_s1` and `_s2`, step 8000: 96.6 M of the action expert's weights are stored in bf16.
- 29.2% and 29.5% of the expert's matrix elements are **bit-identical to the base model** after 8000 steps. The paper's median on public fine-tunes is 22%.
- These runs use lr 1e-4, batch 16, no mixed precision: the paper's default case.
- At an update of size 1e-4, 11.6% of those weights cannot move. The paper's live probe found 79 to 99% of updates lost at this rate.
- Your pi0.5 configs also set `dtype: bfloat16` with lr 2.5e-5, the affected case in the last table row.

**Why it matters for the ledger.** Your LoRA adapters and the connector were trained in fp32, while the expert beside them was in bf16. So "LoRA against frozen" also compares two precisions. ACT is not a bf16 model.

**Will it fix the failure? Unknown (GUESS: a little).** Your training error is already 1.8 cm against 3.6 / 4.7 cm held out. That gap looks like poor generalization more than underfitting. It is still first, because it costs hours and every later comparison stands on it.

**How.** Build the expert in fp32 (one line in `smolvlm_with_expert.py`, as the paper describes) and compute under bf16 autocast. Extra memory: 0.8 GB at batch 16. The effective step gets larger, so the learning rate may need lowering.
**Scripts used:** `/tmp/claude-1000/s/358533931124/scratchpad/code/check_bf16.py` and `erased_share.py`.

## 3. Model families

| Model | Weights | 24 GB training | Evidence that matters here |
|---|---|---|---|
| SmolVLA (0.45B) | Open | Yes, about 8 GB (yours) | Last in all three FluxVLA real tables that include it (below) |
| pi0 / pi0.5 | Open. openpi lists LoRA > 22.5 GB, full > 70 GB. Its PyTorch trainer has no LoRA | LoRA or expert only | Best or second in the same tables |
| GR00T N1.7 (3B) | Open. Code Apache 2.0, weights NVIDIA Open Model License. NVIDIA recommends 40 GB+ | Community repo: 18.2 GB peak, RTX 4090, batch 32, 3000 steps in 28 min, VLM frozen | Relative EEF actions and state dropout are built in; not affected by the bf16 fault |
| X-VLA (0.9B) | Open; licence question open | 48 GB class in an AWS sample | Behind ACT and pi0.5 on most DuoBench sim tasks |
| MolmoAct2 | Open; AWS sample marks it research only | 48 GB class | Not re-checked here |
| World-action models (FastWAM, Praxis-1, OpenWAM, Cosmos) | Several open | No (48 to 80 GB class where listed) | Section 5 |
| pi0.7, pi1, Helix | No public weights found | No | Vendor numbers only |
| GR00T 2 / N2 | Announced; not released on 2026-12-22 (secondary source; NVIDIA's FAQ also says "not yet released") | Unknown | Watch it |

**Same-lab real comparison.** FluxVLA Engine, 2026, [2609.17210](https://arxiv.org/abs/2609.17210), Tables 15, 17, 18. "Project-reported"; the authors say it is not a controlled ranking. I found no demo counts for these tables.

| Platform (trials) | pi0.5 | GR00T N1.7 | FastWAM | SmolVLA |
|---|---|---|---|---|
| ALOHA, 6 tasks (90) | 72.2% | 62.2% | 61.1% | **8.9%** |
| Rebot, 4 tasks (80) | 77.5% | 70.0% | 58.8% | **26.3%** |
| Dual-arm Franka, 5 tasks (100; SmolVLA 70) | 79.0% | 88.0% | 58.0% | **28.6%** |

- pi0.5 against GR00T N1.7 is a tie: p = 0.20 and 0.13 (DERIVED). SmolVLA's gap is not noise.
- **Tension with your data:** offline, your pi0.5 was not better than SmolVLA. Either offline error misses what matters on the robot, or your pi0.5 was held back (one seed, bf16, schedule cut short). Only a robot trial decides.
- **Small models are not hopeless.** DuoBench (2026, [2606.11901](https://arxiv.org/abs/2606.11901); 50 demos per task, absolute joint targets): in simulation ACT beat pi0.5 on several tasks (Carry-Pot 54 against 26%, 300 rollouts). On the real robot all were poor: ACT 3%, pi0.5 15% (4 tasks x 15 rollouts). **Most failures came at the first grasp**, as in your case.

## 4. Training recipes that changed

### 4a. Relative actions (best fit to the failure)

| Source | Setting | Result (MEASURED) | Strength for you |
|---|---|---|---|
| Zhao et al., "Do You Need Proprioceptive States", 2025, [2509.18644](https://arxiv.org/abs/2509.18644), Table III | Real, pi0 without state input, 300 demos, holder at **one** place in training, moved 5 and 10 cm in the test; 60 trials per score | Horizontal shift: relative EEF **0.584**; absolute EEF, absolute joint and relative joint all **0**. All are 1.0 in domain | Right failure. Overstates your gain, because your bottle places vary |
| Same, Table V | Same test, relative EEF | State input removed: pi0 0 to 0.58, ACT 0.08 to 0.52, Diffusion Policy 0 to 0.53 | Holds across three model types |
| LingBot-VLA 2.0, 2026, [2607.06403](https://arxiv.org/abs/2607.06403), section 6.1 | Real, dual-arm, 4 tasks; trial count for this ablation not found | Relative joint 55.0% against absolute joint 33.7%. EEF 56.0% against joint 55.0% | Right robot type; not a test of unseen places |
| Yi et al., 2026, [2610.20429](https://arxiv.org/abs/2610.20429), Table 6 | RoboCasa sim, flow head, 5 seeds | Relative 52.7, absolute 39.0. Relative joint is about equal to relative EEF (51.9 / 52.7) | Independent support, sim |

- **Where they disagree.** In normal conditions relative joint and relative EEF are equal. Only the EEF form survived a shifted object in 2509.18644. The authors' reason: the same joint change moves the hand differently at another arm pose.
- **Counterpoint.** Results depend on the task: in 2607.06403 barcode scanning was better with joints (58.7 against 24.0%), ketchup squeezing with EEF (81.7 against 41.7%).
- **State hiding and relative actions are two halves of one recipe.** You did the first half. GR00T N1.7 ships both: `state_dropout_prob` 0.2 in the fine-tuning command, and a relative EEF action space that NVIDIA says "improves generalization" (CLAIMED).
- **Cost.** The installed LeRobot 0.6.1 has a relative-joint processor, wired for pi0, pi0.5 and GR00T but not for SmolVLA. Relative EEF also needs forward kinematics (you have it) and inverse kinematics on the robot.
- **Maturity: usable now.**

### 4b. Freezing, LoRA, knowledge insulation

- **Knowledge insulation** (train the VLM on action tokens, block the action expert's gradients): Driess et al., 2025, [2505.23705](https://arxiv.org/abs/2505.23705). The paper reports that a frozen backbone fails (0%) in its setting. That setting is large-scale training **without** a robot-pretrained backbone, so it does not say your frozen pi0.5 or SmolVLA must fail. openpi supports only the flow head for pi0.5, so you cannot repeat the recipe there.
- **Small-data evidence is mixed.** Kuramshin et al., 2026, [2611.23676](https://arxiv.org/abs/2611.23676) (pi0.5, a few dozen demos, sim, two dexterous tasks): unfreezing vision matched expert-only early, then collapsed at later checkpoints. Expert-only was best as a base for later RL. LoRA was the worst base for it.
- **Anchoring** is a middle way: unfreeze, but pull features back to a frozen copy. Dalal et al., 2026, [2607.13429](https://arxiv.org/abs/2607.13429). Real, unseen layouts, 20 rollouts per cell: 20 to 40%, 35 to 50%, 20 to 35%, 30 to 60%. All four go up, but each cell is small, and it was trained on 4 large GPUs.
- **For you:** your own LoRA result (small gain, near the noise) fits this picture. Do not spend more here before section 2 is fixed. **Maturity: usable; gain uncertain.**

### 4c. Action tokenizers and flow matching

- Flow matching is the default in pi0.5, GR00T, SmolVLA and X-VLA. In 2610.20429 discrete and flow heads are within a few points when both use relative actions (53.9 against 52.7).
- **The action reference frame mattered more than the head type.** Do not switch heads. **Does not address the failure.**

### 4d. 3D, depth, object pose, keypoints

| Source | Setting | Result (MEASURED) | Fit |
|---|---|---|---|
| Lee et al., SeeR-VLA, 2026, [2607.11498](https://arxiv.org/abs/2607.11498) | Real, pi0.5, 320 demos, 4 tasks x 20 trials; adds an image holding robot-frame XYZ per pixel | 37.5 to **70.0%** (p < 0.001, DERIVED) | Demo count matches. Needs calibrated depth, and trains the image encoder too: more than 24 GB (GUESS). Training used 8 camera views, which favours 3D |
| Li et al., Metric-VLA, 2026, [2611.37830](https://arxiv.org/abs/2611.37830) | Real, 2288 demos, 121 commands; live object pose as input | 24.0 to 72.7% | Tests commands such as "move 10 cm right", not reaching. Trained on 4 H100 |
| Same, ablation (sim) | Pose fed once and then frozen | 80.7 to 26.7% | **A pose must be updated live.** One possible reason why your fixed bottle coordinates did not help (GUESS) |
| Hu and Zeng, re-anchoring, 2026, [2612.22954](https://arxiv.org/abs/2612.22954) | **Sim only**; frozen policy; shift the state and images into the training frame, shift actions back | pi0.5 335 to 706 of 750 scenes with usable perception; SmolVLA 26 to 235 of 256 (with simulator-rendered images) | Exact failure, no training. Assumes demos at **one** place and exact calibration; yours vary |

**Maturity:** pointmaps promising; pose input lab only. **Higher resolution:** I found no controlled real test at your scale. Your probe says the features already hold the bottle position (3 to 3.7 cm), so this is a low priority.

### 4e. Making more object places from existing demos

- Real2Edit2Real, CVPR 2026, [2512.19402](https://arxiv.org/abs/2512.19402). Real AgiBot G1 (dual-arm), 4 tasks x 20 trials, objects placed across the workspace. MEASURED for pi0.5:

| Training data | 10 real | 20 real | 50 real | 200 generated from 5 real |
|---|---|---|---|---|
| Success | 32.5% | 45.0% | 61.3% | **81.3%** |

- **Two lessons.** Success at spread-out places keeps rising from 10 to 50 real demos. 200 edited demos made from 5 real ones beat 50 real demos (65/80 against 49/80).
- **Cost:** their generator needed 8 H100 for 20 + 60 hours. If the released weights fit your cameras it becomes interesting; not checked. **Maturity: promising, heavy.** Addresses the failure directly.

## 5. World models and video models

- **What changed.** Models that predict future video and actions together ("world-action models") became a second main line in 2026. Runway released Praxis-1 weights (secondary sources), and LeRobot 0.7.1 (10 Dec) added it.
- **Best open real result found.** OpenWAM, Stanford, 2026, [2610.07922](https://arxiv.org/abs/2610.07922): dual-arm Franka, 3 tasks, 180 to 200 demos each, 36 to 50 trials: 92.1% mean (MEASURED, own evaluation, no VLA baseline in that table). Pretraining used over 10,000 hours of video. It uses **relative EEF actions** too.
- **Contrary view.** In FluxVLA's three tables above, FastWAM is below pi0.5 each time.
- **Robustness is not solved.** IndustrialVLA-Bench, 2026, [2609.25562](https://arxiv.org/abs/2609.25562) (sim): all six models score 96.5 to 98.1% on clean LIBERO. Under visual and layout changes pi0.5 keeps 85.3%, GR00T N1.7 75.1%, FastWAM 70.7%.
- **For you:** no unseen-place evidence at your scale, and the training does not fit 24 GB. **Ignore for now;** look again when GR00T 2 weights appear.

## 6. Human video and teleoperation data

| Source | Setting | Result (MEASURED) | Fit |
|---|---|---|---|
| Li et al., MIT / UIUC, 2026, [2606.06627](https://arxiv.org/abs/2606.06627) | Real, 6 tasks, 28 h of human video with accurate 3D hands | With 150 robot demos per task 12.0 to 41.7%; with 500, 53.6 to 66.1% | Demo range matches, but needs triangulated hand labels |
| ReWeight, 2026, [2609.13851](https://arxiv.org/abs/2609.13851) | Real, pi0.5, 4 tasks, human demos of the same tasks | Robot only 40.0%; best baseline 55.0%; selected and weighted human data 68.8% | Post-training used 2 H100 |
| EgoStudy, 2026, [2611.30490](https://arxiv.org/abs/2611.30490) | Sim success after human-video pretraining | VLA 38.3 to 43.8% | Small gain |

**Reading (OPINION):** the easiest way to use human video is a base model that already contains it. GR00T N1.7 is pretrained on 20,000 h (CLAIMED by NVIDIA). **Maturity: promising; high effort to do yourself.**

## 7. Corrections, residuals and real-world RL

| Source | Setting | Result (MEASURED) | Cost |
|---|---|---|---|
| Dex-DAgger, NVIDIA, Dec 2026, [2612.10550](https://arxiv.org/abs/2612.10550) | Real, 6 dexterous tasks, 50 to 80 base demos, 20 trials per criterion | **20 corrections: 0.29 to 0.69. 20 more plain demos: 0.30** | One round. Special glove; plain takeover did worse, and on one stage fell below the base policy |
| UniSteer, 2026, [2605.10821](https://arxiv.org/abs/2605.10821), Table 1 | Real, pi0, 30 demos per task, frozen policy; **unseen places**, 4 trials x 3 tasks | Base 0/12, simple corrections (DAgger) 8/12, UniSteer 12/12 | 45 to 60 min of training per position task, A100 |
| AIMS-VLA, Dec 2026, [2612.08215](https://arxiv.org/abs/2612.08215), Table S6 | Real Franka, pi0.5, 50 base demos, 4 tasks, **30 held-out places** x 3 runs | Base 19.7%. LoRA on 30 new demos 42.8%. AIMS 71.9% with 5.8 new demos and 13 test placements | Needs an object detector, calibration, many short robot runs |
| Object-centric residual RL, Microsoft, 2026, [2606.18953](https://arxiv.org/abs/2606.18953) | Real, 5 tasks, 30 demos, 20 trials; small correction network trained in sim on object pose | 42 to 76%. pi0.5 pick and place: no change (17/20) | Sim copy of the task plus live 6D pose tracking |
| DEPO, Dec 2026, [2612.15351](https://arxiv.org/abs/2612.15351) (abstract and setup read) | Real, 2 contact tasks, 50 demos, changed scene | Near 0 to 96.7% in 75 min; 73.3% in 54 min | RL on the robot |
| FIND, 2026, [2609.32069](https://arxiv.org/abs/2609.32069) | Real, 8 tasks, frozen pi0.5 plus residual RL | 55 to 71.9%; 456 episodes in 6 h with 30 human resets | One RTX 4090 |

- **Where they disagree.** Dex-DAgger: plain extra demos did nothing. AIMS: 30 new demos took unseen places from 19.7 to 42.8%. Likely reason (OPINION): Dex-DAgger's extra demos repeated known conditions, AIMS's were taken at new places. **Record where the policy fails, not more of the same.**
- **Limits.** UniSteer's unseen-place cells have 4 trials each. Dex-DAgger is one lab with multi-finger hands. None of these used SmolVLA.
- **Maturity:** corrections usable now; residual and noise steering promising; full real-world RL lab level for a small team. **Addresses the failure directly.**

## 8. Evaluation practice

- **Score by stage, on the robot.** DuoBench does this with Wilson intervals. The grasp was the bottleneck in 17 of 33 task-policy pairs (sim).
- **Blind A/B tests.** RoboArena, 2025, [2506.18123](https://arxiv.org/abs/2506.18123): 612 double-blind paired comparisons at 7 universities. I could not open the live leaderboard.
- **Test held-out places as their own group.** AIMS uses 30 per task. Your 14 held-out episodes sit 9 to 19 px from a training place, so they cannot show this failure.
- **Noise.** NVIDIA's own README reports 5 to 6% variance between identical runs.
- **Trials needed (DERIVED, 80% power, 5% two-sided):** 30 to 70% needs 24 per policy; 50 to 70% needs 93.

## 9. What ships and what is marketing

| Case | Who reports it | What is known | Level |
|---|---|---|---|
| Nomagic picking robots at Brack.Alltron, May and July 2026 ([release](https://nomagic.ai/news/nomagic-and-brack-alltron-expand-partnership-to-include-vision-language-action-systems-in-production/), [Fortune](https://fortune.com/2026/07/08/nomagics-new-ai-lab-headed-by-former-google-deepmind-researcher-claims-success-in-early-deployment-of-ai-brain-for-warehouse-robots/)) | Vendor; the customer confirms use | Robot-caused interventions "roughly halved"; no baseline given. "Our VLAs aren't at 99.9% success on their own yet." Classical software acts as a safety harness | In production, narrow task, not independently measured |
| Humanoid HMND 01 at Siemens Erlangen, Apr 2026 ([Siemens](https://press.siemens.com/global/en/pressrelease/siemens-and-humanoid-bring-physical-ai-factory-floor-deploying-humanoids-industrial)) | Host company | 60 totes per hour, over 8 h uptime, over 90% pick and place | Test; the release does not say which kind of policy ran |
| Figure 02 at BMW Spartanburg ([BMW](https://www.press.bmwgroup.com/global/article/detail/T0458778EN/bmw-group-advances-the-use-of-physical-ai-in-production-with-fig)) | Host company | Supported production of more than 30,000 cars over ten months | Pilot; I found no intervention rate |
| 27 humanoid factory deployments, 1 Dec 2026 ([AOPL tracker](https://aopl.tech/blog/humanoid-robots-in-factories-deployment-tracker-who-is-running-pilots-and-where)) | Secondary tracker | 16 confirmed by the host, 11 only by the maker; 5 commercial, 0 fleet scale | Mostly pilots |
| pi0.7 ([2604.15483](https://arxiv.org/abs/2604.15483)), pi1, Pi API beta | Vendor | pi0.7 on one zero-shot transfer task: 80%, human operators 80.6%. pi1 and API details come from secondary sources only | Service in beta; no independent test found |

**Pattern (OPINION):** what ships is one narrow task, a lot of on-site data, a classical safety layer and human backup. "General" and "zero-shot" are still vendor claims.

## 10. All trends on one page

| Trend | Best evidence | Real? Data scale | Maturity | Cost for you | Addresses the failure? |
|---|---|---|---|---|---|
| fp32 weights in training | Independent author, sim, 500 tries per run | Sim, 454 demos | Now | Very low | Indirect, unknown |
| Relative actions | 3 studies | 2 real, 1 sim; 300 demos in one | Now | Low (joint), medium (EEF) | **Yes** |
| Corrections at failing places | 3 studies | Real, 30 to 80 demos | Now | Medium: robot time | **Yes** |
| GR00T N1.7 as base | FluxVLA tables | Real, demo count not found | Now, with a community repo | Medium | Partly (relative EEF inside) |
| Robot-frame depth image | One study | Real, 320 demos | Promising | High | Likely |
| Edited demos at new places | One study | Real, 1 to 5 demos | Promising | High | **Yes** |
| Noise steering, residual RL | 4 studies | Real, 30 to 50 demos | Promising | High | **Yes** |
| Test-time re-anchoring | One study | Sim only | Lab | Medium | Yes, for one-place demos |
| LoRA or unfreezing, anchoring | Mixed | Real, small cells | Usable | Low to medium | Weak |
| Human video co-training | 2 real studies | 150 to 500 robot demos | Promising | High | Not tested for places |
| World-action models | Own evaluations | Real, 180 to 200 demos | Lab for you | Very high | Not shown |
| New tokenizers or heads | One sim study | Sim | Usable | Medium | No |

## 11. Three things worth trying, ranked

GPU times are DERIVED from your own log (3000 SmolVLA steps in about 30 min, so about 80 min for 8000 steps).

**1. Retrain the baseline with fp32 expert weights.**
- Change: expert weights in fp32, bf16 autocast. Control: your two existing real-only runs, plus a third seed.
- Cost: 3 runs plus 1 control seed, about 5 to 6 GPU hours. Zero robot time.
- Check first that the share of bit-identical weights falls from 29% to near 0.
- Settles it: all fp32 runs better than all bf16 runs at 49 frames, on both days. Below about 0.5 cm is noise.
- STOP: ranges overlap. Keep fp32 anyway, since it is the correct setting, and move on.

**2. Relative actions, on top of 1, with the state hidden 50%.**
- Arms: (a) absolute joint, (b) relative joint, (c) relative EEF. 3 seeds each, all retrained on the new split below: 9 runs, about 12 GPU hours.
- Keep the grippers absolute, and compute the normalization on the relative values.
- **Change the split too:** hold out a whole region of bottle places, not random episodes. Otherwise the failure is not measured. This is why (a) cannot be reused from step 1.
- Settles it: lower hand error in the held-out region for all seeds of (b) or (c).
- STOP: neither beats (a) in the held-out region. Then the limit is data, so go to 3.

**3. One round of 20 corrections at places where the policy fails, on the real robot.**
- First run the best checkpoint at 24 places, 12 of them never recorded, and score each stage. This is also the robot trial your ledger still lists as "not done".
- Then two arms from the same base: + 20 corrected episodes, + 20 plain demos at the same places.
- Take over **early**, and keep the policy's own way of doing the task. In Dex-DAgger, takeovers that switched to another strategy made one stage worse (0.70 to 0.60).
- Cost: about 72 scored trials plus 40 recordings, 2 training runs, and a person at the E-STOP.
- Settles it: 24 trials per arm show a 30 to 70% jump; smaller gains will not be visible.
- STOP: neither arm gains at the unseen places. Then try GR00T N1.7 as the base.

**Next in line:** GR00T N1.7 on 24 GB. **Ignore for now:** world-action models, new tokenizers, own human-video pretraining, full real-world RL.

## 12. Unknown, contested, not opened

- **No paper found tests SmolVLA at unseen places on a real dual-arm robot with about 80 demos.** The closest are 2509.18644 (pi0, 300 demos) and 2612.08215 (pi0.5, 50 demos, one arm). GUESS: relative actions give you a real but smaller gain than 0 to 0.58, because your places already vary.
- The bf16 effect on a real robot is not measured anywhere I found.
- Almost all 2026 sources are preprints or self-reported. I found no independent reproduction of the key numbers.
- **Not opened:** Physical Intelligence's site (HTTP 429), the RoboArena live leaderboard (404), NVIDIA's GR00T 2 page, Praxis-1 primary pages.
- **Read through a summarising tool:** LeRobot release notes, AWS policy table, the gr00t-bonsai results, Siemens, Nomagic, Fortune, AOPL, the N2 status page. The openpi and GR00T README lines on precision and actions were re-checked in the raw files.

## 13. Coverage

About 45 papers downloaded. **Read in the relevant sections and tables:** 2610.31859, 2509.18644, 2612.08215, 2612.22954, 2607.06403, 2610.20429, 2607.11498, 2611.37830, 2609.17210, 2606.11901, 2612.10550, 2605.10821, 2512.19402, 2606.06627, 2607.13429, 2611.23676.
**Abstract plus targeted lines only:** 2612.15351, 2609.32069, 2606.18953, 2609.13851, 2611.30490, 2610.07922, 2609.25562, 2505.23705, 2506.18123, 2604.15483, and the survey 2611.18372 (used for orientation, not cited for numbers).
**Skimmed, not used:** 2607.02322 (camera motion), 2610.13943, 2611.05667, 2611.26161, 2606.08530, 2602.19710, 2602.10109, 2606.19586, 2609.21112, 2612.14646, 2607.07101.

**Other links:** [openpi](https://github.com/Physical-Intelligence/openpi), [Isaac-GR00T](https://github.com/NVIDIA/Isaac-GR00T), [GR00T FAQ](https://github.com/NVIDIA/Isaac-GR00T/blob/main/FAQ.md), [gr00t-bonsai](https://github.com/hly000/gr00t-bonsai), [LeRobot releases](https://github.com/huggingface/lerobot/releases), [AWS policy table](https://github.com/aws-samples/sample-lerobot-policy-finetuning-on-sagemaker/blob/main/docs/POLICIES.md), [N2 status](https://physicalailab.io/en/nvidia-groot-n2-vs-n17/).
No project or personal details were sent to any search service. No repository file was changed.
