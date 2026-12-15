# Ghi dữ liệu thật hai tay cho pi0.5 trên AI Worker FFW-SG2
# Recording real two-arm data for pi0.5 on the AI Worker FFW-SG2

Trang này là hướng dẫn từng bước để bạn tự ghi dữ liệu huấn luyện thật cho pi0.5: người đeo tay điều khiển (leader) làm mẫu, hai tay robot (follower) làm theo, ta ghi lại.

<sub>*This page is a step-by-step user guide for recording real training data for pi0.5: a person wears the leader arms, the two robot arms (followers) copy the motion, and we record it.*</sub>

**Trạng thái trung thực / Honest status.** Cập nhật 2026-12-15: đã ghi 40 episode thật trên SG2, xuất sang LeRobot v3 và chạy huấn luyện pi0.5 thật bằng LeRobot 0.6.1 (mục 16 và 17). **Chưa** có kết quả huấn luyện cuối, chưa có kiểm định trên episode giữ lại, chưa thử chính sách trên robot (`not measured / not done`). Các mục 2-10 vẫn là hướng dẫn viết trước khi ghi; nơi nào thực tế khác thì đã sửa tại chỗ. Mỗi bước còn ghi "chưa chạy trên robot thật" là bước chưa được kiểm lại. Các sự kiện về phần cứng lấy từ tài liệu và mã nguồn công khai của ROBOTIS, đọc ngày 2026-12-07 (bản `main`); robot của bạn có thể chạy bản cũ hơn (xem bảng ở mục 15).

<sub>*Updated 2026-12-15: 40 real episodes were recorded on the SG2, exported to LeRobot v3, and a real pi0.5 training was started with LeRobot 0.6.1 (sections 16 and 17). There is **no** final training result, no held-out validation and no robot test yet (`not measured / not done`). Sections 2-10 are still the guide written before recording; where reality differed it is corrected in place. A step that still says "not yet run on the real robot" has not been re-checked. The hardware facts come from ROBOTIS' public docs and code, read on 2026-12-07 (`main`); your robot may run an older image (see the table in section 15).*</sub>

Ba từ cần biết / Three words to know:

- **leader**: tay điều khiển đeo trên người, có bộ mã hóa (encoder) ở mỗi khớp. Góc của nó là *hành động* (action) ta ghi.<br><sub>*the wearable arms with an encoder in every joint; their angles are the recorded action.*</sub>
- **follower**: hai tay của robot, đi theo leader. Góc đo được của chúng là *trạng thái* (state).<br><sub>*the robot's two arms that follow the leader; their measured angles are the state.*</sub>
- **episode**: một lần làm trọn vẹn một việc, từ Record đến Stop.<br><sub>*one complete attempt at the task, from Record to Stop.*</sub>

## 1. Bức tranh chung / The big picture

Chuỗi việc là: lắp và hiệu chỉnh leader, bật robot, ghi 50 episode cho mỗi việc, làm sạch, xuất sang LeRobot v3, kiểm nhanh, chạy thử huấn luyện 10 bước (mục 13), huấn luyện thật (mục 17), rồi giao cho agent `vla-finetune` huấn luyện thật. Bước ghi dùng `robot_teleop` (profile `ffw_sg2_pi05`); phần "tay làm theo leader" là của ROBOTIS, ta không viết lại.

<sub>*The chain is: put on and calibrate the leader, start the robot, record 50 episodes per task, clean, export to LeRobot v3, a quick check, a 10-step training smoke run (section 13), the real training (section 17), then hand over to the `vla-finetune` agent for the real training. Recording uses `robot_teleop` (profile `ffw_sg2_pi05`); the "arms follow the leader" part is ROBOTIS' and we do not rewrite it.*</sub>

Các quyết định đã chốt (2026-12-08) / Decisions already taken:

| Mục<br><sub>*Item*</sub> | Giá trị<br><sub>*Value*</sub> |
|---|---|
| Robot | FFW-SG2: 2 tay, kẹp song song, trục nâng, đầu, đế swerve<br><sub>*two arms, parallel grippers, lift, head, swerve base*</sub> |
| Thiết bị | tay leader đeo (ROBOTIS), leader-follower do stack của ROBOTIS xử lý<br><sub>*wearable leader arms, leader-follower handled by ROBOTIS' stack*</sub> |
| Định dạng<br><sub>*Format*</sub> | LeRobot v3, huấn luyện bằng `lerobot-train --policy.type=pi05` của LeRobot 0.6.1 (không dùng openpi); cài đặt ở mục 16<br><sub>*trained with LeRobot 0.6.1's pi05, not openpi; install in section 16*</sub> |
| Tốc độ<br><sub>*Rate*</sub> | 15 fps (camera chạy 15 fps)<br><sub>*the cameras run 15 fps*</sub> |
| Camera | `head`, `wrist_l`, `wrist_r` |
| `observation.state` | 16 số theo thứ tự ROBOTIS: `arm_l_joint1..7, gripper_l_joint1, arm_r_joint1..7, gripper_r_joint1`<br><sub>*16 floats in ROBOTIS order*</sub> |
| `action` | góc tuyệt đối của leader, 16 số, cùng thứ tự<br><sub>*absolute leader angles, 16 floats, same order*</sub> |
| Thân robot<br><sub>*Body*</sub> | trục nâng và đầu (`lift_joint, head_joint1, head_joint2`) ghi riêng trong luồng `body`, không nằm trong `action`<br><sub>*lift and head go in a separate `body` stream, not in `action`*</sub> |
| Việc đầu tiên<br><sub>*First task*</sub> | "pick an object into a box", 50 episode mỗi việc (ví dụ, bạn đổi được)<br><sub>*50 episodes per task; an example you can change*</sub> |

Mã khai báo: `variants/ffw_sg2_pi05.yaml` chỉ là khai báo tối thiểu (`status: skeleton`, sim không chạy được); mọi sự kiện thu dữ liệu (topic, tên khớp, fps) nằm trong `robot_teleop` ở `profiles/ffw_sg2_pi05.yaml`. Variant mặc định của sim vẫn là `ffw_bg2`.

<sub>*The variant file is only a minimal declaration (`status: skeleton`, the sim cannot run it); every data-collection fact (topics, joint names, fps) lives in robot_teleop `profiles/ffw_sg2_pi05.yaml`. The sim's default variant stays `ffw_bg2`.*</sub>

## 2. Phần cứng / Hardware

Robot là FFW-SG2 (ảnh bên dưới: đầu có camera ZED Mini, hai tay 7 khớp kèm kẹp, trục nâng, đế swerve; nút dừng khẩn cấp đỏ nằm trên mặt đế). Leader là bộ tay đeo của ROBOTIS: một khung đeo lưng với hai tay nhiều khớp, người điều khiển cầm tay cầm có cò (trigger) để điều khiển kẹp.

<sub>*The robot is the FFW-SG2 (photo below: head with the ZED Mini camera, two 7-joint arms with grippers, lift, swerve base; the red emergency-stop button is on the top of the base). The leader is ROBOTIS' wearable arm set: a back frame with two multi-joint arms; the operator holds a handle with a trigger that drives the gripper.*</sub>

![The FFW-SG2 robot: head, two arms with grippers, lift column and swerve base](img/ffw_sg2.jpg)

![The wearable leader arms worn on the back, with the handles held in the hands](img/leader_wearable.jpg)

Bố trí kỹ thuật (đọc từ tài liệu ROBOTIS, chưa kiểm trên robot của bạn): leader là hai chuỗi Dynamixel nối USB (FTDI) vào PC của robot (Jetson AGX Orin), thiết bị `/dev/left_leader` và `/dev/right_leader`, chạy qua `ros2_control`. Vậy "leader chưa nối ROS" nghĩa là: cắm USB của leader vào PC robot rồi chạy bring-up của ROBOTIS. Camera: đầu ZED Mini 1280x720, hai cổ tay RealSense D405 640x480, đều 15 fps (mặc định từ ffw_bringup 2.3.5; bản cũ hơn có thể khác). Chưa chạy trên robot thật.

