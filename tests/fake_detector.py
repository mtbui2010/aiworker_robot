"""A stand-in for the parts of robot_agent a vision find uses: the detector role, the thresholds and the pool.

Modules put into sys.modules for one test, so the tests need neither robot_agent nor a vision server.
"""
import sys
import types
from types import SimpleNamespace
from unittest import mock

THRESHOLDS = {'box_threshold': 0.35, 'text_threshold': 0.3, 'trials': 1, 'look_head_ry': 35,
              'colour_hues_deg': {'red': [340, 15], 'yellow': [45, 75], 'blue': [200, 260]}}


def seen(words, box, score):
    """One detection as visionserve gives it: box = [x0, y0, x1, y1] here, [x, y, w, h] on the wire."""
    x0, y0, x1, y1 = box
    return SimpleNamespace(cls=words, bbox=[x0, y0, x1 - x0, y1 - y0], conf=score)


class FakeDetector:
    """`answer(words, image)` gives the detections; `calls` keeps what was asked."""

    def __init__(self, answer=lambda words, image: []):
        self.answer = answer
        self.calls = []
        self.declared = True   # False: SERVER_CONFIGS has no detector role
        self.broken = None     # a message: the role is declared but cannot be used
        self.thresholds = dict(THRESHOLDS)

    def install(self, test):
        """Replace robot_agent in sys.modules until the test ends."""
        detector = self

        class ServerRoleError(ValueError):
            pass

        def server_role(role, kind=None):
            if detector.broken:
                raise ServerRoleError(detector.broken)
            if not detector.declared:
                return None
            return SimpleNamespace(role=role, kind=kind, model='test-model', pool='test-pool')

        class PoolProxy:
            def __init__(self, pool):
                self.pool = pool

            def predict(self, model, image, prompt, **thresholds):
                detector.calls.append(dict(thresholds, model=model, prompt=prompt))
                asked = [words.strip() for words in prompt.split('.') if words.strip()]  # "a. b." = two names
                return SimpleNamespace(detections=[found for words in asked for found in detector.answer(words, image)])

        modules = {name: types.ModuleType(name) for name in
                   ('robot_agent', 'robot_agent.core', 'robot_agent.core.server_configs', 'robot_agent.connect',
                    'robot_agent.connect.pool', 'robot_agent.skill_configs')}
        for name, module in modules.items():
            module.__path__ = []
            if '.' in name:
                parent, child = name.rsplit('.', 1)
                setattr(modules[parent], child, module)
        modules['robot_agent.core.server_configs'].server_role = server_role
        modules['robot_agent.core.server_configs'].ServerRoleError = ServerRoleError
        modules['robot_agent.connect.pool'].PoolProxy = PoolProxy
        modules['robot_agent.skill_configs'].FIND_CONFIGS = detector.thresholds
        patcher = mock.patch.dict(sys.modules, modules)
        patcher.start()
        test.addCleanup(patcher.stop)
        return self
