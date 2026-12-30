import subprocess
import sys
from pathlib import Path
from runpy import run_path
from unittest.mock import call, patch

import pytest
from pytest_bdd import scenarios, then, when


pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows terminal launcher")
PROJECT_ROOT = Path(__file__).resolve().parents[2]

scenarios("quick_launch.feature")


@when("I run the launcher from outside the project directory", target_fixture="terminal_launches")
def run_launcher(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with patch("subprocess.Popen") as popen:
        run_path(str(PROJECT_ROOT / "launch_dev.py"), run_name="__main__")
    return popen.call_args_list


@then("each development server starts in its own terminal from its project folder")
def check_terminal_launches(terminal_launches):
    assert terminal_launches == [
        call(
            [
                "cmd.exe", "/d", "/k", r".venv\Scripts\python.exe",
                "-m", "uvicorn", "main:app", "--reload",
            ],
            cwd=PROJECT_ROOT / "backend",
            creationflags=subprocess.CREATE_NEW_CONSOLE,
        ),
        call(
            [
                "cmd.exe", "/d", "/k", "npm.cmd", "run", "dev", "--",
                "--host", "127.0.0.1", "--strictPort", "--bypass-lock",
            ],
            cwd=PROJECT_ROOT / "frontend",
            creationflags=subprocess.CREATE_NEW_CONSOLE,
        ),
    ]
