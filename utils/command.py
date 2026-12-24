from __future__ import annotations

import subprocess
from pathlib import Path


def run(cmd: list[str], cwd: Path | None = None, check: bool = True) -> int:
    """Run a subprocess command and stream output."""
    print("$", " ".join(cmd))
    return subprocess.run(cmd, cwd=cwd, check=check).returncode
