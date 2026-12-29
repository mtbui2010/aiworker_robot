"""The REAL robot motion service: the protocol of the sim scene server, backed by ROS 2, behind a safety layer.

Skills reach the robot only through skills/_motion_client.py; this package answers there, inside the API process
(inproc.py, AIWORKER_MOTION) or as a server over HTTP (`python -m aiworker_robot.real --port 22020`). It starts DISARMED;
docs/real_robot.md says how.
Importing the package loads no ROS: rclpy is imported only when a Ros2Link is opened.
"""
