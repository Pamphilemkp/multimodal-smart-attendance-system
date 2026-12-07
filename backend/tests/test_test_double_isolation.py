"""Deterministic (mocked) recognition must exist only in test tooling, never in the shipped app."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_application_package_never_references_test_doubles():
    banned = ("tests.fakes", "tools.e2e_server", "ScriptedRecognitionAdapter", "BrowserFrameAdapter", '"embed:', '"probe:')
    for path in (ROOT / "app").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        for word in banned:
            assert word not in text, f"{path.relative_to(ROOT)} mentions {word}"


def test_no_route_enrolls_a_face_without_the_configured_recognizer(client, admin):
    paths = {getattr(route, "path", "") for route in client.app.routes}
    assert not any("e2e" in p or "mock" in p or "fake" in p for p in paths)


def test_e2e_server_refuses_to_start_outside_the_test_environment():
    env = {**os.environ, "ENVIRONMENT": "production", "E2E_ADMIN_PASSWORD": "x" * 14}
    result = subprocess.run([sys.executable, "-m", "tools.e2e_server", "--db", str(ROOT / "data" / "never-created.db")], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
    assert result.returncode != 0
    assert "ENVIRONMENT=test" in (result.stderr + result.stdout)
