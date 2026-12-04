import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import unittest

import aiworker_robot


class Smoke(unittest.TestCase):
    def test_imports(self):
        self.assertEqual(aiworker_robot.__name__, 'aiworker_robot')
