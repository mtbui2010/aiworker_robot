# find, pick, place (simulation)

- `find::inputs=cube,cylinder`: positions from the scene server's `/scene` (`source: sim_ground_truth`, not vision).
  Names are the `pick_*` bodies, with or without the prefix. Orientation is not reported (assumed zero).
- `pick::inputs=cube` (`arm=auto|left|right`, `approach`, `lift_height`, `pitch=auto|0..90`): ready, open, above, down,
  close, lift, check. `grasp_succeed` = the gripper joint stopped between open and closed.
- `place::inputs=cube>>cylinder` or `place::inputs=0.65,0.15,0.74`: needs a full hand. `x,y,z` = where the centre of
  the object should end up; an object name = on top of it. `object>>` names what is held; place never picks it up.
- Numbers and their sources: `aiworker_robot/configs/grasp.json` (object sizes follow the scene files).

## Grasp geometry (assumptions)
- Top-down is tried first, then 30/45/60/75 deg forward tilt: the scene items are too far ahead for a straight-down wrist.
- The tool point goes to the object's centre, raised for objects taller than the finger depth, and shifted forward
  when tilted so that the finger pads (behind the tool point) meet the object.
- The fingers close along base y. Items are assumed upright and axis aligned, with free space on both sides.

## Limits (offline check: MuJoCo physics with stand-in motion code, gravity compensated, lift -0.2 m)
- Without gravity compensation the tool sagged 19-43 mm and the cube was missed.
- On the workbench only `cube` is within reach where it starts; `cylinder` and `block` worked after being moved closer.
- At lift -0.3 the `ready` hands start inside the bench; in bin_sorting they are inside the bins at -0.2 as well.
- The `ready` hand is lower than the object tops: moving back to it knocked over a just placed block.
- `tote` and `load` are wider than the gripper and are refused. No obstacle avoidance, no force or contact sensing.
