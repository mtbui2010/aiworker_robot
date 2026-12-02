"""The RobotAdapter of aiworker_robot: the namemap shim over the manifest (see robot_agent docs/contract.md)."""
from pathlib import Path

from robot_agent.contract import Manifest, NamemapAdapter

from . import sage_namemap


class Adapter(NamemapAdapter):
    def __init__(self):
        super().__init__(sage_namemap, Manifest.from_yaml(Path(__file__).with_name('manifest.yaml')))
