"""A stand-in for the parts of robot_agent a vision find uses: the `detector` AI card and the thresholds.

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


FIRST = {'line': 0, 'label': '127.0.0.1:11435', 'model': 'test-model', 'fallback': False}
RESERVE = {'line': 1, 'label': 'reserve-host:11435', 'model': 'other-model', 'fallback': True}


class CardError(Exception):
    pass


class CardNotConfigured(CardError):
    pass


class FakeDetector:
    """`answer(words, image)` gives the detections; `calls` keeps what was asked."""

    def __init__(self, answer=lambda words, image: []):
        self.answer = answer
        self.calls = []
        self.declared = True   # False: there is no detector card
        self.broken = None     # a message: the card exists but cannot be used
        self.served = [FIRST]  # the line of each request in turn; the last one stays
        self.asked = []        # (name, kind) of every card looked up
        self.running = True    # False: no agent runs in this process (a bare script)
        self.thresholds = dict(THRESHOLDS)

    def install(self, test):
        """Replace robot_agent in sys.modules until the test ends."""
        detector = self

        class Card:
            used = None  # set by a request that was answered

            def predict(self, image, prompt, **thresholds):  # no model: the line's
                detector.calls.append(dict(thresholds, prompt=prompt))
                asked = [words.strip() for words in prompt.split('.') if words.strip()]  # "a. b." = two names
                found = [one for words in asked for one in detector.answer(words, image)]
                self.used = dict(detector.served.pop(0) if len(detector.served) > 1 else detector.served[0])
                return SimpleNamespace(detections=found)

        def ai(name, kind=None):
            detector.asked.append((name, kind))
            if detector.broken:
                raise CardError(detector.broken)
            if not detector.declared:
                raise CardNotConfigured("no card %s" % name)  # the type tells, not the words
            return Card()

        def current():
            if not detector.running:
                raise RuntimeError('No active AgentState')
            return SimpleNamespace()

        modules = {name: types.ModuleType(name) for name in
                   ('robot_agent', 'robot_agent.core', 'robot_agent.core.ai_cards', 'robot_agent.skill_configs',
                    'robot_agent.state')}
        for name, module in modules.items():
            module.__path__ = []
            if '.' in name:
                parent, child = name.rsplit('.', 1)
                setattr(modules[parent], child, module)
        modules['robot_agent.state'].current = current
        modules['robot_agent.core.ai_cards'].ai = ai
        modules['robot_agent.core.ai_cards'].CardError = CardError
        modules['robot_agent.core.ai_cards'].CardNotConfigured = CardNotConfigured
        modules['robot_agent.skill_configs'].FIND_CONFIGS = detector.thresholds
        patcher = mock.patch.dict(sys.modules, modules)
        patcher.start()
        test.addCleanup(patcher.stop)
        return self
