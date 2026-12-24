from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ProjectConfig:
    """Configuration for an Android project build, read from version.json."""

    android_dir: str = "android"
    app_module: str = "app"
    build_variant: str = "debug"
    apk_name: str = "App-debug.apk"
    app_name: str = "App"
    signing: dict[str, Any] | None = None

    # Android identity & SDK
    application_id: str = "com.example.app"
    min_sdk: int = 24
    target_sdk: int = 34
    compile_sdk: int = 34

    # Permissions injected into AndroidManifest.xml
    permissions: list = field(default_factory=list)

    # GitHub Actions CI
    github_actions: dict[str, Any] | None = None

    @property
    def apk_output_dir(self) -> str:
        """Relative path from android_dir to the Gradle APK output folder."""
        return f"{self.app_module}/build/outputs/apk/{self.build_variant}"


def _coerce_int(val: Any, default: int) -> int:
    """Try to coerce *val* to int; return *default* on failure."""
    if val is None:
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def load_config(project_root: Path | str) -> ProjectConfig | None:
    """Read Android build config from *project_root*/version.json.

    Fields are read from the top level of version.json (no nested wrapper key).

    Returns a fully-populated ``ProjectConfig`` if the file exists with the
    required fields; returns ``None`` if the file is missing or unparseable.
    """
    project_root = Path(project_root).resolve()
    version_file = project_root / "version.json"
    if not version_file.is_file():
        return None

    try:
        data = json.loads(version_file.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None

    # Read android fields from top level (no wrapper key)
    android_dir = data.get("android_dir")
    if not android_dir:
        return None  # no android config at all

    permissions_raw = data.get("permissions")
    permissions: list = []
    if isinstance(permissions_raw, list):
        permissions = permissions_raw

    gh_raw = data.get("github_actions")
    github_actions: dict | None = None
    if isinstance(gh_raw, dict):
        github_actions = gh_raw

    return ProjectConfig(
        android_dir=str(android_dir),
        app_module=str(data.get("app_module", "app")),
        build_variant=str(data.get("build_variant", "debug")),
        apk_name=str(data.get("apk_name", "App-debug.apk")),
        app_name=str(data.get("app_name", "AndroidApp")),
        signing=data.get("signing"),
        application_id=str(data.get("application_id", "com.example.app")),
        min_sdk=_coerce_int(data.get("min_sdk"), 24),
        target_sdk=_coerce_int(data.get("target_sdk"), 34),
        compile_sdk=_coerce_int(data.get("compile_sdk"), 34),
        permissions=permissions,
        github_actions=github_actions,
    )
