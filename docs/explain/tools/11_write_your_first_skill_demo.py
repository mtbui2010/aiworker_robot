"""Call the exercise skill `list_places` through the robot_agent API with a test client (no server, no sim, no network).

Run from the repo root:  PYTHONPATH=.:<robot_agent>:<robot_body> python -B docs/explain/tools/11_write_your_first_skill_demo.py
It needs the exercise of docs/explain/11_write_your_first_skill.md done first (the skill must be registered).
"""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # the repo root
sys.path.insert(0, str(ROOT / 'tests'))  # the guard that keeps tests away from a running sim
import offline_guard  # noqa: E402,F401  (first: no connection to a real service)

PACKAGE = 'aiworker_robot'
LOCAL = ('127.0.0.1', 50000)  # the API accepts commands only from this computer or its network


def main():
    os.environ['ROBOT_AGENT_ROS'] = 'off'  # a simulated robot needs no ROS
    from fastapi.testclient import TestClient
    from robot_agent.app_factory import create_app

    from aiworker_robot import site
    with tempfile.TemporaryDirectory() as tmp:
        # a throw-away site folder: nothing of the repo is written
        app = create_app(PACKAGE, config_dir=site.write_site(tmp), location=site.SITE)
        client = TestClient(app, client=LOCAL)
        listed = [skill['name'] for skill in client.get('/skills').json()]
        print('GET /skills ->', len(listed), 'skills; list_places listed:', 'list_places' in listed)
        # (path, body) of each call; the second one filters, the third one fails on purpose
        for body in ({}, {'inputs': 'bench'}, {'inputs': 'roof'}):
            answer = client.post('/skill/list_places', json=body)
            print('POST /skill/list_places', json.dumps(body), '->', answer.status_code)
            print('   ', json.dumps(answer.json()))


if __name__ == '__main__':
    main()
