from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .paths import BUILD_ANDROID, ROOT


def ensure_build_android_defaults() -> None:
    """Create default README.txt, LICENSE.txt and version.json if missing."""
    BUILD_ANDROID.mkdir(parents=True, exist_ok=True)

    # README
    readme = ROOT / "README.txt"
    if not readme.exists():
        try:
            readme.write_text(
                "Project README\n\nThis project uses the build_android helper to produce Android APKs.\n",
                encoding="utf-8",
            )
            print(f"Created default: {readme}")
        except Exception:
            pass

    # LICENSE
    licensef = ROOT / "LICENSE.txt"
    if not licensef.exists():
        try:
            licensef.write_text(
                "Copyright (c) 2026 Your Name\n\nReplace this file with your own license.\n",
                encoding="utf-8",
            )
            print(f"Created default: {licensef}")
        except Exception:
            pass

    # version.json with fields expected by build code
    versionf = ROOT / "version.json"
    if not versionf.exists():
        try:
            default = {
                "version": "1.0.0",
                "build_number": 0,
                "build_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "author": {"name": "Your Name", "github": "https://github.com/your-username"},
                "product": "AndroidApp",
                "company": "Your Company",
                "copyright": "Copyright © 2026 Your Name",
                "license": "Proprietary",
                "android_dir": "android",
                "app_module": "app",
                "build_variant": "debug",
                "apk_name": "App-debug.apk",
                "app_name": "App",
                "application_id": "com.example.app",
                "min_sdk": 24,
                "target_sdk": 34,
                "compile_sdk": 34,
                "permissions": [],
                "github_actions": {
                    "enabled": False,
                    "os": "ubuntu-latest",
                    "jdk_version": 17,
                    "gradle_task": "assembleDebug",
                    "artifact_name": "app-debug.apk",
                    "artifact_path": "android/app/build/outputs/apk/debug/app-debug.apk",
                },
            }
            versionf.write_text(json.dumps(default, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"Created default: {versionf}")
        except Exception:
            pass
