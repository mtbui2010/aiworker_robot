"""The launcher's default API port is the mujoco sim port of robot_body's registry (slot 1)."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

from aiworker_robot import serve


class ServeDefaultPort(unittest.TestCase):
    def test_default_port_is_the_mujoco_sim_api_port(self):
        self.assertEqual(serve.parse_args([]).port, 21021)

    def test_default_matches_robot_body_registry(self):
        try:
            from robot_body.ports import slots
        except ImportError:
            self.skipTest('robot_body not importable')
        self.assertEqual(serve.parse_args([]).port, slots.ports_for(1, 'humble', 'mujoco').api)


if __name__ == '__main__':
    unittest.main()
