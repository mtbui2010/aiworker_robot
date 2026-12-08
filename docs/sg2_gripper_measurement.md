# SG2 gripper angles measured on the robot (2026-12-09)

What was done: one gripper at a time, in small slow steps, a `control_msgs/FollowJointTrajectory` goal for the single joint
`gripper_l_joint1` / `gripper_r_joint1` (a partial goal, `allow_partial_joints_goal: true`) to the ROBOTIS controllers
`/arm_l_controller` and `/arm_r_controller` (the gripper is the 8th joint of each arm controller), robot `ffw-SNPR48A1136`, ROBOTIS ai_worker 2.2.8,
nothing in the gripper. After every step the real motion service (`GET /state`) was read: the opening it reports is computed from the joint angle by
the profile's linear map (0 rad = 107.6 mm, 1.1 rad = 0 mm), so it repeats the angle, it is not an independent measurement of the gap.

| gripper | goals (rad, seconds) | every goal | angle reached |
|---|---|---|---|
| left | 0.3/4, 0.6/4, 0.9/4, 1.0/3, 1.1/3, back to 0.005/5 | SUCCEEDED | 0.3, 0.6, 0.9, 1.0, 1.1; opened again to 0.005 |
| right | 0.4/4, 0.8/4, 1.1/4, back to 0.005/5 | SUCCEEDED | 0.4, 0.8, 1.1; opened again to 0.005 |

Measured: the angle range 0.005 to 1.1 rad is reachable on both grippers with nothing blocking, and the position feedback follows the command in
every step; the resting (open) angle is about 0.005 rad. This is what the profile's `joint_at_open_rad` (0.0) and `joint_at_closed_rad` (1.1) state.

NOT measured: the physical gap between the fingers (no ruler was used): 107.6 mm open is the RH-P12-RN figure of the ROBOTIS hardware page; 0 mm at
1.1 rad is the URDF's own number. With an object in the gripper the closing stops earlier: the real service still drives to the commanded angle.
