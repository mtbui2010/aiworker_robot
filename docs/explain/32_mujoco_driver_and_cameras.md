# Driver MuJoCo và camera: một khung hình là gì, và nó đi đâu

# MuJoCo driver and cameras: what a camera frame is, and where it goes

Bài này dạy bạn **tự chạy** một robot mô phỏng ngay trong tiến trình Python của mình, lấy một ảnh từ camera đầu của nó, và xem ảnh đó sẽ được gửi đi thế nào. Không cần cổng mạng, container, ROS hay robot thật.

<sub>*This page teaches you to **run** a simulated robot inside your own Python process, take a picture from its head camera, and see how that picture would be sent on. No network port, no container, no ROS and no real robot is needed.*</sub>

Vấn đề: bên ngoài (một trang xem, một chương trình AI) muốn **nhìn** thế giới mô phỏng, nhưng vật lý đang chạy liên tục. Làm sao chụp một ảnh mà không làm vật lý khựng lại, và ảnh đó gồm những byte nào?

<sub>*The problem: something outside (a viewer page, an AI program) wants to **look** at the simulated world, but the physics keeps running. How do we take a picture without stalling the physics, and which bytes is the picture made of?*</sub>

Ba từ cần biết:

<sub>*Three words to know:*</sub>

- **Driver (bộ điều khiển mô phỏng):** đối tượng Python giữ thế giới MuJoCo, chạy vật lý và trả lời "robot đang thế nào".<br><sub>*Driver: the Python object that holds the MuJoCo world, runs the physics and answers "how is the robot".*</sub>
- **Khung hình (frame):** một ảnh của một camera ở **một thời điểm** của mô phỏng: chiều rộng, chiều cao, các byte màu, và giờ mô phỏng.<br><sub>*Frame: one picture of one camera at **one instant** of the simulation: width, height, the colour bytes and the simulated time.*</sub>
- **Topic:** tên của một luồng ảnh trong ROS 2 (ví dụ `/aiworker/head_cam/image_raw`) mà ai cũng có thể đăng ký nhận.<br><sub>*Topic: the name of an image stream in ROS 2 (for example `/aiworker/head_cam/image_raw`) that anyone may subscribe to.*</sub>

Mọi số trong bài là **kết quả chạy thật** của [`tools/mujoco_cameras_demo.py`](tools/mujoco_cameras_demo.py): MuJoCo 3.17.0, cảnh `workbench_pick_place`, vật lý đi từng bước bằng tay (`realtime=False`), phần kết xuất bằng EGL, một lần chạy.

<sub>*Every number in this page is a **real run** of [`tools/mujoco_cameras_demo.py`](tools/mujoco_cameras_demo.py): MuJoCo 3.17.0, scene `workbench_pick_place`, physics stepped by hand (`realtime=False`), rendering with EGL, one run.*</sub>

## Bạn phải thấy / You should see

Chạy trong thư mục gốc của repo, bằng một Python có `mujoco`, `numpy`, `pyyaml`, và với `robot_body` nằm cạnh repo này. Robot cần thư mục mô hình `sim/third_party` (tải bằng `sim/scripts/fetch_models.sh`).

<sub>*Run it in the repo root, with a Python that has `mujoco`, `numpy` and `pyyaml`, and with `robot_body` next to this repo. The robot needs the model folder `sim/third_party` (fetched by `sim/scripts/fetch_models.sh`).*</sub>

```
MUJOCO_GL=egl PYTHONPATH=.:../robot_body python docs/explain/tools/mujoco_cameras_demo.py
```

Ba dòng đầu của kết quả thật (các dòng sau được trích ở các bước dưới):

<sub>*The first three lines of the real output (the later lines are quoted in the steps below):*</sub>

```
scene file     : workbench_pick_place.xml
cameras (model): ['overview', 'head_cam', 'wrist_l_cam', 'wrist_r_cam']
frame          : 640x480 rgb8, 921600 bytes (640*480*3 = 921600), sim time 0.000 s
```

Và ảnh `docs/explain/img/en/32_head_cam.png` do chính lần chạy ghi ra, là khung hình của camera đầu:

<sub>*And the file `docs/explain/img/en/32_head_cam.png`, written by the same run, is the frame of the head camera:*</sub>

