"""Shared setup of the real-robot service tests: a profile with the SG2 limits, a FakeLink, a RealApi, a service.

Nothing here can touch a robot: the only link is FakeLink, and `offline_guard` (imported first by the test
modules) refuses every connection except to the loopback ports this process bound itself.
"""
import os
import tempfile
import threading
import unittest
from pathlib import Path

import yaml

from aiworker_robot.real.api import RealApi
from aiworker_robot.real.link import FakeLink
from aiworker_robot.real.profile import load_real_profile
from aiworker_robot.real.safety import SafetyConfig
from aiworker_robot.real.service import RealService

REPO = Path(__file__).resolve().parents[1]
FIXTURE_PROFILE = 'ffw_sg2fix'  # the file written below, in a temporary folder
# SG2 limits that differ from the BG2 file (profile/ffw_bg2.yaml): the test must read them from the profile
SG2_DIFFERENT = {'arm_l_joint7': (-1.5804, 1.8201), 'arm_r_joint7': (-1.8201, 1.5804), 'arm_r_joint2': (-3.14, 0.0)}
_folder = []  # the temporary folder, made once
_folder_cache = {}  # the loaded profile, made once


def profile_dir():
    """A folder with FIXTURE_PROFILE.yaml: the BG2 profile with the SG2 limits of the contract."""
    if not _folder:
        folder = Path(tempfile.mkdtemp(prefix='real_profile_'))
        data = yaml.safe_load((REPO / 'profile' / 'ffw_bg2.yaml').read_text())
        data['name'] = 'ffw_sg2'  # the fixture stands for the SG2 profile: the controllers file is the SG2's
        for joint in data['joints']:
            if joint['name'] in SG2_DIFFERENT:
                joint['lower']['value'], joint['upper']['value'] = SG2_DIFFERENT[joint['name']]
        (folder / (FIXTURE_PROFILE + '.yaml')).write_text(yaml.safe_dump(data))
        _folder.append(folder)
    return _folder[0]


def real_profile():
    """The loaded profile, made once (it is immutable data)."""
    if 'profile' not in _folder_cache:
        _folder_cache['profile'] = load_real_profile(FIXTURE_PROFILE, profile_dir())
    return _folder_cache['profile']


class RealServiceTest(unittest.TestCase):
    """A RealApi on a FakeLink behind a RealService; AIWORKER_SCENE_URL points the skills at it."""

    config = {}  # SafetyConfig fields a test class changes
    kinematics = None  # an ArmKinematics, or None (no tool pose, no straight line)
    latch_dir = None  # a folder for the saved e-stop latch, or None (no file)
    base = False  # True: the FakeLink has a mobile base (a point that follows base commands) and a lidar

    def setUp(self):
        self.profile = real_profile()
        self.link = FakeLink(self.profile.joint_names(), base=self.base)
        old = os.environ.get('AIWORKER_SCENE_URL')
        self.addCleanup(lambda: os.environ.pop('AIWORKER_SCENE_URL', None) if old is None
                        else os.environ.__setitem__('AIWORKER_SCENE_URL', old))
        self.build()

    def build(self):
        """(Re)build the api and the service on the same link, for example after a changed latch folder."""
        self.api = RealApi(self.profile, self.link, SafetyConfig(**self.config), kinematics=self.kinematics,
                           latch_dir=self.latch_dir, watchdog=False)
        self.service = RealService(self.api, '127.0.0.1', 0)
        self.service.start()
        self.addCleanup(self.service.close)
        self.addCleanup(self.api.close)
        self.url = 'http://127.0.0.1:%d' % self.service.port
        os.environ['AIWORKER_SCENE_URL'] = self.url  # the skills find the service here

    def run_in_thread(self, func, *args):
        """Run `func` in a thread; returns (thread, outcome dict with 'value')."""
        outcome = {}

        def work():
            outcome['value'] = func(*args)

        thread = threading.Thread(target=work, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        return thread, outcome