<sub>*Technical layout (from ROBOTIS docs, not checked on your robot): the leader is two Dynamixel chains on USB (FTDI) into the robot PC (Jetson AGX Orin), devices `/dev/left_leader` and `/dev/right_leader`, run by `ros2_control`. So "the leader is not connected to ROS" means: plug the leader USB into the robot PC and launch ROBOTIS' bring-up. Cameras: head ZED Mini 1280x720, two wrist RealSense D405 640x480, all 15 fps (default since ffw_bringup 2.3.5; older images may differ). Not yet run on the real robot.*</sub>

## 3. Đeo và hiệu chỉnh leader / Wearing and calibrating the leader

Làm theo trang ROBOTIS về leader và bring-up teleop (docs.robotis.com, mục AI Worker > Quick start > In-depth guide > "CLI bringup teleoperation"; mục Hardware specification). Điều ta biết từ mã: cấu hình leader không có tệp hiệu chỉnh riêng cho từng khớp; điểm không (zero) là điểm không của Dynamixel cộng danh sách `left_offsets`/`right_offsets`, và chỉ kẹp có độ lệch 0.3 rad. Vì vậy nếu bạn đặt lại điểm không của leader thì mọi `action` đổi theo: ghi lại ngày và bản offset cho từng buổi ghi (xem mục 9).

<sub>*Follow ROBOTIS' pages on the leader and the teleop bring-up (docs.robotis.com, AI Worker > Quick start > In-depth guide > "CLI bringup teleoperation"; Hardware specification). What we know from the code: the leader config has no per-joint calibration file; the zero is the Dynamixel zero plus the `left_offsets`/`right_offsets` list, and only the gripper has an offset (0.3 rad). So if you re-zero the leader, every `action` changes: note the date and the offsets for each recording session (see section 9).*</sub>

Tư thế đeo: chưa có thông số ROBOTIS nào tôi đã đọc về chiều cao khung hay cách chỉnh dây; hãy theo hướng dẫn in kèm bộ leader. Chưa chạy trên robot thật.

<sub>*Fit: I did not read any ROBOTIS figure on frame height or strap adjustment; follow the instructions that come with the leader. Not yet run on the real robot.*</sub>

## 4. Khởi động robot / Starting the robot

ROBOTIS dùng ROS 2 Jazzy với `rmw_zenoh_cpp`, domain 30. Đường ngắn nhất theo tài liệu (trong container robot): chạy `ros2 run rmw_zenoh_cpp rmw_zenohd`, rồi `ros2 launch ffw_bringup ffw_sg2_ai.launch.py` (follower, và leader sau 30 giây); hoặc chạy follower trước rồi `ffw_lg2_leader_ai.launch.py`. Hai chế độ khác nhau cần phân biệt: ta chỉ ghi ở **chế độ 1** (góc khớp của leader đi thẳng tới follower); chế độ 2 (`relative_pose`, theo tư thế đầu tay) lấy lệnh từ IK nên `action` không còn là góc leader.

