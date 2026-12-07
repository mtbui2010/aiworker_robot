"""find pushes the dashboard's camera picture (log_data 'log_image') like kcare_robot's find: a black frame when it
starts, then the frame with the detector's boxes; a failure of the picture never changes the find result.

No Pillow is needed: the tests give the shot its decoded pixels (as test_find_identity does).
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

try:  # first import here, not inside a test: the fakes' sys.modules patch would drop a late import at cleanup
    import cv2
except ImportError:
    cv2 = None
needs_cv2 = unittest.skipIf(cv2 is None, 'cv2 is not installed: labels and the JPEG fallback are not drawn or read')

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_find_vision as base  # noqa: E402  (a module, so that its cases are not collected twice)
from fake_detector import seen  # noqa: E402
from test_locate3d import box_around  # noqa: E402

from aiworker_robot.skills import _log_image  # noqa: E402
from aiworker_robot.skills import find as find_module  # noqa: E402
from aiworker_robot.skills.find import find  # noqa: E402

GREEN, ORANGE = _log_image.TAKEN, _log_image.SEEN


class LogImageCase(base.VisionCase):
    """A find with a fake detector, camera and agent: `pushed` is what log_data was given, in order."""

    def setUp(self):
        super().setUp()
        self.pushed = []   # every dict given to log_data
        self.events = []   # 'push' and 'shot' in the order they happened
        _log_image._sizes.clear()  # the size of a camera is remembered between finds
        agent = types.ModuleType('robot_agent.skills')
        agent.log_data = self.log_data
        patcher = mock.patch.dict(sys.modules, {'robot_agent.skills': agent})
        patcher.start()
        self.addCleanup(patcher.stop)

    def log_data(self, data):
        self.pushed.append(data)
        self.events.append('push')

    def take(self, node=None, camera='head_cam'):
        self.events.append('shot')
        return super().take(node, camera)

    def images(self):
        return [data['log_image'] for data in self.pushed if 'log_image' in data]

    def pixel(self, image, box, where):
        """The pixel of `image` on the left edge ('left') or the middle of the box ('inside')."""
        x0, y0, x1, y1 = (int(round(value)) for value in box)
        return tuple(image[(y0 + y1) // 2, x0 if where == 'left' else (x0 + x1) // 2])


class FoundPictureTest(LogImageCase):
    def setUp(self):
        super().setUp()
        self.left, self.right = box_around(base.LEFT), box_around(base.RIGHT)

    def test_a_black_frame_is_pushed_before_the_first_picture_then_one_annotated_frame(self):
        out = find(inputs='cube')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(self.events, ['push', 'shot', 'push'])  # blank, picture taken, annotated
        blank, annotated = self.images()
        self.assertEqual(blank.shape, (480, 640, 3))  # head_cam, robot.yaml: until a shot says otherwise
        self.assertEqual(int(blank.max()), 0)
        self.assertEqual(annotated.shape, (self.shot['height'], self.shot['width'], 3))
        if cv2 is not None:
            self.assertNotIn('viz_error', self.pushed[1])  # without cv2 it says the labels are missing

    def test_the_blank_frame_has_the_size_of_the_last_picture_of_that_camera(self):
        find(inputs='cube')
        find(inputs='cube')
        self.assertEqual(self.images()[2].shape, (self.shot['height'], self.shot['width'], 3))
        self.assertEqual(int(self.images()[2].max()), 0)

    def test_the_located_box_is_drawn_green_on_the_detector_box(self):
        find(inputs='cube')
        picture = self.images()[1]
        raw = np.frombuffer(self.shot['rgb'], np.uint8).reshape(picture.shape)
        self.assertEqual(self.pixel(picture, self.left, 'left'), GREEN)  # the edge, at the detector's box
        self.assertEqual(self.pixel(picture, self.left, 'inside'), self.pixel(raw, self.left, 'inside'))  # not filled
        outside = (int(self.left[0]) - 6, int((self.left[1] + self.left[3]) / 2))
        self.assertEqual(tuple(picture[outside[1], outside[0]]), tuple(raw[outside[1], outside[0]]))  # and outside it

    def test_a_detection_that_was_not_taken_is_boxed_orange(self):
        self.boxes['red cube'] = [(self.left, 0.9), (self.right, 0.5)]  # both returned, the 0.9 one is located
        out = find(inputs='cube')
        self.assertTrue(out['isdone'], out)
        picture = self.images()[1]
        self.assertEqual(self.pixel(picture, self.left, 'left'), GREEN)
        self.assertEqual(self.pixel(picture, self.right, 'left'), ORANGE)

    @needs_cv2
    def test_the_labels_are_drawn_when_cv2_is_there(self):
        find(inputs='cube')
        picture = self.images()[1]
        raw = np.frombuffer(self.shot['rgb'], np.uint8).reshape(picture.shape)
        self.assertTrue((picture[:24] != raw[:24]).any())  # the header line: what was asked and found

    def test_the_result_carries_no_image(self):
        out = find(inputs='cube')
        self.assertFalse([key for key in out if 'image' in key], out)
        self.assertNotIn(b'jpeg', repr(out).encode())

    def test_without_cv2_the_boxes_are_drawn_and_the_missing_labels_are_said(self):
        with mock.patch.dict(sys.modules, {'cv2': None}):  # importing it now fails
            out = find(inputs='cube')
        self.assertTrue(out['isdone'], out)
        self.assertEqual(self.pixel(self.images()[1], self.left, 'left'), GREEN)
        self.assertIn('cv2', self.pushed[1]['viz_error'])


class NotFoundPictureTest(LogImageCase):
    def setUp(self):
        super().setUp()
        self.boxes = {}  # the detector answers nothing

    def test_nothing_found_shows_the_raw_frame_below_a_header_with_the_asked_names(self):
        out = find(inputs='cube,mug')
        self.assertFalse(out['isdone'], out)
        picture = self.images()[1]
        raw = np.frombuffer(self.shot['rgb'], np.uint8).reshape(picture.shape)
        self.assertTrue((picture[:24] != raw[:24]).any())  # the header says NOT FOUND and the names
        self.assertTrue((picture[24:] == raw[24:]).all())  # no box anywhere: the frame as the camera gave it
        self.assertEqual(self.events, ['push', 'shot', 'push'])

    def test_detections_that_were_refused_are_still_shown(self):
        self.boxes = {'red cube': [(box_around(base.LEFT), 0.2)]}  # under box_threshold: the detector's answer is refused
        out = find(inputs='cube')
        self.assertFalse(out['isdone'], out)
        picture = self.images()[1]
        self.assertEqual(self.pixel(picture, box_around(base.LEFT), 'left'), ORANGE)


class OnlyTheBlankFrameTest(LogImageCase):
    def test_an_unknown_place_pushes_the_blank_frame_and_no_picture(self):
        out = find(inputs='mug@the moon')
        self.assertFalse(out['isdone'], out)
        self.assertEqual(self.events, ['push'])
        self.assertEqual(int(self.images()[0].max()), 0)

    def test_a_cancelled_run_pushes_the_blank_frame_and_no_picture(self):
        with mock.patch.object(find_module._vision, 'cancel_requested', lambda: True):
            out = find(inputs='cube')
        self.assertEqual(out['code'], 'cancelled', out)
        self.assertEqual(self.events, ['push'])

    def test_a_find_without_a_detector_card_pushes_nothing(self):
        self.detector.running = False  # a bare script: the truth answers, no camera looks
        find(inputs='cube')
        self.assertEqual(self.events, [])


class NeverChangesTheFindTest(LogImageCase):
    def setUp(self):
        super().setUp()
        self.expected = find(inputs='cube,mug')  # the answer with a working picture
        self.pushed.clear()

    def test_a_drawing_failure_pushes_the_raw_frame_with_a_viz_error(self):
        with mock.patch.object(_log_image, 'draw', side_effect=OSError('no font')):
            out = find(inputs='cube,mug')
        self.assertEqual(out, self.expected)
        self.assertEqual(self.pushed[1]['log_image'], b'jpeg')  # the shot's JPEG as the camera gave it
        self.assertEqual(self.pushed[1]['viz_error'], 'OSError: no font')

    def test_a_picture_that_cannot_be_decoded_falls_back_to_the_raw_frame(self):
        self.shot = dict(self.shot, rgb_jpeg=b'not a jpeg')
        del self.shot['rgb']  # no decoded pixels: Pillow (absent here) or cv2 must read the JPEG
        # the find itself needs the pixels for the colour check, so only the picture is asked here
        _log_image.show(self.shot, 'head_cam', ['cube'], [], {})
        self.assertEqual(self.pushed[-1]['log_image'], b'not a jpeg')
        self.assertIn('viz_error', self.pushed[-1])

    def test_a_log_data_that_raises_changes_nothing(self):
        def broken(data):
            raise RuntimeError('websocket closed')
        sys.modules['robot_agent.skills'].log_data = broken
        self.assertEqual(find(inputs='cube,mug'), self.expected)

    def test_no_robot_agent_skills_module_changes_nothing(self):
        with mock.patch.dict(sys.modules, {'robot_agent.skills': None}):  # the import fails
            self.assertEqual(find(inputs='cube,mug'), self.expected)
        self.assertEqual(self.pushed, [])

    def test_the_picture_is_not_a_noticeable_part_of_the_time_of_a_find(self):
        import time  # noqa: PLC0415
        start = time.perf_counter()
        find(inputs='cube,mug')
        self.assertLess(time.perf_counter() - start, 1.0)  # a 200 x 200 test frame: a few milliseconds in practice


class DecodeTest(unittest.TestCase):
    @needs_cv2
    def test_a_jpeg_without_decoded_pixels_is_read_with_cv2_when_pillow_is_missing(self):
        bgr = np.zeros((20, 30, 3), np.uint8)
        bgr[:, :] = (0, 0, 255)  # red in BGR
        jpeg = cv2.imencode('.jpg', bgr)[1].tobytes()
        shot = {'width': 30, 'height': 20, 'rgb_jpeg': jpeg}
        with mock.patch.dict(sys.modules, {'PIL': None}):  # Pillow cannot be imported
            frame = _log_image._frame(shot)
        self.assertEqual(frame.shape, (20, 30, 3))
        self.assertGreater(int(frame[10, 15, 0]), 200)  # R channel high: rgb order, not bgr
        self.assertLess(int(frame[10, 15, 2]), 60)

    def test_a_box_beyond_the_frame_is_clipped_not_an_error(self):
        frame = np.zeros((20, 30, 3), np.uint8)
        _log_image._rectangle(frame, [-10, -10, 50, 50], GREEN, 4)
        self.assertEqual(tuple(frame[10, 0]), GREEN)


if __name__ == '__main__':
    unittest.main()
