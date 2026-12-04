"""make check-robot starts this repo's own service (card_service), built as the sim runs it."""
import offline_guard  # noqa: F401, I001  (first: the suite must not reach a running sim)
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # the helpers next to the tests, also under -m unittest
import test_motion_provider as fakes  # noqa: E402  (the fake robot; it also sets the import paths)
from body_needed import needs_body  # noqa: E402


@needs_body
class CardService(unittest.TestCase):
    def test_the_factory_serves_this_robots_service_with_motion_on(self):
        from aiworker_robot import service

        provider, _ = fakes.provider(self)
        made = service.card_service(provider.api)
        self.addCleanup(made.close)
        self.assertIsInstance(made, service.AiworkerService)
        self.assertIsNotNone(made.motion)  # without it a foreign page's POST is not judged
        self.assertFalse(made.allow_remote)


if __name__ == '__main__':
    unittest.main()