![The head camera frame at sim time 0: a grey sky, a checkered floor and a table with a yellow box, a blue cylinder, a red cube and a green square](img/en/32_head_cam.png)

Cảnh có một cái bàn, ba vật (hộp vàng, trụ xanh dương, khối đỏ) và một ô xanh lá. Ảnh không có cánh tay nào.

<sub>*The scene shows a table, three objects (a yellow box, a blue cylinder, a red cube) and a green square. No arm is in the picture.*</sub>

## Nếu không thấy / If you do not see it

1. `ModuleNotFoundError: No module named 'robot_body'`: Python không thấy repo `robot_body`. Đặt `PYTHONPATH=.:../robot_body`, và **đừng** thêm `-I` (cờ này bỏ qua `PYTHONPATH`; ta đã gặp lỗi này khi chạy thử).<br><sub>*Python cannot find the `robot_body` repo. Set `PYTHONPATH=.:../robot_body` and do **not** add `-I` (that flag ignores `PYTHONPATH`; we hit this error in our own first try).*</sub>
2. `DriverError: unknown scene ...; have [...]`: tên cảnh sai. Chỉ ba tên được liệt kê. (Đã chạy: bước 6 của demo in đúng lỗi này.)<br><sub>*The scene name is wrong; the message lists the three valid ones. (Run: step 6 of the demo prints exactly this error.)*</sub>
3. Lỗi tải mô hình hoặc thiếu tệp (`missing asset`): thiếu `sim/third_party`. Chạy `sim/scripts/fetch_models.sh`. (Đọc từ code; **chưa chạy** trường hợp này.) Nếu ảnh không vẽ được, driver nói `ConnectionLost: camera ...: cannot render`; kiểm tra `MUJOCO_GL=egl` và EGL của máy. (Cũng chưa chạy.)<br><sub>*A model-load error or `missing asset` means `sim/third_party` is missing: run `sim/scripts/fetch_models.sh`. (Read from the code; this case was **not run**.) If the picture cannot be drawn the driver says `ConnectionLost: camera ...: cannot render`; check `MUJOCO_GL=egl` and the EGL of the machine. (Also not run.)*</sub>

## 1. Driver là gì và nó nạp cảnh thế nào / What the driver is and how it loads a scene

`AiworkerMujocoDriver` mở rộng `MujocoDriver` của `robot_body`: nó nạp một cảnh trong `sim/scenes`, đặt robot vào tư thế `ready`, rồi thêm vài việc riêng của robot này. Nó **không phán xét** gì; phán xét là việc của API. Cảnh được biên dịch bởi `sim/scripts/scene_loader.py`, nơi gắn ba camera lên robot (đầu, cổ tay trái, cổ tay phải; góc nhìn dọc 60 độ), còn camera `overview` có sẵn trong file cảnh.

<sub>*`AiworkerMujocoDriver` extends the `MujocoDriver` of `robot_body`: it loads a scene from `sim/scenes`, puts the robot in the `ready` pose, and adds a few things specific to this robot. It **judges nothing**; judging is the API's job. The scene is compiled by `sim/scripts/scene_loader.py`, which mounts three cameras on the robot (head, left wrist, right wrist; 60 degree vertical field of view); the `overview` camera is already in the scene file.*</sub>

Dự đoán trước khi chạy: bốn camera. Kết quả: đúng, `['overview', 'head_cam', 'wrist_l_cam', 'wrist_r_cam']`, thứ tự của mô hình (không phải thứ tự trong `robot.yaml`).

<sub>*Prediction before the run: four cameras. Result: right, `['overview', 'head_cam', 'wrist_l_cam', 'wrist_r_cam']`, in the order of the model (not the order of `robot.yaml`).*</sub>

Tham số `motion=False` tạo driver **chỉ có camera** (cảnh nền): `describe()` chỉ còn `['camera']` và không thể ra lệnh. Đã chạy: `can_move False, capabilities ['camera']`.

<sub>*The parameter `motion=False` makes a **camera-only** driver (the background scene): `describe()` then lists only `['camera']` and nothing can be commanded. Run: `can_move False, capabilities ['camera']`.*</sub>

