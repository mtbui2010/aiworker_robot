"""Closed-loop evaluation of trained policies in the handover scene.

The sim process (a Python with mujoco) renders the three robot cameras and reads the joints, a policy process (the
LeRobot Python, policy_server.py) answers with action chunks, the real vla_bin client code turns them into joint
commands, the sim follows with a joint lag and the existing judge scores the run. The policy process gets images,
joint state and the task text only: never the judge, never the scene. Run: python sim/handover/eval/run.py --help
"""
