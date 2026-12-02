import unittest

import aiworker_robot


class Smoke(unittest.TestCase):
    def test_imports(self):
        self.assertEqual(aiworker_robot.__name__, 'aiworker_robot')
