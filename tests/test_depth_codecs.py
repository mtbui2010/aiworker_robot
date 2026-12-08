"""The decoder of the wrist depth topics (`.../depth/image_rect_raw/compressed`, sensor_msgs/CompressedImage).

robot_agent's decode_imgmsg reads a CompressedImage as a colour picture unless its format says compressedDepth; the wrist
cameras publish the plain `compressed` transport (owner decision 2026-12-08), so aiworker_robot/depth_codecs.py reads the
16-bit PNG itself and hands the dashboard the depth in millimetres (it colours it and offers the raw mode). Synthetic data only:
no ROS, no robot, no sim.
"""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

try:
    import cv2
    import numpy
except ImportError:  # a Python without OpenCV: nothing to test here
    cv2 = numpy = None

AGENT = Path(__file__).resolve().parents[2] / 'robot_agent'  # the dashboard side, read only (its _decode_frame)
HEADER = bytes(12)  # the ConfigHeader that the compressedDepth transport puts before the PNG


def depth_picture():
    """A 24x32 depth picture in mm: a ramp from 300 to 1000 mm, with a hole (0 = no measurement) in one corner."""
    ramp = numpy.linspace(300, 1000, 24 * 32).reshape(24, 32).astype(numpy.uint16)
    ramp[:4, :4] = 0
    return ramp


def png16(picture):
    """The 16-bit PNG bytes of `picture`, as the image_transport compressed plugin writes a 16UC1 image."""
    ok, buffer = cv2.imencode('.png', picture)
    assert ok
    return buffer.tobytes()


def message(data, fmt='16UC1; png compressed '):
    """A CompressedImage as the decoders read it (format and data only: they need no rclpy)."""
    return SimpleNamespace(format=fmt, data=data)


@unittest.skipIf(cv2 is None, 'needs OpenCV and numpy')
class DepthDecoderTest(unittest.TestCase):
    def setUp(self):
        from aiworker_robot import depth_codecs  # noqa: PLC0415
        self.decode = depth_codecs.decode_depth_compressed
        self.picture = depth_picture()

    def test_a_plain_compressed_16_bit_png_comes_out_in_exact_millimetres(self):
        out = self.decode(message(png16(self.picture)))
        self.assertTrue(out['isdone'], out)
        self.assertEqual(out['im'].dtype, numpy.uint16)
        numpy.testing.assert_array_equal(out['im'], self.picture)  # the millimetres are kept, not scaled to 8 bit

    def test_the_compressedDepth_transport_with_its_12_byte_header_gives_the_same_picture(self):
        out = self.decode(message(HEADER + png16(self.picture), '16UC1; compressedDepth png'))
        numpy.testing.assert_array_equal(out['im'], self.picture)

    def test_the_picture_is_two_dimensional_so_the_dashboard_takes_it_for_depth(self):
        out = self.decode(message(png16(self.picture)))
        self.assertEqual(out['im'].shape, (24, 32))  # robot_agent/api/camera.py: a 2-D uint16 array is depth

    def test_a_png_that_is_not_16_bit_is_refused_not_shown_as_depth(self):
        eight_bit = (self.picture // 8).astype(numpy.uint8)
        out = self.decode(message(png16(eight_bit)))
        self.assertFalse(out['isdone'], out)
        self.assertNotIn('im', out)
        self.assertIn('16', out['msg'])

    def test_a_colour_png_is_refused(self):
        colour = numpy.zeros((8, 8, 3), numpy.uint16)
        out = self.decode(message(png16(colour)))
        self.assertFalse(out['isdone'], out)

    def test_damaged_or_empty_data_is_a_failed_frame_and_never_an_exception(self):
        for data in (b'', b'not a png at all', png16(self.picture)[:40]):
            with self.subTest(size=len(data)):
                out = self.decode(message(data))
                self.assertFalse(out['isdone'], out)
                self.assertTrue(out['msg'])

    def test_the_data_may_be_a_numpy_buffer_or_a_list_of_ints_as_rclpy_gives_it(self):
        data = png16(self.picture)
        for form in (numpy.frombuffer(data, numpy.uint8), list(data), bytearray(data)):
            numpy.testing.assert_array_equal(self.decode(message(form))['im'], self.picture)

    def test_the_decoder_is_the_one_the_data_file_names_for_every_depth_connection(self):
        from aiworker_robot import site, site_connections  # noqa: PLC0415
        entries = site_connections.entries_for('real')
        for name in ('wrist_l_depth', 'wrist_r_depth'):
            self.assertEqual(entries[name]['decode'], site.DECODE_DEPTH, name)
        self.assertEqual(site.DECODE_DEPTH, 'aiworker_robot.depth_codecs:decode_depth_compressed')

    @unittest.skipUnless(AGENT.is_dir(), 'needs the robot_agent checkout next to this repo')
    def test_the_dashboard_turns_the_decoded_frame_into_a_coloured_depth_picture_and_raw_millimetres(self):
        sys.path.insert(0, str(AGENT))
        self.addCleanup(sys.path.remove, str(AGENT))
        try:
            from robot_agent.api import camera  # noqa: PLC0415
        except ImportError as err:  # fastapi is the agent's, not ours
            self.skipTest('robot_agent.api.camera is not importable here: %s' % err)
        frame = self.decode(message(png16(self.picture)))
        coloured = camera._decode_frame(frame, {'mode': 'colored'})
        self.assertIn('depth', coloured)  # a JPEG of the colour map
        self.assertEqual(sorted(coloured['depth_meta']), ['dmax', 'dmin', 'mode'])
        raw = camera._decode_frame(frame, {'mode': 'raw'})
        self.assertEqual((raw['depth_h'], raw['depth_w']), (24, 32))


if __name__ == '__main__':
    unittest.main()
