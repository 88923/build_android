from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from build_android.utils.paths import VERSION_FILE, get_version_file

AUTO_BUMP: bool = True
BUMP_ON_ACTIONS: tuple[str, ...] = ("all", "build")
SHOULD_ASK: bool = False


def read_should_ask(version_data: dict) -> bool:
    """Return whether the user should be prompted for a version bump."""
    return bool(SHOULD_ASK)


def update_version(bump: bool = False, set_version: str | None = None) -> dict:
    """Create/update version.json; optionally bump patch or set explicit version."""
    vfile = get_version_file()
    if vfile.exists():
        try:
            data = json.loads(vfile.read_text(encoding="utf-8"))
        except Exception:
            data = {}
    else:
        data = {}

    data.setdefault("version", "1.0.0")
    data.setdefault("build_number", 0)
    data.setdefault("author", {"name": "Your Name", "github": "https://github.com/your-username"})
    data.setdefault("product", "AndroidApp")
    data.setdefault("company", "Your Company")
    data.setdefault("copyright", "Copyright © 2026 Your Name")
    data.setdefault("license", "Proprietary")

    if set_version:
        data["version"] = set_version
        data["build_number"] = int(data.get("build_number", 0)) + 1
    elif bump:
        try:
            major, minor, patch = [int(x) for x in str(data["version"]).split(".")[:3]]
            patch += 1
            data["version"] = f"{major}.{minor}.{patch}"
            data["build_number"] = int(data.get("build_number", 0)) + 1
        except Exception:
            data["version"] = "1.0.1"
            data["build_number"] = int(data.get("build_number", 0)) + 1

    data["build_date"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        vfile.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        VERSION_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Version: {data['version']} (Build {data['build_number']}) @ {data['build_date']}")
    return data
