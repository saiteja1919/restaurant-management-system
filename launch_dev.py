"""Start the backend and frontend development servers in Windows terminals."""

import subprocess
from pathlib import Path


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parent
    subprocess.Popen(
        [
            "cmd.exe", "/d", "/k", r".venv\Scripts\python.exe",
            "-m", "uvicorn", "main:app", "--reload",
        ],
        cwd=project_root / "backend",
        creationflags=subprocess.CREATE_NEW_CONSOLE,
    )
    subprocess.Popen(
        # Windows can reuse the PID recorded in a stale Vite lock. The fixed
        # port still prevents another dev server from listening on this address.
        [
            "cmd.exe", "/d", "/k", "npm.cmd", "run", "dev", "--",
            "--host", "127.0.0.1", "--strictPort", "--bypass-lock",
        ],
        cwd=project_root / "frontend",
        creationflags=subprocess.CREATE_NEW_CONSOLE,
    )
