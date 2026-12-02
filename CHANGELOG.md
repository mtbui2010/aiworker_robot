# Changelog

## cam-overview branch: live ROS 2 camera streams (not merged)

- The scene server publishes `head_cam`, `wrist_l_cam`, `wrist_r_cam`, `overview` as `sensor_msgs/Image` (rgb8, 640x480) on
  `/aiworker/<camera>/image_raw` at 10 Hz (`AIWORKER_CAMERA_HZ`); topic names and rate are data in
  `aiworker_robot/configs/camera_topics.yaml` (source: assumed). OFF-safe: without rclpy it serves HTTP only and logs one line.
- `site.camera_connections()` declares `ros_topic` camera connections (kcare shape, decode `robot_agent.connect.ros.codecs:decode_imgmsg`);
  `kind='http'` keeps the old on-demand shape. `python -m aiworker_robot.serve --camera-kind auto|ros_topic|http`: auto = ros_topic
  when rclpy imports, else http.
- `run_scene.sh` sources the ROS release for both servers and sets `ROS_DOMAIN_ID` / `RMW_IMPLEMENTATION` from `sim/docker/ros/<distro>.env`.
- `scene_loader.CachedRenderer`: one long-lived renderer for the ROS thread (a new renderer costs ~200 ms, a frame ~1 ms; measured in
  the humble container). With a renderer per frame the topics ran at 1.5 Hz and the physics at 0.115x real time.
- Real run (container aiworker_sim_humble, domain 51, scene 9211, API 8211): reliable subscriber 10.0 Hz on all four topics (10 s);
  physics 0.92x real time (0.97x without the publisher); `/connects` four `ros_topic`, `is_camera`, `connected`; `/ws/camera/<id>`
  10.2 fps per camera over 5 s with no capture request. `ros2 topic hz` (best-effort subscriber) showed only 1-3 Hz: frames of
  921 KB are dropped as a whole on the best-effort path.
