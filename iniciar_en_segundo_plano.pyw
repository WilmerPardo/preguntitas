"""Inicia el agente visual de Windows sin abrir una consola."""

import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    project_dir = Path(__file__).resolve().parent
    venv_dir = project_dir / ".venv"
    python = venv_dir / "Scripts" / "python.exe"
    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"

    with (
        (venv_dir / "agent-background.stdout.log").open("wb") as stdout,
        (venv_dir / "agent-background.stderr.log").open("wb") as stderr,
    ):
        result = subprocess.run(
            [str(python), "-u", str(project_dir / "agent_client.py")],
            cwd=project_dir,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=stderr,
            creationflags=subprocess.CREATE_NO_WINDOW,
            check=False,
        )
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