<sub>*ROBOTIS uses ROS 2 Jazzy with `rmw_zenoh_cpp`, domain 30. The shortest path from the docs (inside the robot container): run `ros2 run rmw_zenoh_cpp rmw_zenohd`, then `ros2 launch ffw_bringup ffw_sg2_ai.launch.py` (follower, and the leader 30 s later); or start the follower first, then `ffw_lg2_leader_ai.launch.py`. Two modes must be told apart: we record only in **mode 1** (the leader's joint angles go straight to the follower); mode 2 (`relative_pose`, end-effector pose) takes its command from IK, so the `action` is no longer the leader's joint angles.*</sub>

**Jazzy/Zenoh và recorder Humble.** `robot_teleop` hiện chạy trong container Humble với DDS (như kcare), nên nó sẽ **không thấy** các topic này nếu để nguyên. Hai cách: chạy recorder trong môi trường Jazzy với `RMW_IMPLEMENTATION=rmw_zenoh_cpp` và `ZENOH_CONFIG_OVERRIDE` đặt theo trang "external ROS 2 communication" của ROBOTIS; hoặc chạy ngay trong container của robot. Lệnh: `ROS_DISTRO_NAME=jazzy ROS_EXTRA_ENV="export RMW_IMPLEMENTATION=rmw_zenoh_cpp ..." PROFILE=ffw_sg2_pi05 scripts/teleop.sh up` (profile `profiles/ffw_sg2_pi05.yaml` không có phần servo nên chỉ recorder chạy: không SpaceMouse, không MoveIt servo; `scripts/teleop.sh plan` cho biết cái gì sẽ chạy; xem `robot_teleop` `docs/usage.md` mục "Two arms" và `docs/raw_data.md` mục "Two arms (ffw_sg2)"). Chưa chạy trên robot thật và chưa thử Jazzy/Zenoh.

<sub>***Jazzy/Zenoh versus the Humble recorder.** robot_teleop today runs in a Humble container with DDS (like kcare), so left as it is it will **not see** these topics. Two ways: run the recorder in a Jazzy environment with `RMW_IMPLEMENTATION=rmw_zenoh_cpp` and `ZENOH_CONFIG_OVERRIDE` set per ROBOTIS' "external ROS 2 communication" page; or run it inside the robot's own container. Command: `ROS_DISTRO_NAME=jazzy ROS_EXTRA_ENV="export RMW_IMPLEMENTATION=rmw_zenoh_cpp ..." PROFILE=ffw_sg2_pi05 scripts/teleop.sh up` (the profile `profiles/ffw_sg2_pi05.yaml` has no servo section, so only the recorder starts: no SpaceMouse, no MoveIt servo; `scripts/teleop.sh plan` shows what will run; see robot_teleop `docs/usage.md` section "Two arms" and `docs/raw_data.md` section "Two arms (ffw_sg2)"). Not yet run on the real robot and Jazzy/Zenoh not tried.*</sub>

Bài kiểm "tổng kê topic" trước khi ghi (10 phút, có người đứng cạnh robot): `ros2 topic hz` và `ros2 topic echo --once` cho chín topic sau; **dừng lại** nếu thiếu topic leader.

<sub>*"Topic census" before recording (10 min, a person next to the robot): `ros2 topic hz` and `ros2 topic echo --once` for the nine topics below; **stop** if the leader topics are missing.*</sub>

| Topic | Nội dung / Content |
|---|---|
| `/leader/joint_trajectory_command_broadcaster_left/raw_joint_trajectory` (và `_right`) | góc leader thô cộng offset (kẹp +0.3), `header.stamp` = 0, chỉ phát khi teleop đang bật<br><sub>*raw leader angles plus offsets (gripper +0.3), stamp 0, published only while teleop is on*</sub> |
| `/leader/joint_trajectory_command_broadcaster_left/joint_trajectory` (và `_right`) | đầu ra đã lọc của Cyclo, thứ follower nhận; ROBOTIS ghi đây làm `action`<br><sub>*Cyclo's filtered output, what the follower receives; ROBOTIS records this as `action`*</sub> |
| `/joint_states` | trạng thái follower<br><sub>*follower state*</sub> |
| `/zed/zed_node/left/image_rect_color/compressed` | camera đầu<br><sub>*head camera*</sub> |
| `/camera_left/camera_left/color/image_rect_raw/compressed` (và `/camera_right/...`) | camera cổ tay<br><sub>*wrist cameras*</sub> |

Ta ghi **cả hai** luồng leader (thô và đã lọc) và xuất từ luồng đã lọc theo mặc định; cách đổi sang luồng thô nằm ở mục 9. Tên topic chính thức nằm trong profile, không nằm ở trang này.

<sub>*We record **both** leader streams (raw and filtered) and export from the filtered one by default; how to switch to the raw one is in section 9. The official topic names live in the profile, not on this page.*</sub>

## 5. An toàn / Safety

Chưa chạy trên robot thật; các quy tắc dưới đây là quy tắc làm việc của ta, đọc cùng sổ tay an toàn của ROBOTIS.

<sub>*Not yet run on the real robot; the rules below are our working rules, to be read together with ROBOTIS' own safety manual.*</sub>

- Luôn có **hai người**: một người đeo leader, một người đứng cạnh nút dừng khẩn cấp (nút đỏ trên mặt đế, xem ảnh ở mục 2) và nhìn robot, không nhìn màn hình.<br><sub>*Always **two people**: one wears the leader, one stands by the emergency-stop button (red, top of the base, see the photo in section 2) and watches the robot, not the screen.*</sub>
- Người đeo đứng ở chỗ thấy cả hai tay robot; không ai đứng giữa tay robot và vật.<br><sub>*The wearer stands where both robot arms are visible; nobody stands between a robot arm and the object.*</sub>
- Bắt đầu hoặc dừng teleop: **giữ cả hai cò tiến về phía trước 2 giây** (theo tài liệu ROBOTIS). Trước khi bật, tay leader phải ở gần tư thế của follower, nếu không tay robot sẽ nhảy về phía leader (ROBOTIS có chế độ khởi động chậm, `time_from_start`, nhưng vẫn kiểm tra bằng mắt).<br><sub>*To start or stop teleop, **hold both triggers forward for 2 seconds** (per ROBOTIS). Before enabling, the leader must be near the follower's pose, or the robot arms will move toward the leader (ROBOTIS has a slow start, `time_from_start`, but still check by eye).*</sub>
- Nút dừng khẩn cấp vật lý luôn thắng. Nút dừng mềm của bảng điều khiển (topic `/estop/state`) chặn việc bật teleop, nhưng không thay nút vật lý.<br><sub>*The physical emergency stop always wins. The dashboard's software stop (topic `/estop/state`) blocks enabling teleop, but does not replace the physical button.*</sub>
- Trục nâng và đầu cố định cho từng việc; đế đứng yên khi ghi.<br><sub>*Lift and head are fixed per task; the base stays still while recording.*</sub>

## 6. Thẻ Leader trên bảng điều khiển / The Leader card on the dashboard

Thẻ **Leader arms** nằm trong thanh remote control (bấm nút `⏺` cạnh các tab để hiện). Thẻ chỉ **theo dõi** tay leader; việc robot bắt chước tay leader do chính phần mềm của ROBOTIS làm. Thẻ không bao giờ gửi lệnh khớp.

<sub>*The **Leader arms** card sits in the remote-control strip (press the `⏺` button next to the tabs). It only **watches** the leader; making the robot copy the leader is ROBOTIS' own software. The card never sends a joint command.*</sub>

**Điều kiện để thẻ hiện:** hai phần. (1) Node `leader` của `robot_teleop` phải chạy: `ros2 launch robot_teleop leader.launch.py profile:=ffw_sg2_pi05` (đọc `profiles/ffw_sg2_pi05.leader.yaml`; khác với `profiles/ffw_sg2_pi05.yaml` là profile của recorder, xem mục 7). (2) Nhóm cấu hình `TELEOP` của aiworker phải có mục `{'name': 'leader', 'label': 'Leader arms'}` thì bảng điều khiển mới liệt kê chức năng này. **Mục này đã có** trong `aiworker_robot/configs/tasks.py` (nhóm `TELEOP`); chỉ cần node `leader` chạy là thẻ hiện.

<sub>*Two conditions for the card to appear. (1) The `robot_teleop` `leader` node must run: `ros2 launch robot_teleop leader.launch.py profile:=ffw_sg2_pi05` (it reads `profiles/ffw_sg2_pi05.leader.yaml`; the recorder's profile is the other file, `profiles/ffw_sg2_pi05.yaml`, section 7). (2) aiworker's `TELEOP` config group needs the entry `{'name': 'leader', 'label': 'Leader arms'}` so the dashboard lists the function. **That entry is in place** in `aiworker_robot/configs/tasks.py` (the `TELEOP` group); the card shows once the `leader` node runs.*</sub>

| Trường trên thẻ | Nghĩa là gì | Khi nó đỏ / xám thì làm gì |
|---|---|---|
| Chấm + chữ trạng thái | `connected` (xanh): có dữ liệu từ tay leader trong 1 giây qua. `no leader data` (xám): không có dữ liệu, thường vì teleop của ROBOTIS đang tắt (topic raw chỉ phát khi teleop bật). `high deviation` (vàng): có khớp lệch hơn 0.3 rad. `e-stopped` (đỏ): đang nhấn dừng khẩn mềm. `not running` (đỏ): node `leader` không chạy. | Xám: giữ cả hai cò súng của leader về phía trước 2 giây để bật teleop, hoặc bấm Start nếu thẻ cho phép. Đỏ `not running`: chạy `ros2 launch robot_teleop leader.launch.py`. |
| `30 Hz` | Tốc độ tin nhắn của mỗi tay leader. Bình thường gần 30 Hz (xem ghi chú đo thật trong hướng dẫn). | Thấp hơn nhiều hoặc dao động: kiểm tra cáp USB của leader và tải CPU; đừng ghi episode. |
| `age 0.03 s` | Tin nhắn mới nhất của leader cũ bao nhiêu giây. | Trên 0.5 s: dữ liệu bị đứng; dừng ghi, kiểm tra kết nối. |
| 16 thanh nhỏ (2 nhóm 8) | Mỗi thanh = một khớp; độ cao = robot lệch bao xa so với tay leader (rad). Thanh đỏ = lệch hơn 0.3 rad; thanh đầy = 0.6 rad trở lên. Rê chuột vào thanh để xem tên khớp và giá trị. Thanh rỗng = chưa biết. | Đỏ ngay lúc vừa bật teleop là bình thường (robot đang đi tới tư thế của leader). Đỏ kéo dài: một khớp bị kẹt hoặc va chạm, hoặc leader lệch zero; dừng và gọi người phụ trách. Không ghi episode khi còn đỏ. |
| `E-STOP latched` | Dừng khẩn mềm đang giữ. Không thể Start. | Xử lý nguyên nhân tại robot, rồi nhả dừng khẩn trên dashboard. Nút cứng trên robot vẫn là cách dừng chắc chắn nhất. |
| Nút **Start / Stop** | Start = bảo hệ thống ROBOTIS bắt đầu cho robot theo leader (có người đứng cạnh robot). Stop = dừng. Nút bị mờ và có dòng chữ lý do bên cạnh khi không dùng được. | Mờ vì "no start / stop hook is set in the profile": profile chưa khai báo service Start/Stop, nên chỉ bật được bằng hai cò súng của leader (giữ 2 giây). Mờ vì "run is in flight": hủy run đang chạy trước. Mờ vì e-stop: xem hàng trên. |

<sub>*Card fields. Dot + word: `connected` (green: leader data in the last second), `no leader data` (gray: usually ROBOTIS teleop is off, since the raw topic only publishes while it is on), `high deviation` (amber: a joint is more than 0.3 rad away), `e-stopped` (red: the software e-stop is latched), `not running` (red: the `leader` node is not running). Gray: hold both leader triggers forward for 2 s, or press Start if the card allows it; red `not running`: run `ros2 launch robot_teleop leader.launch.py`. Rate: per leader arm, normally near 30 Hz; much lower or jumpy means check the leader's USB and the CPU load, and do not record. Age: how old the newest leader message is; over 0.5 s the data is stalled, stop recording. The 16 bars (two groups of 8): one per joint, height = how far the robot is from the leader (rad), red above 0.3 rad, full at 0.6 rad, tooltip = joint name and value, empty = unknown. Red right after switching on is normal (the robot is catching up); red that stays means a stuck joint, a collision or a leader zero offset: stop and call the person in charge, and do not record while red. `E-STOP latched`: no Start; fix the cause, clear the e-stop on the dashboard; the hard button stays the surest stop. Start / Stop: Start asks the ROBOTIS stack to start following (a person next to the robot); the button is dimmed with the reason written beside it: "no start / stop hook is set in the profile" (the profile names no Start/Stop service yet, so use both triggers for 2 s), "run is in flight" (cancel the run first), or the e-stop.*</sub>

**Chưa chạy trên robot thật:** tên service Start/Stop của ROBOTIS chưa được xác nhận (nghiên cứu không tìm thấy), nên mặc định `start_service` và `stop_service` trong `profiles/ffw_sg2_pi05.leader.yaml` để trống và nút Start bị mờ (bắt đầu bằng hai cò, mục 5). Ngưỡng 0.3 rad là mặc định của giao diện, cần chỉnh sau khi đo độ lệch bình thường trên robot.

<sub>***Not yet run on the real robot:** ROBOTIS' Start/Stop service name is not confirmed (the research found none), so `start_service` / `stop_service` in `profiles/ffw_sg2_pi05.leader.yaml` are empty and Start is dimmed (start with the two triggers, section 5). The 0.3 rad threshold is a UI default: tune it after measuring the normal deviation on the robot.*</sub>

## 7. Ghi một episode / Recording one episode

Theo thứ tự (mỗi bước chưa chạy trên robot thật; đường Record của bảng điều khiển cho AI Worker còn chưa có, xem câu hỏi Q10 ở mục 15, nên tạm thời dùng `ros2 topic pub /record/command` như tài liệu `robot_teleop` `docs/raw_data.md` mô tả):

<sub>*In order (each step not yet run on the real robot; the dashboard Record path for the AI Worker does not exist yet, see question Q10 in section 15, so for now use `ros2 topic pub /record/command` as robot_teleop `docs/raw_data.md` describes):*</sub>

```bash
ros2 topic pub --once /record/command std_msgs/msg/String '{data: "{\"cmd\": \"start\", \"prompt\": \"pick an object into a box\"}"}'
ros2 topic pub --once /record/command std_msgs/msg/String '{data: "{\"cmd\": \"stop\", \"label\": \"success\"}"}'   # or "failure"; {"cmd": "discard"} throws the episode away
```

Dạng lệnh theo giao thức của recorder (`robot_teleop` `robot_teleop/recorder.py`); chưa chạy trên robot thật. Nhãn của recorder là `success` / `failure`; nhãn `ok` / `fail` / `odd` ở bước 5 là nhãn của trang Data (một tay) và chưa dùng được cho AI Worker.

<sub>*The command form follows the recorder's protocol (robot_teleop `robot_teleop/recorder.py`); not run on the real robot. The recorder's labels are `success` / `failure`; the `ok` / `fail` / `odd` labels in step 5 belong to the Data page (one arm) and cannot be used for the AI Worker yet.*</sub>

1. Đặt vật và hộp đúng vị trí của biến thể hôm nay (mục 8). Cho tay leader về tư thế ban đầu.<br><sub>*Place the object and box for today's variation (section 8). Bring the leader to the start pose.*</sub>
2. Gõ **prompt** của việc (ví dụ "pick an object into a box"), đúng từng chữ như trong bảng mục 8; cùng một câu cho cả 50 episode.<br><sub>*Enter the task **prompt** exactly as in the table in section 8; the same sentence for all 50 episodes.*</sub>
3. Bấm **Record**, rồi bật teleop (giữ hai cò 2 giây). Làm việc ở tốc độ đều, không vội.<br><sub>*Press **Record**, then enable teleop (hold both triggers 2 s). Work at a steady pace, no rush.*</sub>
4. Xong việc, dừng teleop (hai cò 2 giây), rồi bấm **Stop**.<br><sub>*When done, stop teleop (both triggers 2 s), then press **Stop**.*</sub>
5. Gắn nhãn: `ok`, `fail` (rơi vật, vướng) hoặc `odd` (làm khác thường), và chấp nhận hoặc bỏ (**accept / reject**) ngay. Episode bỏ không xóa; nó chỉ bị loại khỏi xuất.<br><sub>*Label it `ok`, `fail` (dropped, collided) or `odd` (unusual), and **accept / reject** it at once. A rejected episode is not deleted; it is only left out of the export.*</sub>

## 8. Kế hoạch việc / The task plan

Bảng này là ví dụ cho việc đầu tiên; bạn đổi được dòng và số. Mỗi việc cần đủ biến thể, vì chính sách chỉ học được những gì nó thấy.

<sub>*This table is an example for the first task; you can change the rows and numbers. Each task needs enough variation, because the policy learns only what it sees.*</sub>

| Việc / Task | Prompt | Số episode<br><sub>*Episodes*</sub> | Biến thể / Variations |
|---|---|---|---|
| Nhặt một vật bỏ vào hộp<br><sub>*Pick an object into a box*</sub> | `pick an object into a box` | 50 | vị trí vật (5 chỗ x 2), vị trí hộp (2), ánh sáng (đèn trần bật / thêm đèn bàn)<br><sub>*object position (5 spots x 2), box position (2), lighting (ceiling only / plus a desk lamp)*</sub> |
| (việc tiếp theo / next task) | | 50 | |

Số 50 là điểm khởi đầu, không phải số đã chứng minh đủ; đánh giá chính sách với 20 lần thử chỉ cho sai số khoảng ±20 điểm phần trăm.

<sub>*50 is a starting point, not a proven sufficient number; evaluating a policy with 20 trials gives only about ±20 percentage points.*</sub>

## 9. Kiểm hàng ngày và 3 episode thử / Daily checklist and the 3 dry episodes

**Mỗi ngày (chưa chạy trên robot thật) / Every day (not yet run on the real robot):**

- Có đủ chín topic ở mục 4 và `ros2 topic hz` đúng 15 Hz cho camera.<br><sub>*All nine topics from section 4 are present and `ros2 topic hz` shows 15 Hz for the cameras.*</sub>
- Còn đủ chỗ đĩa cho `vla_data` (ba luồng JPEG mỗi episode).<br><sub>*Enough disk for `vla_data` (three JPEG streams per episode).*</sub>
- Offset leader không đổi so với hôm qua (không ai đặt lại điểm không).<br><sub>*The leader offsets are the same as yesterday (nobody re-zeroed).*</sub>
- Cả ba camera thấy vật; ảnh cổ tay đã xoay đúng chiều. Với dữ liệu 2026-12-14/15, xoay 90 độ mới đúng; 270 độ (giá trị trong meta của recorder) cho ảnh lộn ngược (mục 16, câu hỏi Q5).<br><sub>*All three cameras see the object; the wrist images are the right way up. For the 2026-12-14/15 data, 90 degrees is right; 270 (the value in the recorder meta) gives upside-down images (section 16, question Q5).*</sub>
- Nút dừng khẩn cấp thử một lần, người đứng cạnh nút đã vào vị trí.<br><sub>*The emergency stop was tried once and the person at the button is in place.*</sub>

**Ba episode thử, mỗi cái 60 giây, trước khi ghi 50 cái.** Mục đích là trả lời các rủi ro của báo cáo nghiên cứu bằng số, chứ không bằng cảm giác:

<sub>***Three dry episodes of 60 s each, before recording the 50.** The aim is to answer the research report's risks with numbers, not feelings:*</sub>

| Kiểm / Check | Cách / How | Dừng nếu / Stop if |
|---|---|---|
| Độ trễ leader sang follower<br><sub>*Leader-to-follower lag*</sub> | tương quan chéo `action_leader_*` với `state`<br><sub>*cross-correlation of `action_leader_*` with `state`*</sub> | trễ lớn bất thường: ghi lại, không tự dịch<br><sub>*unusually large lag: write it down, do not shift blindly*</sub> |
| Thô so với đã lọc<br><sub>*Raw versus filtered*</sub> | độ lệch lớn nhất giữa hai luồng leader<br><sub>*maximum difference between the two leader streams*</sub> | lệch lớn ngoài lúc khởi động chậm hoặc gần va chạm bản thân<br><sub>*big difference outside slow-start or near self-collision*</sub> |
| Camera so với thời gian nhận<br><sub>*Camera stamp versus receipt*</sub> | so `<cam>_stamp` với `<cam>_t`<br><sub>*compare `<cam>_stamp` with `<cam>_t`*</sub> | lệch hơn vài khung hình<br><sub>*off by more than a few frames*</sub> |
| Số khung<br><sub>*Frame counts*</sub> | số khung mỗi camera khớp với 15 fps x thời lượng<br><sub>*frames per camera match 15 fps x duration*</sub> | rớt khung nhiều (Jetson ghi ba luồng JPEG)<br><sub>*many dropped frames (the Jetson writes three JPEG streams)*</sub> |

Cách chọn luồng leader khi xuất: mặc định lấy luồng đã lọc; để lấy luồng thô, dùng tùy chọn nguồn hành động `raw` của bộ xuất (xem `robot_teleop` `docs/raw_data.md`, mục "Export for pi0.5").

<sub>*Choosing the leader stream at export: the default is the filtered one; to take the raw one, use the exporter's action source option `raw` (see robot_teleop `docs/raw_data.md`, section "Export for pi0.5").*</sub>

## 10. Làm sạch và cắt / Cleaning and trimming

Xem lại từng episode (ảnh và đường cong khớp). Loại episode `fail`; cắt đoạn đầu (đứng chờ) và đoạn cuối (đã xong mà chưa bấm Stop). Việc cắt lưu thành danh sách sửa (`edits/<ngày>/ep_NNNN.json`, do robot_agent ghi), không sửa tệp thô. Với AI Worker, đường Data của bảng điều khiển còn giả định một tay (7 khớp), nên việc cắt bằng bảng điều khiển cần thêm việc ở robot_agent trước; cho đến lúc đó, ghi danh sách sửa bằng tay theo định dạng trong `robot_teleop` `docs/raw_data.md`. Chưa chạy trên robot thật.

<sub>*Review each episode (images and joint curves). Drop `fail` episodes; trim the start (waiting) and the end (done but Stop not yet pressed). Trimming is saved as an edit list (`edits/<day>/ep_NNNN.json`, written by robot_agent), the raw files are never edited. For the AI Worker the dashboard's Data path still assumes one arm (7 joints), so trimming from the dashboard needs work in robot_agent first; until then write the edit list by hand in the format described in robot_teleop `docs/raw_data.md`. Not yet run on the real robot.*</sub>

## 11. Xuất sang LeRobot v3 / Export to LeRobot v3

Bộ xuất (`tools/export_lerobot.py` của `robot_teleop`) đọc manifest xuất và `meta.json` của episode (tên khớp, camera và kích thước, `robot_type`; manifest ghi gì thì thắng), ghép `action_leader_l` và `action_leader_r` thành `action` 16 số, lấy mẫu lại trên lưới 15 fps (nội suy tuyến tính, kẹp liên tục), ghi `observation.state` 16 số, ba camera `observation.images.{head,wrist_l,wrist_r}` và `robot_type: ffw_sg2`. Luồng `body` không vào bộ dữ liệu (một khóa `observation.*` thừa có thể bị chính sách coi là đầu vào). Chạy thử không cần LeRobot bằng `--dry-run`; tên và tùy chọn chính xác nằm ở `robot_teleop` `docs/raw_data.md`, mục "Export for pi0.5". Đã chạy thật ngày 2026-12-15 cho `sg2_bin_v3` (mục 16).

<sub>*The exporter (robot_teleop `tools/export_lerobot.py`) reads the export manifest and the episode `meta.json` (joint names, cameras and sizes, `robot_type`; whatever the manifest states wins), joins `action_leader_l` and `action_leader_r` into a 16-float `action`, resamples onto the 15 fps grid (linear interpolation, continuous gripper), writes a 16-float `observation.state`, three cameras `observation.images.{head,wrist_l,wrist_r}` and `robot_type: ffw_sg2`. The `body` stream stays out of the dataset (an extra `observation.*` key may be taken as a policy input). A dry run without LeRobot is `--dry-run`; the exact names and options are in robot_teleop `docs/raw_data.md`, section "Export for pi0.5". Run for real on 2026-12-15 for `sg2_bin_v3` (section 16).*</sub>

Manifest xuất (`<data>/exports/<tên>.json`) cần tối thiểu `version`, `name`, `fps: 15`, `action: {"source": "leader", "leader": "filtered"}` (hoặc `"raw"`) và danh sách `episodes` (`id`, `prompt`, `trim_start_s`, `trim_end_s`); xem `robot_teleop` `docs/raw_data.md`. Lệnh (tên manifest và `--rotate` thực tế của `sg2_bin_v3` ở mục 16):

<sub>*The export manifest (`<data>/exports/<name>.json`) needs at least `version`, `name`, `fps: 15`, `action: {"source": "leader", "leader": "filtered"}` (or `"raw"`) and the `episodes` list (`id`, `prompt`, `trim_start_s`, `trim_end_s`); see robot_teleop `docs/raw_data.md`. Commands (the real manifest name and rotation of `sg2_bin_v3` are in section 16):*</sub>

```bash
python tools/export_lerobot.py --data ../vla_data --manifest ../vla_data/exports/sg2_v1.json --dry-run   # no LeRobot needed
python tools/export_lerobot.py --data ../vla_data --manifest ../vla_data/exports/sg2_v1.json              # writes <data>/lerobot/sg2_v1
python tools/export_lerobot.py ... --rotate wrist_l=90 --name sg2_v1_rot                                   # turn a camera (90 was right for the 2026-12-15 data, section 16); needs a new --name
```

Phiên bản: openpi ghim LeRobot cũ (bộ dữ liệu v2.1), còn LeRobot hiện tại nói v3.0 không tương thích ngược. Vì ta huấn luyện bằng pi05 của LeRobot nên v3 là đúng; nhưng đừng đưa bộ dữ liệu này cho openpi mà không chuyển đổi.

<sub>*Versions: openpi pins an old LeRobot (v2.1 datasets) while current LeRobot says v3.0 is not backward compatible. Since we train with LeRobot's pi05, v3 is right; but do not hand this dataset to openpi without a conversion.*</sub>

## 12. Kiểm nhanh bộ dữ liệu / A quick sanity check

Bằng `python tools/check_dataset.py ../vla_data/lerobot/sg2_v1 --fps 15` (trong `robot_teleop`; thoát mã 1 khi có vấn đề) in hình dạng, fps, số episode và có q01/q99 hay không. Kỳ vọng với việc đầu tiên: `observation.state` và `action` đều float32 [16]; ba khóa ảnh; fps = 15; số episode bằng số đã chấp nhận (50). Với bộ `sg2_bin_v3` (mục 16) lệnh này báo OK và có q01/q99. Pi05 của LeRobot dùng chuẩn hóa theo phân vị (QUANTILES) và báo lỗi `ValueError` nếu `meta/stats.json` thiếu q01/q99; sửa bằng:

<sub>*With `python tools/check_dataset.py ../vla_data/lerobot/sg2_v1 --fps 15` (in `robot_teleop`; exit code 1 on a problem) print the shapes, fps, episode count and whether q01/q99 exist. Expected for the first task: `observation.state` and `action` both float32 [16]; three image keys; fps = 15; episode count equals the accepted number (50). For `sg2_bin_v3` (section 16) this command reported OK with q01/q99 present. LeRobot's pi05 uses quantile normalisation and raises `ValueError` if `meta/stats.json` lacks q01/q99; fix it with:*</sub>

```bash
lerobot-edit-dataset --repo_id <your_dataset> --operation.type recompute_stats
```

Tên tùy chọn lấy từ tài liệu LeRobot đã đọc; kiểm bằng `lerobot-edit-dataset --help` ở phiên bản bạn cài. Chưa chạy (`sg2_bin_v3` đã có q01/q99 nên không cần).

<sub>*The option names come from the LeRobot docs that were read; check with `lerobot-edit-dataset --help` on the version you install. Not run (`sg2_bin_v3` already had q01/q99, so it was not needed).*</sub>

## 13. Chạy thử huấn luyện 10 bước / A 10-step training smoke run

Mục đích chỉ là xem dữ liệu nạp được, không phải để có chính sách. **Đã chạy thật 2026-12-15** trên `sg2_bin_v3` (mục 16), batch 8, 10 bước: 2.2 s mỗi bước, VRAM đỉnh 15.4 GB trên 24 GB, GPU 65 C, 115 W. Lệnh thật (điền đường dẫn của bạn; cần môi trường ở mục 16 và `HF_HOME`/`HF_HUB_OFFLINE`):

<sub>*The only aim is to see that the data loads, not to get a policy. **Run for real on 2026-12-15** on `sg2_bin_v3` (section 16), batch 8, 10 steps: 2.2 s per step, peak VRAM 15.4 GB of 24 GB, GPU 65 C, 115 W. The real command (fill in your paths; needs the environment of section 16 and `HF_HOME`/`HF_HUB_OFFLINE`):*</sub>

```bash
export HF_HOME=/media/cwroh-b/ws/ft/hf HF_HUB_OFFLINE=1 PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True WANDB_MODE=disabled
systemd-run --user --scope -q -p MemoryMax=40G \
  /media/cwroh-b/ws/ft/lerobot05/bin/lerobot-train \
  --dataset.repo_id=local/sg2_bin_v3 --dataset.root=<data>/lerobot/sg2_bin_v3 \
  --policy.type=pi05 --policy.pretrained_path=lerobot/pi05_base \
  --policy.dtype=bfloat16 --policy.gradient_checkpointing=true \
  --policy.train_expert_only=true --policy.freeze_vision_encoder=true \
  --policy.device=cuda --policy.push_to_hub=false \
  --batch_size=8 --num_workers=4 --steps=10 --save_freq=10 --log_freq=1 \
  --wandb.enable=false --output_dir=<runs>/pi05_sg2_bin_smoke --job_name=pi05_sg2_bin_smoke --seed=1000
```

`train_expert_only=true` vì ROBOTIS cảnh báo tinh chỉnh toàn bộ không vừa 24 GB; bản thử này xác nhận chạy expert-only vừa 24 GB (đỉnh 15.4 GB ở batch 8). LeRobot đệm 16 chiều lên 32 (`max_state_dim`/`max_action_dim`), nên 16 chiều là bình thường. **Dừng lại** nếu thiếu q01/q99 hoặc lỗi khóa. Trong lúc chạy thử có một watchdog ghi nhiệt độ GPU, VRAM, công suất mỗi 5 giây và dừng ở 85 C hoặc khi RAM trống dưới 5 GB.

<sub>*`train_expert_only=true` because ROBOTIS warns that a full fine-tune does not fit in 24 GB; this smoke run confirmed that expert-only fits (peak 15.4 GB at batch 8). LeRobot pads 16 dims to 32 (`max_state_dim`/`max_action_dim`), so 16 dims is normal. **Stop** on missing q01/q99 or key errors. During the smoke run a watchdog logged GPU temperature, VRAM and power every 5 s and stopped the run at 85 C or when free RAM fell under 5 GB.*</sub>

## 14. Giao cho huấn luyện thật / Hand-off to real fine-tuning

Khi bộ dữ liệu qua bước 12 và 13, giao cho agent/skill `vla-finetune` (tên chức năng, không phải lệnh của trang này): nó kiểm bộ dữ liệu, viết cấu hình, chạy thử, huấn luyện và phục vụ chính sách. Chọn hành động tuyệt đối hay tương đối là việc lúc huấn luyện, không phải lúc ghi (ta ghi góc tuyệt đối). LeRobot 0.6.1 có hành động tương đối (`--policy.use_relative_actions`); lần chạy ở mục 17 **không** dùng.

<sub>*When the dataset passes sections 12 and 13, hand it to the `vla-finetune` agent/skill (a name only, not a command of this page): it checks the dataset, writes the config, smoke-tests, trains and serves the policy. Choosing absolute or relative actions is a training-time choice, not a recording-time one (we record absolute angles). LeRobot 0.6.1 has relative actions (`--policy.use_relative_actions`); the run in section 17 did **not** use them.*</sub>

## 15. Cần xác nhận trên robot / To confirm on the robot

Đây là các câu hỏi phần cứng mà chỉ bạn trả lời được (từ báo cáo nghiên cứu). Mọi dòng còn mở.

<sub>*These are the hardware questions only you can answer (from the research report). Every row is still open.*</sub>

| # | Câu hỏi<br><sub>*Question*</sub> | Vì sao quan trọng<br><sub>*Why it matters*</sub> |
|---|---|---|
| Q1 | Phiên bản ai_worker / ffw_bringup và thẻ docker trên robot (Cyclo >= 2.3.0? Zenoh >= 2.0.0? camera 15 fps?)<br><sub>*ai_worker / ffw_bringup version and docker tag (Cyclo >= 2.3.0? Zenoh >= 2.0.0? 15 fps cameras?)*</sub> | quyết định topic và fps có đúng như trang này<br><sub>*decides whether topics and fps match this page*</sub> |
| Q2 | USB leader cắm vào PC robot, có `/dev/left_leader`?<br><sub>*Leader USB on the robot PC, is `/dev/left_leader` present?*</sub> | không có thì không có topic leader<br><sub>*without it there are no leader topics*</sub> |
| Q3 | Tốc độ và độ phân giải camera thật (`ros2 topic hz`); có nâng lên 30 fps?<br><sub>*Real camera rates/resolutions; raise to 30 fps?*</sub> | lưới 15 fps hay 30 fps<br><sub>*15 or 30 fps grid*</sub> |
| Q4 | Recorder chạy ở đâu (container robot hay PC ngoài) và đĩa cho `vla_data`?<br><sub>*Where the recorder runs (robot container or external PC) and disk for `vla_data`?*</sub> | môi trường Jazzy/Zenoh, dung lượng<br><sub>*Jazzy/Zenoh environment, capacity*</sub> |
| Q5 | Cổ tay có thật sự xoay 270 độ? **Đã trả lời 2026-12-15:** không, với dữ liệu đã ghi xoay 90 độ mới đúng (270 cho ảnh lộn ngược)<br><sub>*Is the wrist rotation really 270 degrees? **Answered 2026-12-15:** no; for the recorded data 90 is right (270 gives upside-down images)*</sub> | xoay sai thì ảnh cổ tay sai chiều<br><sub>*a wrong rotation gives wrongly oriented wrist images*</sub> |
| Q6 | Hành trình cò leader có ứng với kẹp 0..1.1 rad toàn hành trình?<br><sub>*Does the leader trigger range map to the gripper's full 0..1.1 rad?*</sub> | thang đo của `action` ở kẹp<br><sub>*the scale of the gripper `action`*</sub> |
| Q7 | Kiểu mặc định hay nâng cao, chỉ chế độ 1?<br><sub>*Default or advanced style, mode 1 only?*</sub> | chế độ 2 làm `action` không còn là góc leader<br><sub>*mode 2 makes `action` no longer the leader's angles*</sub> |
| Q8 | Trục nâng/đầu cố định theo việc, đế đứng yên?<br><sub>*Lift/head fixed per task, base still?*</sub> | luồng `body` và độ ổn định dữ liệu<br><sub>*the `body` stream and data stability*</sub> |
| Q9 | Có thật cần openpi (JAX), hay pi05 của LeRobot là đủ?<br><sub>*Is openpi (JAX) truly required, or is LeRobot's pi05 enough?*</sub> | định dạng v3 chỉ hợp LeRobot<br><sub>*v3 only suits LeRobot*</sub> |
| Q10 | Ai bấm Record (đường bảng điều khiển cho AI Worker chưa có)?<br><sub>*Who presses Record (no dashboard path for the AI Worker yet)?*</sub> | mục 7 và 10 dùng đường tạm<br><sub>*sections 7 and 10 use a stop-gap*</sub> |

Đo thật 2026-12-15 / Measured: hành động đi trước trạng thái 0.73-0.87 s (14/12) và 0.6-0.67 s (15/12, cấu hình động cơ nhanh hơn), xem mục 16.

Rủi ro đã biết khi ghi / Known recording risks: camera 15 fps so với lưới hành động (mỗi ảnh bị giữ hai lần nếu lưới 30 fps); dấu thời gian leader bằng 0 nên dùng thời điểm nhận; luồng thô và đã lọc khác nhau lúc khởi động chậm; hành động đi trước trạng thái (đo, đừng dịch mù); kẹp: lệnh (leader + 0.3) khác góc đo vì kẹp dừng khi chạm vật; đặt lại điểm không đổi mọi `action`.

<sub>*camera 15 fps versus the action grid (each image held twice on a 30 fps grid); leader stamp is 0 so receipt time is used; raw and filtered differ at slow-start; the action leads the state (measure, do not shift blindly); gripper: the command (leader + 0.3) differs from the measured angle because the gripper stops on the object; a re-zero changes every `action`.*</sub>

## 16. Dữ liệu và cài đặt đã làm thật (2026-12-15) / Data and setup actually done

**Dữ liệu / Data.** 40 episode thật của SG2, việc "bin the bottle" (8 episode ngày 14/12 và 32 ngày 15/12), tất cả gắn nhãn success; 24 736 khung 15 fps trước khi sửa cắt đầu. Xuất bằng manifest `sg2_bin_v3` thành bộ LeRobot v3: 40 episode, 24 385 khung, 1 GB, `check_dataset` OK (có q01/q99).

<sub>*40 real SG2 episodes, task "bin the bottle" (8 on 14 Dec and 32 on 15 Dec), all labelled success; 24 736 frames at 15 fps before the trim fix. Exported with manifest `sg2_bin_v3` to a LeRobot v3 dataset: 40 episodes, 24 385 frames, 1 GB, `check_dataset` OK (q01/q99 present).*</sub>

- Cổ tay xoay **90 độ**, không phải 270 trong meta của recorder (270 cho ảnh lộn ngược).<br><sub>*Wrists rotated **90 degrees**, not the 270 in the recorder meta (270 gives upside-down images).*</sub>
- Điểm cắt đầu dời cho 6 episode có luồng leader bắt đầu muộn, rồi thêm lề +0.05 s tới mẫu đầu tiên của mọi luồng cho 34 episode.<br><sub>*Trim start moved for 6 episodes whose leader stream started late, then a +0.05 s margin to the first sample of every stream for 34 episodes.*</sub>
- Đầu lưu 848x480; cổ tay 480x640; `action` = leader đã lọc, góc tuyệt đối.<br><sub>*Head stored 848x480; wrists 480x640; `action` = filtered leader, absolute.*</sub>
- Độ trễ follower: `action` đi trước `state` 0.73-0.87 s (14/12) và 0.6-0.67 s (15/12, cấu hình động cơ nhanh hơn). Ta không dịch dữ liệu.<br><sub>*Follower lag: the `action` leads the `state` by 0.73-0.87 s (14 Dec) and 0.6-0.67 s (15 Dec, faster motor profile). We did not shift the data.*</sub>

**Đường cài đặt phần mềm đã chạy được (thứ tự quan trọng; mỗi bước từng là một lỗi thật) / The software route that worked (the order matters; each step was a real failure).**

1. Python hệ thống không có module venv, không có gcc, không có sudo: dùng conda prefix Python 3.12 (`/media/cwroh-b/ws/ft/lerobot05`), `evdev` từ conda-forge.<br><sub>*System python has no venv module and no gcc, and there is no sudo: use a conda prefix with Python 3.12 (`/media/cwroh-b/ws/ft/lerobot05`), `evdev` from conda-forge.*</sub>
2. LeRobot 0.4.4 **không có** extra `pi`, và pi0.5 của nó cần một bản fork transformers đã vá: bỏ.<br><sub>*LeRobot 0.4.4 has **no** `pi` extra and its pi0.5 needs a patched transformers fork: dropped.*</sub>
3. LeRobot 0.5.1 không biết `relative_actions_processor` mà checkpoint `lerobot/pi05_base` khai báo: bỏ.<br><sub>*LeRobot 0.5.1 does not know `relative_actions_processor`, which the `lerobot/pi05_base` checkpoint declares: dropped.*</sub>
4. LeRobot 0.6.1 + transformers 5.5.4 chạy được: `pip install 'lerobot[pi]==0.6.1'`.<br><sub>*LeRobot 0.6.1 + transformers 5.5.4 works: `pip install 'lerobot[pi]==0.6.1'`.*</sub>
5. Cần token Hugging Face và đã chấp nhận giấy phép của `google/paligemma-3b-pt-224` (bị khóa); `lerobot/pi05_base` nặng 14.5 GB; `HF_HOME=/media/cwroh-b/ws/ft/hf`; sau khi tải thì chạy offline (`HF_HUB_OFFLINE=1`). Token đã dán vào chat phải thu hồi sau đó.<br><sub>*Needs a Hugging Face token and the accepted licence of `google/paligemma-3b-pt-224` (gated); `lerobot/pi05_base` is 14.5 GB; `HF_HOME=/media/cwroh-b/ws/ft/hf`; run offline afterwards (`HF_HUB_OFFLINE=1`). A token pasted in a chat must be revoked afterwards.*</sub>

## 17. Lần huấn luyện thật (2026-12-15) / The real training run

Lệnh giống bản thử ở mục 13, chỉ khác các cờ sau: `--steps=10000 --save_freq=2000 --log_freq=20`, `--output_dir=<runs>/pi05_sg2_bin_v3`, `--job_name=pi05_sg2_bin_v3`. Batch 8, chỉ huấn luyện expert, bf16, gradient checkpointing, hành động **tuyệt đối** (`--policy.use_relative_actions` có trong 0.6.1 nhưng không dùng), chạy trong `systemd-run --user --scope -p MemoryMax=40G` (`OOMScoreAdjust` không được chấp nhận cho scope). Mỗi checkpoint khoảng 11 GB.

<sub>*Same command as the smoke run in section 13, with these flags changed: `--steps=10000 --save_freq=2000 --log_freq=20`, `--output_dir=<runs>/pi05_sg2_bin_v3`, `--job_name=pi05_sg2_bin_v3`. Batch 8, expert only, bf16, gradient checkpointing, **absolute** actions (`--policy.use_relative_actions` exists in 0.6.1 but was not used), run under `systemd-run --user --scope -p MemoryMax=40G` (`OOMScoreAdjust` is not accepted for a scope). Each checkpoint is about 11 GB.*</sub>

Loss trung bình mỗi 500 bước, đọc từ log khi lần chạy còn đang chạy (bước cuối đọc được: 6000; khoảng trống do log INFO đến theo cụm, những khoảng 1500-2000, 2500-3000, 3500-4000, 4500-5000 không có dòng nào được đọc):

<sub>*Mean loss per 500 steps, read from the log while the run was still going (last step read: 6000; the gaps are because INFO log lines arrive in bursts: the ranges 1500-2000, 2500-3000, 3500-4000 and 4500-5000 had no line read):*</sub>

| Bước<br><sub>*Steps*</sub> | loss TB / min / max<br><sub>*loss mean / min / max*</sub> | grad norm TB<br><sub>*grad norm mean*</sub> |
|---|---|---|
| 0-500 | 0.142 / 0.080 / 0.248 | 0.82 |
| 500-1000 | 0.072 / 0.066 / 0.085 | 0.51 |
| 1000-1500 | 0.062 / 0.057 / 0.070 | 0.48 |
| 2000-2500 | 0.056 / 0.048 / 0.064 | 0.45 |
| 3000-3500 | 0.051 / 0.046 / 0.059 | 0.45 |
| 4000-4500 | 0.046 / 0.041 / 0.052 | 0.44 |
| 5000-5500 | 0.044 / 0.038 / 0.050 | 0.43 |

**Chưa đo / Not measured / not done:** kết quả cuối của lần chạy 10 000 bước; kiểm định trên episode giữ lại; chính sách trên robot thật; hành động tương đối. Loss huấn luyện giảm không có nghĩa chính sách làm đúng việc.

<sub>***Not measured / not done:** the final result of the 10 000-step run; held-out validation; the policy on the real robot; relative actions. A falling training loss does not mean the policy does the task.*</sub>

## 18. Bài học cho lần chạy sau / Lessons for the next run

- LeRobot in số bước dưới dạng `1K`/`1.4K` từ bước 1000: công cụ theo dõi chỉ đọc số nguyên sẽ mù.<br><sub>*LeRobot prints the step as `1K`/`1.4K` from step 1000: a monitor that parses ints goes blind.*</sub>
- Dòng log INFO đến theo cụm có đệm, còn thanh tqdm cập nhật mỗi bước: xem tiến độ bằng tqdm, đừng bằng INFO.<br><sub>*INFO log lines arrive in buffered bursts while the tqdm bar updates every step: follow progress by tqdm, not by INFO lines.*</sub>
- Không tách episode giữ lại nào; dùng lần ghi tiếp theo làm tập kiểm định.<br><sub>*No held-out episodes were split off; use the next recording as validation.*</sub>
- Lần chạy dùng bộ theo dõi GPU/RAM/đĩa có tự dừng (công cụ sẽ đến từ nhánh `train-monitor` của `robot_teleop`; chưa có sẵn, trang này không dẫn tới nó).<br><sub>*The run used a GPU/RAM/disk monitor with auto-stop (the tool is coming from the `train-monitor` branch of `robot_teleop`; not available yet, so this page does not link to it).*</sub>
- Thu hồi mọi token đã dán vào chat.<br><sub>*Revoke any token pasted in a chat.*</sub>

## Nhìn lại / Looking back

Hãy nhớ ba điều: (1) ta ghi góc leader tuyệt đối làm `action` và góc follower làm `state`, mỗi cái 16 số theo thứ tự ROBOTIS; (2) dữ liệu đã ghi trên robot thật (40 episode, mục 16), nhưng chính sách chưa được đo hay thử trên robot; (3) sự kiện phần cứng nằm ở profile `robot_teleop`, không ở trang này hay ở mã lõi.

<sub>*Remember three things: (1) we record absolute leader angles as `action` and follower angles as `state`, 16 floats each in ROBOTIS order; (2) the data was recorded on the real robot (40 episodes, section 16), but the policy has not been measured or tried on the robot; (3) the hardware facts live in the robot_teleop profile, not on this page or in the core code.*</sub>

Tự hỏi / Ask yourself:

1. Vì sao ghi `action` từ leader chứ không phải từ `state` của follower dịch đi một khung?

   <sub>*Why record the `action` from the leader rather than the follower `state` shifted by one frame?*</sub>

2. Vì sao chỉ ghi ở chế độ 1 của ROBOTIS?

   <sub>*Why record only in ROBOTIS mode 1?*</sub>

3. Việc gì phải làm nếu `lerobot-train` báo thiếu q01/q99?

   <sub>*What do you do if `lerobot-train` reports missing q01/q99?*</sub>

<details>
<summary>Đáp án / Answers</summary>

1. Leader là lệnh người đưa ra, follower chỉ đi theo với độ trễ; hành động đi trước trạng thái nên không thể suy từ trạng thái.

   <sub>*The leader is what the person commanded and the follower only follows with a lag; the action leads the state, so it cannot be derived from it.*</sub>

2. Chế độ 2 lấy lệnh khớp từ IK theo tư thế đầu tay, nên góc khớp không còn là góc leader.

   <sub>*Mode 2 takes its joint command from IK of the end-effector pose, so the joint angles are no longer the leader's.*</sub>

3. Chạy `lerobot-edit-dataset ... --operation.type recompute_stats` rồi thử lại.

   <sub>*Run `lerobot-edit-dataset ... --operation.type recompute_stats` and try again.*</sub>

</details>

## Phụ lục / Appendix

| Tệp / File | Vai trò / Role |
|---|---|
| `variants/ffw_sg2_pi05.yaml` | khai báo tối thiểu của variant<br><sub>*the minimal variant declaration*</sub> |
| `tests/test_pi05_variant.py` | test của variant<br><sub>*the variant's test*</sub> |
| `robot_teleop` `profiles/ffw_sg2_pi05.yaml` | mọi sự kiện thu dữ liệu của recorder<br><sub>*all data-collection facts of the recorder*</sub> |
| `robot_teleop` `profiles/ffw_sg2_pi05.leader.yaml` | cấu hình node `leader` (thẻ Leader)<br><sub>*the `leader` node's config (the Leader card)*</sub> |
| `robot_teleop` `docs/raw_data.md`, `docs/usage.md` | lược đồ thô, xuất cho pi0.5, cách dùng hai profile<br><sub>*the raw schema, the pi0.5 export, how the two profiles are used*</sub> |
| `robot_teleop` `tools/export_lerobot.py`, `tools/check_dataset.py` | xuất và kiểm bộ dữ liệu<br><sub>*export and dataset check*</sub> |
| `robot_teleop` `docs/design.md` | thiết kế chức năng và dừng khẩn cấp mềm<br><sub>*function design and the software emergency stop*</sub> |

**Chưa kiểm / Not checked:** kết quả huấn luyện cuối, kiểm định trên episode giữ lại, chính sách chạy trên robot (`not measured / not done`); các bước ở mục 2-10 chưa kiểm lại; `lerobot-edit-dataset`; thẻ Leader trên giao diện thật; node `leader` và recorder với ROS thật.

<sub>*The final training result, held-out validation and the policy on the robot (`not measured / not done`); sections 2-10 not re-checked; `lerobot-edit-dataset`; the Leader card on a real UI; the `leader` node and the recorder with real ROS.*</sub>
