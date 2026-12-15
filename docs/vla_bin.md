# vla_bin: the trained pi0.5 policy on the SG2 (2026-12-16)

`aiworker_robot/skills/vla_bin.py` is the client side of the policy fine-tuned on `sg2_bin_v3` (40 episodes, prompt `bin the bottle`,
16-D absolute joint targets at 15 Hz). The policy runs in a vlaserve server; the skill uses vlaserve's own client
(`PolicyClient`, `ChunkExecutor`), found as an installed package or in the checkout next to this repo (`AIWORKER_VLASERVE_DIR`).
vlaserve is NOT in this repo's requirements (`tests/test_requirements.py` forbids it).

## Use
1. Start the server (GPU about 10 GB, first load takes a few minutes; the aliases are in `~/.config/vlaserve/`):

       cd ../vlaserve && HF_HOME=/media/cwroh-b/ws/ft/hf HF_HUB_OFFLINE=1 \
         /media/cwroh-b/ws/ft/lerobot05/bin/python -m vlaserve.cli serve sg2-bin --port 11450

   That Python needs `msgpack fastapi uvicorn[standard]` besides LeRobot 0.6.1 (installed 2026-12-16).
2. Call the skill as a plan step:

       vla_bin::bin the bottle                   moves both arms; execute is True by default, someone holds the E-STOP
       vla_bin::inputs="bin the bottle", execute=False   dry run: reads, asks the policy, sends nothing
       vla_bin::inputs="bin the bottle", seconds=20      cap of the run (default 30 s, at most 120 s)

   robot_agent passes the text after `::` as `inputs`: the bare form works only when it is the whole step. With `execute=` or
   `seconds=` write `inputs="..."` (a bare `bin the bottle, execute=False` would be read as one prompt and refused).

   The server address and model come from the AI card `vla_bin` (Connections -> AI; declared in `configs/tasks.py`
   `AI_CARDS_ALL`, default `http://127.0.0.1:11450`, model `sg2-bin`) when an agent runs the skill; a missing or switched-off
   card stops the skill before any server is asked. A bare script or test uses `AIWORKER_VLASERVE_URL` or `CONFIG['url']`.

## What it checks before and while it moves
- The prompt must be `bin the bottle` (the only one in `meta/tasks.parquet`); anything else is refused.
- The served policy must have `state_dim` and `action_dim` 16.
- A real run needs both arms within 0.15 rad of the range of the 40 start poses (`CONFIG['start_min'/'start_max']`).
- Every action is cut to 1.0 rad/s (arms) or 3.0 rad/s (grippers); a target more than 0.6 rad from an arm joint stops the run.
- The agent's Stop ends the run with code `cancelled`; the arms keep their last target.

## Not done: the robot side
`RosIO` (cameras in, joint targets out) refuses with "not configured" until `CONFIG['cameras']` and `CONFIG['command_topics']`
are filled from the running robot (controller and topic names of the SG2 are unknown; the robot was off). The skill is
not in `real_pack.py` or the manifest yet, so no button or plan can reach it before that.

## Measured 2026-12-16 (offline, no robot)
- Served checkpoint `010000`: chunk 50 x 16; server time about 195 ms per chunk (first call 610 ms); GPU 9.7 GB.
- Replay of 3 training episodes (12 frames): mean absolute error against the leader actions 0.050 rad over the chunk,
  0.086 for "hold still"; over the first second 0.039 against 0.042. These episodes were trained on and there is no
  validation set, so this shows the serving path works, not that the policy can bin a bottle.
- The skill against the live server with a fake robot (blank frames): 4 chunks in 6 s, no stalls, round trip 201 ms.
