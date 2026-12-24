from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Sequence

from build_android.android.config import ProjectConfig, load_config
from build_android.android.github_actions import generate_workflow
from build_android.android.manifest import inject_permissions_into_manifest
from build_android.utils import prereqs
from build_android.utils.paths import ROOT


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}")


def run_cmd(
    cmd: Sequence[str],
    cwd: Path | None = None,
    *,
    compile_sdk: int = prereqs.DEFAULT_COMPILE_SDK,
    sdk_packages: list[str] | None = None,
) -> None:
    """Run a subprocess; raise ``SystemExit`` on non-zero return.

    When the failure points at a missing system tool (Java, Android SDK,
    Gradle), the setup GUI is offered and the command is retried
    automatically after tools are installed.
    """
    prereqs.configure_managed_environment()
    log(f"Running: {' '.join(cmd)}")
    shell = sys.platform == "win32"
    offered: set[str] = set()
    attempts = 0

    def maybe_setup(missing: list[str]) -> bool:
        nonlocal attempts
        if attempts >= 3 or not [key for key in missing if key not in offered]:
            return False
        offered.update(missing)
        attempts += 1
        return _offer_setup(missing, compile_sdk, sdk_packages)

    while True:
        try:
            result = subprocess.run(
                cmd,
                cwd=cwd,
                capture_output=True,
                text=True,
                shell=shell,
                env=os.environ.copy(),
            )
        except FileNotFoundError:
            if cmd and cmd[0] == "gradle" and maybe_setup(["gradle"]):
                continue
            raise

        if result.stdout:
            for line in result.stdout.strip().splitlines():
                log(line)
        if result.returncode == 0:
            return

        if result.stderr:
            for line in result.stderr.strip().splitlines():
                log(f"ERROR: {line}")

        missing = prereqs.detect_missing_tools(f"{result.stdout}\n{result.stderr}")
        if maybe_setup(missing):
            continue

        raise SystemExit(1)


def _offer_setup(missing: list[str], compile_sdk: int, sdk_packages: list[str] | None) -> bool:
    from build_android.utils.setup_gui import offer_install

    if not offer_install(missing, compile_sdk=compile_sdk, sdk_packages=sdk_packages):
        return False
    prereqs.configure_managed_environment()
    log("Retrying command after installing missing tools...")
    return True


def run_gradle(
    android_dir: Path,
    task: str,
    *,
    compile_sdk: int = prereqs.DEFAULT_COMPILE_SDK,
    sdk_packages: list[str] | None = None,
) -> None:
    """Run a Gradle task (e.g. ``assembleDebug``) inside *android_dir*."""
    if sys.platform == "win32":
        gradlew = android_dir / "gradlew.bat"
    else:
        gradlew = android_dir / "gradlew"

    gradle_cmd: list[str] = [str(gradlew)] if gradlew.is_file() else ["gradle"]
    run_cmd(
        gradle_cmd + [task],
        cwd=android_dir,
        compile_sdk=compile_sdk,
        sdk_packages=sdk_packages,
    )


def discover_apk(apk_output_dir: Path) -> Path | None:
    """Return the first signed APK found under *apk_output_dir*."""
    if not apk_output_dir.is_dir():
        return None
    for f in os.listdir(str(apk_output_dir)):
        if f.endswith(".apk") and "-unsigned" not in f:
            return apk_output_dir / f
    return None


def copy_apk_to_dist(apk_path: Path, dist_dir: Path, apk_name: str, source_mtime: float = 0) -> Path:
    """Copy *apk_path* to *dist_dir*/*apk_name* and log the result.

    After copying, verifies the destination file's mtime is within the last
    60 seconds as a sanity check. If *source_mtime* is given, also warns when
    the source APK was not rebuilt by Gradle.
    """
    dist_dir.mkdir(parents=True, exist_ok=True)
    dest = dist_dir / apk_name
    shutil.copy(str(apk_path), str(dest))

    # Force current timestamp on the destination (copy doesn't preserve old one)
    os.utime(dest, None)

    size_mb = dest.stat().st_size / (1024 * 1024)
    now = time.time()
    dest_age = now - dest.stat().st_mtime

    if source_mtime and (now - source_mtime) > 60:
        log(f"NOTE: Source APK was {now - source_mtime:.0f}s old - Gradle did not rebuild.")
        log(f"      APK content may be stale. Run 'python build.py clean' first.")

    if dest_age > 60:
        log(f"WARNING: Destination mtime is {dest_age:.0f}s old - unexpected!")
    else:
        log(f"APK: {dest} ({size_mb:.1f} MB)")
    return dest


def build_android(
    project_root: Path | str | None = None,
    config: ProjectConfig | None = None,
) -> int:
    """Build an Android APK for the project at *project_root*.

    1. Load configuration from *project_root*/version.json (or use *config*).
    2. Run Gradle ``assemble<Variant>``.
    3. Find the built APK.
    4. Copy it to ``<project_root>/dist/``.

    Returns 0 on success, 1 on failure.
    """
    if project_root is None:
        project_root = ROOT

    project_root = Path(project_root).resolve()

    # Config
    if config is None:
        config = load_config(project_root)

    if config is None:
        log("No android config found in version.json - skipping build.")
        return 0

    prereqs.configure_managed_environment()

    print("=" * 50)
    print(f"  {config.app_name} - Android Build ({config.build_variant})")
    print("=" * 50)

    # Permissions injection
    android_dir = project_root / config.android_dir
    if config.permissions:
        manifest_path = android_dir / config.app_module / "src" / "main" / "AndroidManifest.xml"
        if manifest_path.is_file():
            added = inject_permissions_into_manifest(manifest_path, config.permissions)
            if added:
                log(f"Injected {added} permission(s) into {manifest_path.name}")

    # Gradle
    sdk_packages = None
    if isinstance(config.github_actions, dict) and isinstance(config.github_actions.get("sdk_packages"), list):
        sdk_packages = [str(pkg) for pkg in config.github_actions["sdk_packages"]]

    task = f"assemble{config.build_variant.capitalize()}"
    run_gradle(android_dir, task, compile_sdk=config.compile_sdk, sdk_packages=sdk_packages)

    # APK discovery
    apk_dir = android_dir / config.apk_output_dir
    apk = discover_apk(apk_dir)
    if config.github_actions:
        generate_workflow(config.github_actions, project_root)

    if apk is None:
        log(f"ERROR: APK not found in {apk_dir}")
        return 1

    # Copy to dist
    dist_dir = project_root / "dist"
    source_mtime = apk.stat().st_mtime  # capture before copy
    copy_apk_to_dist(apk, dist_dir, config.apk_name, source_mtime=source_mtime)

    log("Done!")
    return 0


if __name__ == "__main__":
    sys.exit(build_android())
