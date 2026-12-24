"""GitHub Actions workflow generation for Android APK builds.

Reads ``github_actions`` config from ``version.json`` and generates a
``.github/workflows/build.yml`` file for CI.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

WORKFLOW_FILENAME = "build.yml"
WORKFLOW_DIR = ".github/workflows"


def _default_workflow(config: dict[str, Any]) -> dict:
    """Build a workflow dict from the user's github_actions config + sensible defaults."""
    os_val = config.get("os", "ubuntu-latest")
    jdk = config.get("jdk_version", 17)
    gradle_task = config.get("gradle_task", "assembleDebug")
    artifact_name = config.get("artifact_name", "app-debug.apk")
    artifact_path = config.get(
        "artifact_path",
        "android/app/build/outputs/apk/debug/app-debug.apk",
    )
    sdk_packages = config.get("sdk_packages") or []

    sdk_setup = [
        'SDK_ROOT="${ANDROID_HOME:-/usr/local/lib/android/sdk}"',
        'echo "ANDROID_HOME=$SDK_ROOT" >> "$GITHUB_ENV"',
        'echo "ANDROID_SDK_ROOT=$SDK_ROOT" >> "$GITHUB_ENV"',
        'SDKM="$(find "$SDK_ROOT" -path "*/cmdline-tools/*/bin/sdkmanager" | sort | tail -n 1)"',
        'if [ -n "$SDKM" ]; then',
        '  yes | "$SDKM" --licenses > /dev/null || true',
    ]
    if sdk_packages:
        joined = " ".join(f'"{pkg}"' for pkg in sdk_packages)
        sdk_setup.append(f'  "$SDKM" --install {joined} || true')
    sdk_setup.append('fi')
    sdk_setup_script = "\n".join(sdk_setup)

    return {
        "name": "Android APK Build",
        "on": {
            "push": {"branches": ["main", "master"]},
            "pull_request": {"branches": ["main", "master"]},
            "workflow_dispatch": {},
        },
        "jobs": {
            "build": {
                "runs-on": os_val,
                "steps": [
                    {"name": "Checkout", "uses": "actions/checkout@v4"},
                    {
                        "name": "Set up JDK",
                        "uses": "actions/setup-java@v4",
                        "with": {
                            "distribution": "temurin",
                            "java-version": str(jdk),
                        },
                    },
                    {
                        "name": "Set up Android SDK",
                        "run": sdk_setup_script,
                    },
                    {
                        "name": "Cache Gradle",
                        "uses": "actions/cache@v4",
                        "with": {
                            "path": "~/.gradle/caches\n~/.gradle/wrapper",
                            "key": "${{ runner.os }}-gradle-${{ hashFiles('**/*.gradle*', '**/gradle-wrapper.properties') }}",
                            "restore-keys": "${{ runner.os }}-gradle-",
                        },
                    },
                    {
                        "name": "Grant execute permission for gradlew",
                        "run": "chmod +x android/gradlew",
                    },
                    {
                        "name": "Build APK",
                        "run": f"cd android && ./gradlew {gradle_task}",
                    },
                    {
                        "name": "Upload APK",
                        "uses": "actions/upload-artifact@v4",
                        "with": {
                            "name": artifact_name,
                            "path": artifact_path,
                        },
                    },
                ],
            }
        },
    }


def _dict_to_yaml(data: dict, indent: int = 0) -> str:
    """Simple YAML serializer (no dependencies)."""
    lines: list[str] = []
    prefix = " " * indent
    for key, value in data.items():
        k = str(key)
        if isinstance(value, dict):
            lines.append(f"{prefix}{k}:")
            for line in _dict_to_yaml(value, indent + 2).split("\n"):
                lines.append(f"{line}")
        elif isinstance(value, list):
            lines.append(f"{prefix}{k}:")
            for item in value:
                if isinstance(item, dict):
                    inner = _dict_to_yaml(item, indent + 4).split("\n")
                    # First line merges with "- "
                    lines.append(f"{prefix}- {inner[0].lstrip()}")
                    for r in inner[1:]:
                        # Strip the inner indent, re-indent to same level as the list item
                        stripped = r[len(" " * (indent + 4)):] if r.startswith(" " * (indent + 4)) else r
                        lines.append(f"{prefix}  {stripped}")
                else:
                    scalar = _yaml_scalar(item, indent + 4)
                    if "\n" in scalar:
                        lines.append(f"{prefix}- {scalar}")
                    else:
                        lines.append(f"{prefix}- {scalar}")
        else:
            scalar = _yaml_scalar(value, indent + 2)
            if "\n" in scalar:
                lines.append(f"{prefix}{k}: {scalar}")
            else:
                lines.append(f"{prefix}{k}: {scalar}")
    return "\n".join(lines)


def _yaml_scalar(value: Any, indent: int = 0) -> str:
    """Serialize a scalar value to YAML (string, bool, int).

    If the string contains newlines, outputs a YAML block scalar (``|``).
    """
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    s = str(value)
    if "\n" in s.rstrip("\n"):
        # Block scalar
        lines = s.rstrip("\n").split("\n")
        result = "|\n"
        pad = " " * (indent + 2)
        for line in lines:
            result += f"{pad}{line}\n"
        return result.rstrip("\n")
    if any(c in s for c in (":", "#", "{", "}", "[", "]", ",", "&", "*", "?", "|", "-", "<", ">", "=", "!", "%", "@", "`")):
        return f'"{s}"'
    return s


def generate_workflow(config_gh: dict[str, Any], project_root: Path) -> Path | None:
    """Generate ``.github/workflows/build.yml`` from the *config_gh* dict.

    Returns the path to the generated file, or ``None`` if disabled.
    """
    if not isinstance(config_gh, dict):
        return None
    if not config_gh.get("enabled", True):
        return None

    workflow = _default_workflow(config_gh)
    yaml = _dict_to_yaml(workflow)

    workflow_dir = project_root / WORKFLOW_DIR
    workflow_dir.mkdir(parents=True, exist_ok=True)
    dest = workflow_dir / WORKFLOW_FILENAME

    # Only write if content changed (avoid unnecessary git diffs)
    if dest.is_file() and dest.read_text(encoding="utf-8") == yaml:
        return dest

    dest.write_text(yaml + "\n", encoding="utf-8")
    print(f"Generated: {dest}")
    return dest
