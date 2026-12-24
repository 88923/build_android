from __future__ import annotations

import argparse
import subprocess
import sys
import traceback
from pathlib import Path

# Ensure local package modules are importable when run as a script
_CURRENT_DIR = Path(__file__).resolve().parent
_PACKAGE_PARENT = _CURRENT_DIR.parent
if str(_PACKAGE_PARENT) not in sys.path:
    sys.path.insert(0, str(_PACKAGE_PARENT))

# Ensure basic build_android assets exist before importing build helpers
try:
    from build_android.utils.bootstrap import ensure_build_android_defaults  # noqa: E402

    ensure_build_android_defaults()
except Exception as exc:
    print(f"  [INFO] Could not auto-generate default build assets: {exc}")
    print(f"  [INFO] This is non-fatal - the build will proceed with whatever files exist.")

try:
    from build_android.android.build import build_android  # noqa: E402
    from build_android.android.config import load_config as load_android_config  # noqa: E402
    from build_android.android.github_actions import generate_workflow  # noqa: E402
    from build_android.storage.versioning import (  # noqa: E402
        AUTO_BUMP,
        BUMP_ON_ACTIONS,
        read_should_ask,
        update_version,
    )
    from build_android.utils.app_info import get_app_names  # noqa: E402
    from build_android.utils.paths import ROOT  # noqa: E402
except Exception as exc:
    print("Failed to import 'build_android' package or its submodules.")
    print("Exception:")
    traceback.print_exc()
    print("\nCurrent Python sys.path (checked in this process):")
    for p in sys.path:
        try:
            print(f" - {p}")
        except Exception:
            print(" - (unprintable path)")

    print("\nQuick troubleshooting steps:")
    print(" - Ensure you're running this script from the project root (where pyproject.toml lives).")
    print(" - Install the package in editable/development mode from the repo root:")
    print("     pip install -e .")
    print(" - Or install normally: pip install .")
    print(" - If using a virtualenv/.venv, ensure it's activated.")
    raise SystemExit(1)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Android APK build script - build, clean, version manage."
    )
    parser.add_argument(
        "action",
        nargs="?",
        default="build",
        choices=["all", "clean", "version", "build", "init-ci"],
        help="Which step to run (default: build)",
    )
    parser.add_argument("--bump", action="store_true", help="Bump patch version")
    parser.add_argument("--no-bump", action="store_true", help="Do not bump version even if auto bump is enabled")
    parser.add_argument("--set-version", dest="set_version", help="Set explicit semantic version (e.g., 1.2.3)")
    parser.add_argument("--product", help="Override product/app name (default from version.json)")
    parser.add_argument("--company", help="Override company name (default from version.json)")
    parser.add_argument("--variant", help="Android build variant (debug/release)")
    parser.add_argument("--apk-name", dest="apk_name", help="Override output APK filename")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    try:
        # Clean
        if args.action in ("all", "clean"):
            print("Cleaning previous build artifacts...")
            dist_dir = ROOT / "dist"
            if dist_dir.exists():
                import shutil
                shutil.rmtree(dist_dir, ignore_errors=True)
                print(f"Removed {dist_dir}")
            if args.action == "clean":
                print("\nClean completed.")
                return 0

        # Init CI
        if args.action == "init-ci":
            android_config = load_android_config(ROOT)
            if android_config is None or android_config.github_actions is None:
                print("\n[init-ci] No 'github_actions' config found in version.json.")
                print("  Add one to generate a CI workflow, e.g.:")
                print('    "github_actions": {"enabled": true, "os": "ubuntu-latest",')
                print('                     "jdk_version": 17,')
                print('                     "gradle_task": "assembleDebug",')
                print('                     "artifact_name": "app-debug.apk",')
                print('                     "artifact_path": "android/app/build/outputs/apk/debug/app-debug.apk"}')
                return 1
            path = generate_workflow(android_config.github_actions, ROOT)
            if path:
                print(f"  {path}")
            print("\nCI workflow generated.")
            return 0

        # Version bump
        if args.action in ("all", "version", "build"):
            should_bump = False
            if args.bump:
                should_bump = True
            elif AUTO_BUMP and args.action in BUMP_ON_ACTIONS:
                should_bump = True

            if args.no_bump:
                should_bump = False

            try:
                if read_should_ask({}) and should_bump and not args.bump:
                    response = input("Should I bump the patch version? [y/N]: ").strip().lower()
                    if response not in ("y", "yes"):
                        should_bump = False
            except Exception:
                pass

            version_data = update_version(bump=should_bump, set_version=args.set_version)

            if args.action == "version":
                return 0
        else:
            version_data = update_version(False)

        app_name, _ = get_app_names(version_data, args.product, args.company)

        # Build
        if args.action in ("all", "build"):
            android_config = load_android_config(ROOT)
            if android_config is None:
                print("\n[ANDROID] No android config found in version.json.")
                print("  Add these fields to build an APK:")
                print('    "android_dir": "android",')
                print('    "app_module": "app",')
                print('    "build_variant": "debug",')
                print('    "apk_name": "App-debug.apk",')
                print('    "app_name": "App"')
                return 1

            # Apply CLI overrides
            if args.variant:
                android_config.build_variant = args.variant
                if args.variant not in android_config.apk_name:
                    android_config.apk_name = android_config.apk_name.replace(
                        "debug", args.variant
                    ).replace("release", args.variant)
            if args.apk_name:
                android_config.apk_name = args.apk_name

            if build_android(ROOT, android_config) != 0:
                return 1

            print("\n=== Build Summary ===")
            print(f"Version: {version_data['version']} (Build {version_data['build_number']})")
            print(f"Build Date: {version_data['build_date']}")
            print(f"APK: dist/{android_config.apk_name}")
            print("\nBuild completed.")
            return 0

        return 0

    except ImportError as exc:
        print(f"\n[BUILD ERROR] A required module could not be imported: {exc}")
        print("  - Make sure all dependencies are installed:")
        print("    pip install -r requirements.txt")
        print("  - If using a venv, ensure it's activated.")
        return 1
    except FileNotFoundError as exc:
        print(f"\n[BUILD ERROR] File not found: {exc}")
        print("  - Check that the path exists and is spelled correctly.")
        print("  - Run from your project root directory.")
        return 1
    except subprocess.CalledProcessError as exc:
        print(f"\n[BUILD ERROR] A subprocess command failed with exit code {exc.returncode}:")
        print("  - Check the output above for details from the failing tool.")
        return 1
    except PermissionError as exc:
        print(f"\n[BUILD ERROR] Permission denied: {exc}")
        print("  - Run your terminal as Administrator on Windows.")
        return 1
    except Exception as exc:
        print(f"\n[BUILD ERROR] Unexpected error: {exc}")
        print("  - This is an unhandled error. The traceback above shows the exact location.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
