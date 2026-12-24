from __future__ import annotations

import os
from pathlib import Path

# Path of the package/module itself.
BUILD_ANDROID = Path(__file__).resolve().parent.parent

# Choose target project root.
# Priority:
# 1) explicit override via env var BUILD_ANDROID_ROOT
# 2) vendored mode: parent of build_android when a local version.json exists there
# 3) current working directory (pip-installed mode)
_override_root = os.environ.get("BUILD_ANDROID_ROOT", "").strip()
if _override_root:
    ROOT = Path(_override_root).expanduser().resolve()
else:
    _candidate = BUILD_ANDROID.parent
    if (_candidate / "version.json").exists() and _candidate != BUILD_ANDROID:
        ROOT = _candidate
    else:
        ROOT = Path.cwd().resolve()

DIST = ROOT / "dist"
VERSION_FILE = ROOT / "version.json"


def get_version_file() -> Path:
    """Return preferred version.json (prioritize build_android/version.json)."""
    root_v = VERSION_FILE
    bf = BUILD_ANDROID / "version.json"
    return root_v if root_v.exists() else (bf if bf.exists() else root_v)