🔗 **Mã nguồn / Code:** [`AiworkerMujocoDriver`, `load`, `reset`](../../aiworker_robot/mujoco_driver.py#L43-L84) · [`describe`, `build`](../../aiworker_robot/mujoco_driver.py#L105-L110) · [camera gắn lên robot / cameras mounted on the robot](../../sim/scripts/scene_loader.py#L18-L22)

## 2. Một khung hình là gì / What a frame is

Một khung hình là **một dãy byte phẳng**: với mỗi pixel, ba byte đỏ-xanh lá-xanh dương (gọi là `rgb8`), hàng trên cùng trước, từ trái sang phải. Ảnh 640 x 480 thì có 640 * 480 * 3 = 921 600 byte. Không có tiêu đề, không nén; chiều rộng, chiều cao và giờ mô phỏng đi kèm bên cạnh.

<sub>*A frame is **one flat run of bytes**: for every pixel three bytes red-green-blue (called `rgb8`), top row first, left to right. A 640 x 480 picture has 640 * 480 * 3 = 921,600 bytes. There is no header and no compression; width, height and the simulated time travel beside it.*</sub>

Dự đoán: 921 600 byte. Kết quả: đúng, và `array[0, 0]` (góc trên trái) là `[155, 167, 180]`, màu xám xanh của bầu trời; điểm giữa ảnh là `[184, 184, 190]`, màu sàn.

<sub>*Prediction: 921,600 bytes. Result: right, and `array[0, 0]` (top left corner) is `[155, 167, 180]`, the grey-blue of the sky; the centre pixel is `[184, 184, 190]`, the floor.*</sub>

Driver chụp thế nào mà không làm vật lý khựng? Nó **sao chép** vị trí khớp (`qpos`) và giờ trong lúc giữ khoá, thả khoá, rồi mới vẽ trên bản sao đó, trong một luồng riêng (vì một ngữ cảnh GL thuộc về luồng đã tạo ra nó). Hình dưới là đường đi.

<sub>*How does the driver take the picture without stalling the physics? It **copies** the joint positions (`qpos`) and the time while holding the lock, lets go of the lock, and only then draws on that copy, in one render thread (a GL context belongs to the thread that made it). The figure shows the path.*</sub>

![The frame path: physics copy, scratch world, render thread, frame, readers](img/en/32_frame_path.svg)

🔗 **Mã nguồn / Code:** [`MujocoDriver.frame`, `Cameras.render`, `Cameras._draw`](../../aiworker_robot/mujoco_driver.py#L1-L9) (hai hàm này nằm trong `robot_body/unified/mujoco/driver.py` và `sensors.py`, ngoài repo này / these two live in `robot_body/unified/mujoco/driver.py` and `sensors.py`, outside this repo) · [độ rộng, cao khai báo / declared size](../../robot.yaml#L156-L170)

## 3. Cùng một thời điểm hai lần, và nửa giây sau / The same instant twice, and half a second later

Một khung hình là bản chụp của **một** thời điểm. Hỏi hai lần mà không bước vật lý thì phải ra cùng một ảnh. Sau `step(0.5)` thì ảnh phải khác chỉ khi có gì chuyển động.

<sub>*A frame is a snapshot of **one** instant. Asking twice without stepping the physics should give the same picture. After `step(0.5)` it should differ only if something moves.*</sub>

Dự đoán của tôi: hai lần cùng thời điểm **giống hệt từng byte**; sau 0.5 s cũng **giống hệt**, vì không ai ra lệnh gì. **Cả hai dự đoán đều sai.**

<sub>*My prediction: two frames of the same instant are **byte for byte identical**; after 0.5 s also **identical**, because nobody commanded anything. **Both predictions were wrong.***</sub>

```
same instant twice: differing values 2, biggest difference 1 (of 921600 values)
after step(0.5)   : sim time 0.500 s, differing values 1818, biggest difference 194
```

Cùng thời điểm: chỉ 2 giá trị màu lệch, mỗi giá trị lệch 1 trên thang 0..255 (một lần thăm dò riêng, hỏi 4 lần liền, cho 2, 0 và 10 giá trị lệch, đều lệch tối đa 1; ta chưa tìm nguyên nhân). Sau nửa giây: 1 818 giá trị đổi, lệch lớn nhất 194, nên **có gì đó đã chuyển động**. Ta chưa tìm xem vật nào (có thể một vật đang rơi xuống bàn, hoặc cánh tay ổn định lại sau khi đặt về tư thế `ready`).

<sub>*Same instant: only 2 colour values differ, each by 1 on the 0..255 scale (a separate probe asking 4 times in a row gave 2, 0 and 10 differing values, all off by 1 at most; we did not find the cause). After half a second: 1,818 values changed, the largest by 194, so **something moved**. We did not look for which object (it could be an object settling on the table, or the arm settling after being placed in the `ready` pose).*</sub>

Điều rút ra: đừng so khung hình bằng `==` từng byte. Nếu cần "cùng ảnh", dùng dung sai.

<sub>*What to take from it: do not compare frames with a byte-for-byte `==`. If you need "same picture", use a tolerance.*</sub>

🔗 **Mã nguồn / Code:** [`reset` và tư thế `ready` / `reset` and the `ready` pose](../../aiworker_robot/mujoco_driver.py#L77-L84) · [`tools/mujoco_cameras_demo.py`](tools/mujoco_cameras_demo.py#L54-L66)

## 4. Màu và độ sâu: khung hình thứ hai / Colour and depth: the second kind of frame

Đôi khi ta cần biết **xa bao nhiêu**, không chỉ màu gì. `rgbd(camera)` trả về `RgbdShot`: màu `rgb`, độ sâu `depth` (số thực 32 bit, mét, đo dọc trục quang; 0 nghĩa là không thấy gì), mô hình camera (`intrinsics`: tiêu cự `fx`, `fy` và tâm ảnh `cx`, `cy` tính bằng pixel), tư thế camera (`pose`) và giờ mô phỏng `t`, **tất cả từ cùng một bản sao** của thế giới. Tệp `aiworker_robot/mujoco_rgbd.py` chỉ có hai dòng: nó tái xuất bộ vẽ của `robot_body` dưới tên mà driver này import.

<sub>*Sometimes we need to know **how far**, not only what colour. `rgbd(camera)` returns an `RgbdShot`: colour `rgb`, depth `depth` (32-bit floats, metres, along the optical axis; 0 means nothing was seen), the camera model (`intrinsics`: focal lengths `fx`, `fy` and image centre `cx`, `cy` in pixels), the camera pose (`pose`) and the simulated time `t`, **all from one copy** of the world. The file `aiworker_robot/mujoco_rgbd.py` is two lines: it re-exports the renderer of `robot_body` under the name this driver imports.*</sub>

Dự đoán: camera dọc 60 độ, cao 480, nên `fx = 240 / tan(30 độ) = 415.69`. Kết quả: đúng.

<sub>*Prediction: vertical field of view 60 degrees, height 480, so `fx = 240 / tan(30 deg) = 415.69`. Result: right.*</sub>

```
rgbd           : rgb 921600 bytes, depth 1228800 bytes (float32), t=0.500
intrinsics     : {'fx': 415.69, 'fy': 415.69, 'cx': 319.5, 'cy': 239.5}
depth seen     : 57.1 % of pixels, 0.743 .. 4.046 m; centre 3.364 m
camera pose pos: [0.18, 0.0, 1.469]
```

Độ sâu có 640 * 480 * 4 = 1 228 800 byte. Chỉ 57.1 % pixel có độ sâu: phần còn lại (bầu trời, chạm mặt phẳng xa) bị ghi là 0, đúng ý "không thấy gì". Vị trí camera đầu là `z = 1.469` trong hệ toạ độ của thân robot (`pose` tính theo thân robot, không phải thế giới).

<sub>*Depth has 640 * 480 * 4 = 1,228,800 bytes. Only 57.1 % of the pixels have a depth: the rest (sky, the far plane) is written as 0, which means "nothing seen". The head camera position is `z = 1.469` in the frame of the robot base (`pose` is given in the base frame, not the world).*</sub>

Hai khung hình dùng hai đường khác nhau: `frame` chỉ sao chép `qpos`; `rgbd` sao chép **cả** `MjData` (`copy.copy`). Driver tạo bộ vẽ RGB-D ở lần gọi đầu và đóng nó khi nạp cảnh mới.

<sub>*The two kinds of frame use two paths: `frame` copies only `qpos`; `rgbd` copies the **whole** `MjData` (`copy.copy`). The driver makes the RGB-D renderer at the first call and closes it when a new scene is loaded.*</sub>

🔗 **Mã nguồn / Code:** [`rgbd`](../../aiworker_robot/mujoco_driver.py#L124-L141) · [`mujoco_rgbd.py`](../../aiworker_robot/mujoco_rgbd.py#L1-L2) · [`test_rgbd_sim.py`](../../tests/test_rgbd_sim.py#L1-L10)

## 5. Tên topic và nhịp: dữ liệu, không phải code / Topic names and rate: data, not code

Khi gửi khung hình lên ROS 2, mỗi camera cần một tên topic, một `frame_id`, một kiểu mã hoá và một nhịp. Tất cả nằm trong [`configs/camera_topics.yaml`](../../aiworker_robot/configs/camera_topics.yaml), mỗi giá trị có nhãn `source` (`sourced` hay `assumed`) và `ref`. Gần như tất cả là `assumed`: ta **không có** tên topic của robot thật. Module `camera_topics.py` chỉ đọc file đó và ghép chuỗi.

<sub>*When frames go to ROS 2, each camera needs a topic name, a `frame_id`, an encoding and a rate. All of it sits in [`configs/camera_topics.yaml`](../../aiworker_robot/configs/camera_topics.yaml), every value labelled `source` (`sourced` or `assumed`) and `ref`. Almost all are `assumed`: we **do not have** the topic names of the real robot. The module `camera_topics.py` only reads that file and joins strings.*</sub>

Kết quả thật:

<sub>*Real result:*</sub>

```
frame_id       : head_cam_optical_frame  encoding: rgb8  rate: 10.0 Hz  with AIWORKER_CAMERA_HZ=2: 2.0
bad rate       : AIWORKER_CAMERA_HZ must be > 0, got -1.0
```

Nhịp mặc định 10 Hz; biến môi trường `AIWORKER_CAMERA_HZ` thay được nó; một nhịp không dương bị từ chối bằng `ValueError`, không bị lờ đi.

<sub>*The default rate is 10 Hz; the environment variable `AIWORKER_CAMERA_HZ` overrides it; a rate that is not positive is refused with a `ValueError`, not ignored.*</sub>

🔗 **Mã nguồn / Code:** [`topic_for`, `frame_id_for`](../../aiworker_robot/camera_topics.py#L20-L28) · [`rate_hz`](../../aiworker_robot/camera_topics.py#L36-L42) · [`camera_topics.yaml`](../../aiworker_robot/configs/camera_topics.yaml#L1-L23)

## 6. Từ khung hình tới topic / From frame to topic

Một luồng nền (`CameraPublisher`) cứ mỗi `1 / rate` giây đi qua từng camera: lấy khung hình, rồi **gọi một hàm `publish`**. Thật thì hàm đó dựng một `sensor_msgs/Image` bằng `rclpy` (`rgb8`, `step = width * 3`, giờ mô phỏng làm dấu thời gian). Trong demo, ta đưa vào **hàm giả** chỉ ghi lại thứ sẽ được gửi, nên không cần ROS.

<sub>*A background thread (`CameraPublisher`) goes through every camera each `1 / rate` seconds: it takes the frame, then **calls a `publish` function**. For real that function builds a `sensor_msgs/Image` with `rclpy` (`rgb8`, `step = width * 3`, the simulated time as stamp). In the demo we pass a **fake function** that only records what would be sent, so no ROS is needed.*</sub>

Dự đoán: bốn topic, mỗi cái 921 600 byte, cùng một dấu thời gian. Kết quả: đúng.

<sub>*Prediction: four topics, 921,600 bytes each, one shared stamp. Result: right.*</sub>

```
would publish  : /aiworker/overview/image_raw     640x480 921600 bytes stamp 0.500
would publish  : /aiworker/head_cam/image_raw     640x480 921600 bytes stamp 0.500
would publish  : /aiworker/wrist_l_cam/image_raw  640x480 921600 bytes stamp 0.500
would publish  : /aiworker/wrist_r_cam/image_raw  640x480 921600 bytes stamp 0.500
```

Một camera hỏng không làm dừng các camera còn lại: lỗi được ghi **một lần** cho camera đó rồi bỏ qua. Demo thử camera mất kết nối (công tắc thử nghiệm của driver) và thấy `ConnectionLost: camera head_cam: no frames`; camera không có tên thì ném `KeyError 'no_such_cam'`.

<sub>*One broken camera does not stop the others: the error is logged **once** for that camera and then skipped. The demo tries a lost camera (the test switch of the driver) and sees `ConnectionLost: camera head_cam: no frames`; a camera with an unknown name raises `KeyError 'no_such_cam'`.*</sub>

Ta **không** chạy phần `rclpy` thật (không có ROS, và không đụng tới cổng nào). Phần dựng `sensor_msgs/Image` chỉ được kiểm bằng `rclpy` giả trong `tests/test_camera_topics.py`: chạy `tests.test_camera_topics` và `tests.test_rgbd_math`, 26 test, đều qua (một lần chạy, Python có MuJoCo).

<sub>*We did **not** run the real `rclpy` part (no ROS, and no port was touched). Building the `sensor_msgs/Image` is only checked with a fake `rclpy` in `tests/test_camera_topics.py`: we ran `tests.test_camera_topics` and `tests.test_rgbd_math`, 26 tests, all passed (one run, a Python with MuJoCo).*</sub>

🔗 **Mã nguồn / Code:** [`publish_once`](../../sim/scripts/camera_publisher.py#L38-L50) · [`RosImagePublisher.publish`](../../sim/scripts/camera_publisher.py#L88-L98) · [`start_ros_cameras`](../../sim/scripts/camera_publisher.py#L101-L117) · [chỗ scene server gọi / where the scene server calls it](../../sim/scripts/scene_server.py#L124-L127) · [`test_camera_topics.py`](../../tests/test_camera_topics.py#L79-L104)

## Nhìn lại / Looking back

1. Khung hình là **dãy byte phẳng** `rgb8` của một camera ở **một** thời điểm: 640 * 480 * 3 = 921 600 byte.<br><sub>*A frame is a **flat run of `rgb8` bytes** of one camera at **one** instant: 640 * 480 * 3 = 921,600 bytes.*</sub>
2. Driver **sao chép** trạng thái dưới khoá rồi vẽ ngoài khoá, trong một luồng riêng, nên chụp ảnh không làm khựng vật lý.<br><sub>*The driver **copies** the state under the lock and draws outside it, in one thread, so taking a picture does not stall the physics.*</sub>
3. Màu thì dùng `frame`; màu + độ sâu + mô hình camera thì dùng `rgbd`. Độ sâu 0 là "không thấy gì".<br><sub>*Use `frame` for colour; use `rgbd` for colour + depth + camera model. A depth of 0 means "nothing seen".*</sub>
4. Tên topic, `frame_id` và nhịp là **dữ liệu** `assumed` trong một file yaml, không phải code.<br><sub>*Topic names, `frame_id` and rate are **`assumed` data** in a yaml file, not code.*</sub>
5. Bạn có thể chạy cả driver và đường tới topic **trong một tiến trình**, không cổng, không ROS.<br><sub>*You can run the driver and the road to the topic **in one process**, with no port and no ROS.*</sub>

**Tự hỏi lại / Ask yourself:**

1. Camera đầu chụp 640 x 480 `rgb8`. Khung hình có bao nhiêu byte, và `depth` của `rgbd` có bao nhiêu?<br><sub>*The head camera takes 640 x 480 `rgb8`. How many bytes does the frame have, and how many does the `depth` of `rgbd` have?*</sub>
2. Bạn gọi `frame('head_cam')` hai lần liền không bước vật lý, rồi so bằng `==`. Điều gì có thể xảy ra, và nên so thế nào?<br><sub>*You call `frame('head_cam')` twice with no physics step and compare with `==`. What may happen, and how should you compare?*</sub>
3. Đặt `AIWORKER_CAMERA_HZ=0`. Chuyện gì xảy ra, và vì sao tốt hơn là tự đổi thành 10?<br><sub>*You set `AIWORKER_CAMERA_HZ=0`. What happens, and why is that better than silently using 10?*</sub>

<details><summary>Đáp án / Answers</summary>

1. 640 * 480 * 3 = 921 600 byte; `depth` là float32 nên 640 * 480 * 4 = 1 228 800 byte. Cả hai khớp với lần chạy.<br><sub>*640 * 480 * 3 = 921,600 bytes; `depth` is float32, so 640 * 480 * 4 = 1,228,800 bytes. Both match the run.*</sub>
2. Có thể lệch vài giá trị (trong lần chạy: 2 giá trị lệch 1; lần thăm dò khác tới 10). Nên so có dung sai (ví dụ lệch tối đa vài đơn vị).<br><sub>*A few values may differ (in our run: 2 values off by 1; in another probe up to 10). Compare with a tolerance (for example a few units at most).*</sub>
3. Nhịp không dương bị từ chối bằng `ValueError: AIWORKER_CAMERA_HZ must be > 0`. Lỗi hiện ra ngay lúc khởi động, chứ không để cấu hình sai chạy ngầm với giá trị khác ý người dùng.<br><sub>*A rate that is not positive is refused with `ValueError: AIWORKER_CAMERA_HZ must be > 0`. The mistake shows at start, instead of a wrong setting running quietly with a value the user did not choose.*</sub>

</details>

### Chỗ thực tế khác ý tưởng / Where reality does not match the idea

1. **"Vẽ dưới cùng khoá với bước vật lý" chỉ đúng trên giấy.** Docstring của `CameraPublisher` nói khung hình được vẽ dưới khoá của vật lý, nhưng `scene_server.py` đưa vào **một `threading.Lock()` mới tinh** (không ai khác giữ). Trong thực tế an toàn là nhờ `driver.frame`, vốn tự sao chép `qpos` dưới khoá của driver; khoá đưa vào gần như không có tác dụng. (Đọc từ code; chưa chạy cảnh có tranh chấp.)<br><sub>***"Rendered under the same lock as the physics step" is true only on paper.** The docstring of `CameraPublisher` says frames are rendered under the physics lock, but `scene_server.py` passes **a brand-new `threading.Lock()`** (nobody else holds it). In practice safety comes from `driver.frame`, which copies `qpos` under the driver's own lock; the lock passed in does almost nothing. (Read from the code; a contended scene was not run.)*</sub>
2. **Hai con số nhịp camera.** `configs/camera_topics.yaml` nói 10 Hz, còn `robot.yaml` có `physics: {camera_hz: 3}`. Ta chỉ tìm thấy `camera_topics.py` đọc 10 Hz cho đường ROS ở repo này; chưa lần ra ai đọc `camera_hz: 3` (trong `robot_body/service/core.py` có tham số `camera_hz` cho một đường khác). Người đọc có thể tưởng nhịp là 3.<br><sub>***Two camera rates.** `configs/camera_topics.yaml` says 10 Hz, and `robot.yaml` has `physics: {camera_hz: 3}`. We only found `camera_topics.py` reading 10 Hz for the ROS road of this repo; we did not trace who reads `camera_hz: 3` (`robot_body/service/core.py` has a `camera_hz` parameter for another road). A reader may think the rate is 3.*</sub>
3. **Hai khung hình cùng thời điểm không giống hệt từng byte** (bước 3); ta chưa tìm nguyên nhân. Ai viết test so `==` sẽ gặp test chập chờn.<br><sub>***Two frames of the same instant are not byte-identical** (step 3); we did not find the cause. A test that compares with `==` would be flaky.*</sub>
4. **Ảnh đổi sau 0.5 s khi chẳng ai ra lệnh** (1 818 giá trị, lệch tới 194): ta chưa biết vật nào chuyển động. Có thể đó là vật rơi hoặc robot ổn định lại; chưa xác nhận.<br><sub>***The picture changes after 0.5 s although nobody commanded anything** (1,818 values, off by up to 194): we do not know which object moves. It may be an object falling or the robot settling; not confirmed.*</sub>
5. **Hai đường sao chép khác nhau** (`frame` sao `qpos`, `rgbd` sao cả `MjData`) nên không bảo đảm hai đường cho cùng một ảnh. Ta chưa so màu của `frame` với `rgb` của `rgbd` ở cùng thời điểm.<br><sub>***Two different copy paths** (`frame` copies `qpos`, `rgbd` copies the whole `MjData`), so the two are not guaranteed to give the same picture. We did not compare the colour of `frame` with the `rgb` of `rgbd` at the same instant.*</sub>

Đây là quan sát khi đọc code và chạy demo, chưa thấy gây hậu quả.

<sub>*These are observations from reading the code and running the demo; no resulting fault has been seen.*</sub>

**Chưa chạy / Not run:** `rclpy` và topic thật; scene server và các route HTTP (`/camera/<name>.png`, `/rgbd`, cần cổng); Isaac; `test_rgbd_sim.py` (cần cổng); camera thật của robot; nhịp thật 10 Hz trong một luồng chạy lâu; đọc lại bài bởi người mới (newcomer read) chưa làm.

<sub>***Not run:** `rclpy` and real topics; the scene server and its HTTP routes (`/camera/<name>.png`, `/rgbd`, they need a port); Isaac; `test_rgbd_sim.py` (needs a port); the real robot's cameras; the real 10 Hz rate in a long-running thread; a newcomer read of this page was not done.*</sub>

**Chạy lại:** lệnh ở đầu bài. Hình vẽ lại bằng `docs/explain/tools/diagrams_mujoco_cameras.py` (đường dẫn thư mục script của `block-diagram` là tham số).

<sub>***Run it again:** the command at the top of the page. The figure is redrawn by `docs/explain/tools/diagrams_mujoco_cameras.py` (the folder of the `block-diagram` scripts is its argument).*</sub>

---

## Phụ lục: tra trong code / Appendix: find it in the code

| Ý trong bài / Idea in this text | Tên trong code / Name in code | Tệp và dòng / File and lines |
|---|---|---|
| driver, nạp cảnh<br><sub>*driver, scene loading*</sub> | `AiworkerMujocoDriver`, `load` | [`mujoco_driver.py:43-75`](../../aiworker_robot/mujoco_driver.py#L43-L75) |
| tư thế `ready`<br><sub>*the `ready` pose*</sub> | `reset` | [`mujoco_driver.py:77-84`](../../aiworker_robot/mujoco_driver.py#L77-L84) |
| chỉ camera<br><sub>*camera only*</sub> | `motion=False`, `describe` | [`mujoco_driver.py:105-110`](../../aiworker_robot/mujoco_driver.py#L105-L110) |
| màu + độ sâu<br><sub>*colour + depth*</sub> | `rgbd`, `RgbdUnsupported` | [`mujoco_driver.py:124-141`](../../aiworker_robot/mujoco_driver.py#L124-L141) |
| bộ vẽ RGB-D<br><sub>*the RGB-D renderer*</sub> | `RgbdRenderer`, `RgbdShot` | [`mujoco_rgbd.py:1-2`](../../aiworker_robot/mujoco_rgbd.py#L1-L2) |
| camera gắn lên robot<br><sub>*cameras on the robot*</sub> | `ROBOT_CAMERAS` | [`scene_loader.py:18-22`](../../sim/scripts/scene_loader.py#L18-L22) |
| kích thước camera<br><sub>*camera size*</sub> | `camera.cameras` | [`robot.yaml:156-170`](../../robot.yaml#L156-L170) |
| tên topic, nhịp<br><sub>*topic name, rate*</sub> | `topic_for`, `rate_hz` | [`camera_topics.py:20-42`](../../aiworker_robot/camera_topics.py#L20-L42) |
| dữ liệu topic<br><sub>*topic data*</sub> | `camera_topics` | [`camera_topics.yaml:1-23`](../../aiworker_robot/configs/camera_topics.yaml#L1-L23) |
| vòng gửi ảnh<br><sub>*the publishing round*</sub> | `CameraPublisher.publish_once` | [`camera_publisher.py:38-50`](../../sim/scripts/camera_publisher.py#L38-L50) |
| tin nhắn ROS<br><sub>*the ROS message*</sub> | `RosImagePublisher.publish` | [`camera_publisher.py:88-98`](../../sim/scripts/camera_publisher.py#L88-L98) |
| nơi khởi động<br><sub>*where it starts*</sub> | `start_ros_cameras` | [`scene_server.py:124-127`](../../sim/scripts/scene_server.py#L124-L127) |
| test topic<br><sub>*topic tests*</sub> | `test_camera_topics` | [`test_camera_topics.py:79-104`](../../tests/test_camera_topics.py#L79-L104) |
