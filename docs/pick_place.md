# find, pick, place (simulation)

Needs the scene server with `MOTION=1` (docs/motion_sim.md).

- `find::inputs=cube,cylinder`: positions from the scene server's `/scene` (`source: sim_ground_truth`, not vision).
  Names are the `pick_*` bodies, with or without the prefix. Orientation is not reported (assumed zero).
- `pick::inputs=cube` (`arm=auto|left|right`, `approach`, `lift_height`, `pitch=auto|0..90`): stance (a robot with a lift:
  pose `pick_ready`, lift at the bottom; without a lift: `ready`), open, above, down, close, lift, wait `hold_check_s`, check.
  `grasp_succeed` = a close command stopped short on something (`arm=auto` asks both hands). When the way down fails,
  pick goes back above before the next tilt; when that fails too it stops there.
- `place::inputs=cube>>cylinder` or `place::inputs=0.65,0.15,0.74`: needs a full hand. `x,y,z` = where the centre of
  the object should end up; an object name = on top of it. `object>>` names what is held; place never picks it up.
  The release height follows where the held object is seen to hang, when that is near the aimed grasp.
- Numbers and their sources: `aiworker_robot/configs/grasp.json` (object sizes follow the scene files).

## Grasp geometry (assumptions)
- Top-down is tried first, then 30/45/60/75 deg forward tilt: the scene items are too far ahead for a straight-down wrist.
- The tool point goes to the object's centre, raised for objects taller than the finger depth, and shifted forward
  when tilted so that the finger pads (behind the tool point) meet the object.
- The fingers close along base y. Items are assumed upright and axis aligned, with free space on both sides.

## Measured: MuJoCo physics, through the API, one fresh world per row, judged from the simulator's item positions
Place spots were chosen by hand next to the start position; a pick takes about 60 s of wall time, a place 6-10 s.

| Scene | Object | Pick | Place (xy error) |
|---|---|---|---|
| workbench_pick_place | cube | yes | yes, 9 mm |
| workbench_pick_place | cylinder | yes | yes, 5 mm |
| workbench_pick_place | block (0.6 kg) | no: slides out of the fingers after the lift (reported) | - |
| bin_sorting | red_cyl_1 | yes | yes, 4 mm |
| bin_sorting | red_cyl_2 | yes | yes, 11 mm |
| bin_sorting | blue_box_1 | yes | yes, 0 mm |
| bin_sorting | blue_box_2 | yes | no at (0.80, -0.22): way down stops short, still holding (reported); yes at (0.80, -0.12) and (0.72, -0.22) |
| shelf_to_cart_box | tote, load | refused before moving: wider than the gripper | - |

Two more targets are out of reach and refused before moving ("joint jump" / "no joint values"), still holding: the cube
onto the cylinder, and red_cyl_1 into the red bin at (0.65, 0.45).

## Limits
- Closing on a low object presses the fingers onto the table and lifts the hand about 2 cm.
- `init_arm` ends in `ready` at lift -0.1 (clear of every scene). Re-measured 2026-12-04 with that pose: init_arm done
  on all three scenes, before a pick and after a place (with the old lift -0.3 it was aborted on the two bench scenes).
  After `lift lowest` with the arms at `ready` on `shelf_to_cart_box` it stays aborted (`arm_r_joint4` short), as before.
- The table above is older than the unified service. Re-run 2026-12-04: cube, red_cyl_1, red_cyl_2 picked and placed
  (7, 7, 10 mm); block, blue_box_1, blue_box_2 fail at the grip close (`aborted`), and cylinder to (0.75, -0.02) fails
  above the target. These four fail with the same words at the old lift -0.3: not caused by the ready pose, not fixed.
- Without gravity compensation the tool sagged 19-43 mm and the cube was missed. What a hand carries is not compensated.
- `tote` and `load` need two arms or a wider gripper. No obstacle avoidance, no force or contact sensing.
