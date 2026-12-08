"""Real run of docs/explain/32_mujoco_driver_and_cameras.md: the MuJoCo driver in this process, no port, no ROS.

Usage: MUJOCO_GL=egl PYTHONPATH=<repo>:<robot_body> /home/cwroh-b/miniforge3/envs/sim/bin/python \
           docs/explain/tools/mujoco_cameras_demo.py [OUT_DIR]
It needs sim/third_party (the robot model, sim/scripts/fetch_models.sh). It does not reach any network or service.
"""
import math
import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # the repo root
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'docs' / 'explain' / 'img' / 'en'
sys.path.insert(0, str(ROOT / 'sim' / 'scripts'))  # scene_loader lives there

import numpy  # noqa: E402

from robot_body.unified.declaration import load_declaration  # noqa: E402

from aiworker_robot.mujoco_driver import AiworkerMujocoDriver  # noqa: E402


def write_png(path, width, height, rgb):
    """Write H*W*3 bytes as a PNG with the standard library only (no Pillow needed)."""
    rows = b''.join(b'\x00' + rgb[y * width * 3:(y + 1) * width * 3] for y in range(height))  # filter 0 per row

    def chunk(kind, body):  # length, type, body, crc
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))

    header = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)  # 8 bit, colour type 2 = RGB
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))


def main():
    declaration = load_declaration(ROOT / 'robot.yaml', backend='mujoco')  # the declared cameras and sizes
    driver = AiworkerMujocoDriver(declaration, realtime=False)  # stepped by hand: nothing runs behind our back
    try:
        print('scene file     :', driver.scene_file.name)
        print('cameras (model):', driver.camera_names())

        # ----- 1. what one frame is -----
        frame = driver.frame('head_cam')
        pixels = bytes(frame)  # H*W*3 bytes, row-major, top row first
        print('frame          : %dx%d %s, %d bytes (640*480*3 = %d), sim time %.3f s'
              % (frame.width, frame.height, frame.encoding, len(pixels), 640 * 480 * 3, frame.t))
        array = numpy.frombuffer(pixels, dtype=numpy.uint8).reshape(frame.height, frame.width, 3)
        print('pixel (0,0)    :', array[0, 0].tolist(), '  centre pixel:', array[240, 320].tolist())
        print('mean colour    :', [round(float(v), 1) for v in array.mean(axis=(0, 1))])
        OUT.mkdir(parents=True, exist_ok=True)  # the figure folder may not exist yet
        write_png(OUT / '32_head_cam.png', frame.width, frame.height, pixels)

        # ----- 2. a frame is a copy of one instant: the same instant twice, then half a second later -----
        def compare(first, second):
            """(values that differ, biggest difference) between two frames; a value is one colour byte."""
            gap = numpy.abs(numpy.frombuffer(bytes(first), numpy.uint8).astype(int)
                            - numpy.frombuffer(bytes(second), numpy.uint8).astype(int))
            return int((gap > 0).sum()), int(gap.max())

        print('same instant twice: differing values %d, biggest difference %d (of %d values)'
              % (*compare(frame, driver.frame('head_cam')), len(pixels)))
        driver.step(0.5)  # half a simulated second
        later = driver.frame('head_cam')
        print('after step(0.5)   : sim time %.3f s, differing values %d, biggest difference %d'
              % (later.t, *compare(frame, later)))

        # ----- 3. colour + depth + camera model of one instant -----
        shot = driver.rgbd('head_cam')
        depth = numpy.frombuffer(shot.depth, dtype='<f4').reshape(shot.height, shot.width)
        print('rgbd           : rgb %d bytes, depth %d bytes (float32), t=%.3f' % (len(shot.rgb), len(shot.depth), shot.t))
        print('intrinsics     :', {k: round(v, 2) for k, v in shot.intrinsics.items()},
              ' expected fx = 240 / tan(30 deg) = %.2f' % (240 / math.tan(math.radians(30))))
        seen = depth[depth > 0]
        print('depth seen     : %.1f %% of pixels, %.3f .. %.3f m; centre %.3f m'
              % (100 * seen.size / depth.size, seen.min(), seen.max(), depth[240, 320]))
        print('camera pose pos:', [round(v, 3) for v in shot.pose['pos']])

        # ----- 4. what the ROS bridge would send, on a transport that only records (no rclpy, no DDS) -----
        from robot_body.simros import FakeTransport, SimRosBridge  # noqa: PLC0415
        from robot_body.unified.api import RobotAPI  # noqa: PLC0415

        from aiworker_robot import profile as facts  # noqa: PLC0415
        from aiworker_robot import sim_ros  # noqa: PLC0415
        body = facts.load_body('ffw_bg2')  # the topics, types and rates are the profile's, not code
        transport = FakeTransport()
        bridge = SimRosBridge(body, sim_ros.make_backend(RobotAPI(declaration, driver), body), transport)
        bridge.start()
        for topic in transport.publishers:  # a stream is sent only while somebody reads it: pretend one reader each
            transport.readers[topic] = 1
        for _period, tick in transport.timers:  # fire every timer once, in this thread
            tick()
        rates = {stream.topic: stream.hz for stream in bridge.streams}
        for topic, message in transport.published:
            size, unit = (len(message['data']), 'bytes') if 'format' in message else (len(message['position']), 'joints') if 'position' in message \
                else (len(message['data']), 'characters')  # a picture, the joint states, or the estop JSON text
            print('would publish  : %-60s %-34s %5.0f Hz %6d %s' % (topic, transport.publishers[topic][0], rates[topic], size, unit))
        print('format of a colour picture:', next(m['format'] for _t, m in transport.published if 'format' in m))

        # ----- 5. an unknown camera and a lost camera -----
        try:
            driver.frame('no_such_cam')
        except KeyError as err:
            print('unknown camera : KeyError', err)
        driver.faults.camera_lost_at = driver.now()  # the test switch of the driver
        try:
            driver.frame('head_cam')
        except Exception as err:  # noqa: BLE001  (we only print the class)
            print('lost camera    : %s: %s' % (type(err).__name__, err))

        # ----- 6. a wrong scene name, and the camera-only driver (motion=False) -----
        try:
            AiworkerMujocoDriver(declaration, scene='no_such_scene', realtime=False)
        except Exception as err:  # noqa: BLE001  (we only print the class and the first words)
            print('unknown scene  : %s: %s' % (type(err).__name__, str(err)[:70]))
        watcher = AiworkerMujocoDriver(declaration, scene='bin_sorting', realtime=False, motion=False)
        try:
            print('motion=False   : can_move %s, capabilities %s' % (watcher.can_move, sorted(watcher.describe().capabilities)))
        finally:
            watcher.close()
    finally:
        driver.close()  # frees the GL contexts


if __name__ == '__main__':
    main()
