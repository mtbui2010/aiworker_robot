"""The REAL robot motion service: the protocol of the sim scene server, backed by ROS 2, behind a safety layer.

Skills reach the robot only through skills/_motion_client.py (HTTP, AIWORKER_SCENE_URL); this package answers
there. It starts DISARMED. `python -m aiworker_robot.real --port 9010` runs it; docs/real_robot.md says how.
Importing the package loads no ROS: rclpy is imported only when a Ros2Link is opened.
"""
