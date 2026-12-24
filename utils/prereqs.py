from __future__ import annotations

import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from collections import deque
from pathlib import Path
from typing import Callable

ProgressFn = Callable[[str], None]

JDK_VERSION = 17
GRADLE_VERSION = "8.14.5"
ANDROID_CMDLINE_VERSION = "11076708"
DEFAULT_COMPILE_SDK = 34

TOOL_LABELS = {
    "java": f"Java JDK {JDK_VERSION}",
    "android_sdk": "Android SDK",
    "gradle": "Gradle",
}

TOOL_DESCRIPTIONS = {
    "java": "Temurin JDK from Eclipse Adoptium - required by Gradle and the Android SDK tools.",
    "android_sdk": "Android command-line tools, platform-tools, the target platform and build-tools.",
    "gradle": "Gradle distribution - only needed when the project has no gradlew wrapper.",
}

_BUILD_TOOLS_BY_SDK = {
    28: "28.0.3",
    29: "29.0.3",
    30: "30.0.3",
    31: "31.0.0",
    32: "32.0.0",
    33: "33.0.2",
    34: "34.0.0",
    35: "35.0.0",
    36: "36.0.0",
}

_TOOL_PATTERNS = [
    (
        "java",
        re.compile(
            r"JAVA_HOME is not set"
            r"|JAVA_HOME is set to an invalid directory"
            r"|no 'java' command could be found"
            r"|'java' is not recognized"
            r"|java: command not found"
            r"|Unable to locate a Java Runtime"
            r"|requires Java \d+"
            r"|Unsupported class file major version",
            re.IGNORECASE,
        ),
    ),
    (
        "android_sdk",
        re.compile(
            r"SDK location not found"
            r"|ANDROID_HOME.*not set"
            r"|ANDROID_SDK_ROOT.*not set"
            r"|Failed to install the following Android SDK packages"
            r"|Failed to find target with hash string",
            re.IGNORECASE,
        ),
    ),
    (
        "gradle",
        re.compile(
            r"'gradle' is not recognized"
            r"|gradle: command not found"
            r"|gradle\.bat.*not found",
            re.IGNORECASE,
        ),
    ),
]


def _exe(name: str) -> str:
    return f"{name}.exe" if os.name == "nt" else name


def tools_dir() -> Path:
    override = os.environ.get("BUILD_ANDROID_TOOLS_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".build_android" / "tools"


def _downloads_dir() -> Path:
    return tools_dir().parent / "downloads"


def managed_android_sdk_dir() -> Path:
    return tools_dir() / "android-sdk"


def detect_missing_tools(output: str) -> list[str]:
    """Return the tool keys whose absence is hinted at by *output*."""
    text = output or ""
    return [key for key, pattern in _TOOL_PATTERNS if pattern.search(text)]


# Detection / environment

def _valid_java_home(path: str | Path | None) -> Path | None:
    if not path:
        return None
    candidate = Path(path).expanduser()
    if (candidate / "bin" / _exe("java")).is_file():
        return candidate
    return None


def _managed_java_home() -> Path | None:
    for candidate in sorted(tools_dir().glob("jdk*")):
        valid = _valid_java_home(candidate)
        if valid is not None:
            return valid
    return None


def find_java_home() -> Path | None:
    home = _valid_java_home(os.environ.get("JAVA_HOME"))
    if home is not None:
        return home
    managed = _managed_java_home()
    if managed is not None:
        return managed
    java = shutil.which("java")
    if java:
        return _valid_java_home(Path(java).resolve().parent.parent)
    return None


def java_available() -> bool:
    return find_java_home() is not None or shutil.which("java") is not None


def _looks_like_sdk(path: Path) -> bool:
    return path.is_dir() and any(
        (path / sub).is_dir() for sub in ("platform-tools", "platforms", "build-tools")
    )


def _env_android_sdk() -> Path | None:
    for var in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        raw = os.environ.get(var, "").strip()
        if raw:
            candidate = Path(raw).expanduser()
            if _looks_like_sdk(candidate):
                return candidate
    return None


def _default_sdk_candidates() -> list[Path]:
    home = Path.home()
    candidates = [home / "Android" / "Sdk", home / "Library" / "Android" / "sdk"]
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.insert(0, Path(local_app_data) / "Android" / "Sdk")
    return candidates


def find_android_sdk() -> Path | None:
    from_env = _env_android_sdk()
    if from_env is not None:
        return from_env
    managed = managed_android_sdk_dir()
    if _looks_like_sdk(managed):
        return managed
    for candidate in _default_sdk_candidates():
        if _looks_like_sdk(candidate):
            return candidate
    return None


def find_managed_gradle_bin() -> Path | None:
    for candidate in sorted(tools_dir().glob("gradle*/bin")):
        if (candidate / "gradle.bat").is_file() or (candidate / "gradle").is_file():
            return candidate
    return None


def tool_available(key: str, android_dir: Path | None = None) -> bool:
    if key == "java":
        return java_available()
    if key == "android_sdk":
        return find_android_sdk() is not None
    if key == "gradle":
        if android_dir is not None:
            wrapper = Path(android_dir) / ("gradlew.bat" if os.name == "nt" else "gradlew")
            if wrapper.is_file():
                return True
        return shutil.which("gradle") is not None or find_managed_gradle_bin() is not None
    return False


def _prepend_path(directory: Path) -> None:
    if not directory.is_dir():
        return
    entry = str(directory)
    current = os.environ.get("PATH", "")
    existing = {os.path.normcase(p) for p in current.split(os.pathsep) if p}
    if os.path.normcase(entry) not in existing:
        os.environ["PATH"] = entry + (os.pathsep + current if current else "")


def activate_java(java_home: Path) -> None:
    os.environ["JAVA_HOME"] = str(java_home)
    _prepend_path(java_home / "bin")


def activate_android_sdk(sdk: Path) -> None:
    os.environ["ANDROID_HOME"] = str(sdk)
    os.environ["ANDROID_SDK_ROOT"] = str(sdk)
    _prepend_path(sdk / "platform-tools")


def activate_gradle(bin_dir: Path) -> None:
    _prepend_path(bin_dir)


def configure_managed_environment() -> None:
    """Point JAVA_HOME / ANDROID_HOME / PATH at tools installed by the setup GUI."""
    java_home = _valid_java_home(os.environ.get("JAVA_HOME"))
    if java_home is None:
        java_home = find_java_home()
    if java_home is not None:
        activate_java(java_home)

    if _env_android_sdk() is None:
        managed_sdk = managed_android_sdk_dir()
        if _looks_like_sdk(managed_sdk):
            activate_android_sdk(managed_sdk)

    if shutil.which("gradle") is None:
        managed_gradle_bin = find_managed_gradle_bin()
        if managed_gradle_bin is not None:
            activate_gradle(managed_gradle_bin)


# Download / extraction helpers

def _fresh_dir(path: Path) -> Path:
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _replace_dir(source: Path, target: Path) -> None:
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(target))


def _find_root_containing(root: Path, relative_file: str) -> Path | None:
    queue: deque[Path] = deque([root])
    while queue:
        directory = queue.popleft()
        if (directory / relative_file).is_file():
            return directory
        try:
            queue.extend(child for child in directory.iterdir() if child.is_dir())
        except OSError:
            continue
    return None


def _make_executable(directory: Path) -> None:
    if os.name == "nt" or not directory.is_dir():
        return
    for entry in directory.iterdir():
        if entry.is_file():
            entry.chmod(entry.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _download_file(url: str, dest: Path, progress: ProgressFn) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "build_android-setup"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as fh:
            total = int(response.headers.get("Content-Length") or 0)
            received = 0
            last_update = 0.0
            while True:
                chunk = response.read(256 * 1024)
                if not chunk:
                    break
                fh.write(chunk)
                received += len(chunk)
                now = time.monotonic()
                if now - last_update >= 0.5:
                    last_update = now
                    if total:
                        progress(f"Downloading... {received / 1048576:.1f} / {total / 1048576:.1f} MB")
                    else:
                        progress(f"Downloading... {received / 1048576:.1f} MB")
        part.replace(dest)
    except Exception:
        part.unlink(missing_ok=True)
        raise


def _extract_archive(archive: Path, dest: Path) -> None:
    _fresh_dir(dest)
    if archive.suffix.lower() == ".zip":
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(dest)
        return
    with tarfile.open(archive, "r:*") as tf:
        if sys.version_info >= (3, 12):
            tf.extractall(dest, filter="data")
        else:
            tf.extractall(dest)


# Installers

def _jdk_os() -> str:
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "mac"
    return "linux"


def _jdk_arch() -> str:
    machine = platform.machine().lower()
    if machine in ("x86_64", "amd64"):
        return "x64"
    if machine in ("arm64", "aarch64"):
        return "aarch64"
    if machine in ("x86", "i386", "i686"):
        return "x86"
    raise RuntimeError(f"Unsupported CPU architecture: {machine}")


def install_java(progress: ProgressFn) -> Path:
    """Download a Temurin JDK into the managed tools dir and activate it."""
    os_name = _jdk_os()
    arch = _jdk_arch()
    extension = ".zip" if os_name == "windows" else ".tar.gz"
    url = (
        f"https://api.adoptium.net/v3/binary/latest/{JDK_VERSION}/ga/"
        f"{os_name}/{arch}/jdk/hotspot/normal/eclipse"
    )
    archive = _downloads_dir() / f"temurin-jdk{JDK_VERSION}-{os_name}-{arch}{extension}"
    progress("Downloading JDK...")
    _download_file(url, archive, progress)
    staging = _fresh_dir(tools_dir() / ".staging-java")
    try:
        progress("Extracting JDK...")
        _extract_archive(archive, staging)
        root = _find_root_containing(staging, f"bin/{_exe('java')}")
        if root is None:
            raise RuntimeError("Could not find bin/java in the downloaded JDK archive.")
        target = tools_dir() / f"jdk-{JDK_VERSION}"
        _replace_dir(root, target)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        archive.unlink(missing_ok=True)
    if _valid_java_home(target) is None:
        raise RuntimeError(f"JDK installation at {target} is missing bin/java.")
    activate_java(target)
    progress(f"Installed JDK to {target}")
    return target


def install_gradle(progress: ProgressFn) -> Path:
    """Download Gradle into the managed tools dir and add it to PATH."""
    url = f"https://services.gradle.org/distributions/gradle-{GRADLE_VERSION}-bin.zip"
    archive = _downloads_dir() / f"gradle-{GRADLE_VERSION}-bin.zip"
    progress("Downloading Gradle...")
    _download_file(url, archive, progress)
    staging = _fresh_dir(tools_dir() / ".staging-gradle")
    try:
        progress("Extracting Gradle...")
        _extract_archive(archive, staging)
        launcher = "bin/gradle.bat" if os.name == "nt" else "bin/gradle"
        root = _find_root_containing(staging, launcher)
        if root is None:
            raise RuntimeError("Could not find the Gradle launcher in the downloaded archive.")
        target = tools_dir() / f"gradle-{GRADLE_VERSION}"
        _replace_dir(root, target)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        archive.unlink(missing_ok=True)
    _make_executable(target / "bin")
    activate_gradle(target / "bin")
    progress(f"Installed Gradle to {target}")
    return target


def _android_cmdline_url() -> str:
    if sys.platform == "win32":
        os_key = "win"
    elif sys.platform == "darwin":
        os_key = "mac"
    else:
        os_key = "linux"
    return (
        "https://dl.google.com/android/repository/"
        f"commandlinetools-{os_key}-{ANDROID_CMDLINE_VERSION}_latest.zip"
    )


def default_sdk_packages(compile_sdk: int) -> list[str]:
    build_tools = _BUILD_TOOLS_BY_SDK.get(compile_sdk, f"{compile_sdk}.0.0")
    return [
        "platform-tools",
        f"platforms;android-{compile_sdk}",
        f"build-tools;{build_tools}",
    ]


def _sdkmanager_env() -> dict[str, str]:
    env = os.environ.copy()
    java_home = find_java_home()
    if java_home is None:
        java = shutil.which("java")
        if java:
            java_home = _valid_java_home(Path(java).resolve().parent.parent)
    if java_home is not None:
        env["JAVA_HOME"] = str(java_home)
        bin_dir = str(java_home / "bin")
        env["PATH"] = bin_dir + os.pathsep + env.get("PATH", "")
    return env


def _run_sdkmanager(
    tool: Path,
    sdk: Path,
    args: list[str],
    input_text: str | None = None,
) -> None:
    parts = [str(tool), f"--sdk_root={sdk}", *args]
    if os.name == "nt":
        # cmd.exe splits unquoted arguments on ';' and '=', so quote everything.
        command = " ".join(f'"{part}"' for part in parts)
        result = subprocess.run(
            command,
            input=input_text,
            text=True,
            capture_output=True,
            env=_sdkmanager_env(),
            shell=True,
        )
    else:
        result = subprocess.run(
            parts,
            input=input_text,
            text=True,
            capture_output=True,
            env=_sdkmanager_env(),
        )
    if result.returncode != 0:
        lines = (result.stderr or result.stdout or "").strip().splitlines()
        detail = " | ".join(lines[-5:]) if lines else f"exit code {result.returncode}"
        raise RuntimeError(f"sdkmanager failed: {detail}")


def install_android_sdk(
    progress: ProgressFn,
    compile_sdk: int = DEFAULT_COMPILE_SDK,
    sdk_packages: list[str] | None = None,
) -> Path:
    """Install the Android command-line tools and SDK packages into the managed tools dir."""
    sdk = managed_android_sdk_dir()
    tool = sdk / "cmdline-tools" / "latest" / "bin" / ("sdkmanager.bat" if os.name == "nt" else "sdkmanager")
    if not tool.is_file():
        url = _android_cmdline_url()
        archive = _downloads_dir() / "android-commandlinetools.zip"
        progress("Downloading Android command-line tools...")
        _download_file(url, archive, progress)
        staging = _fresh_dir(tools_dir() / ".staging-android-cmdline")
        try:
            progress("Extracting Android command-line tools...")
            _extract_archive(archive, staging)
            root = _find_root_containing(staging, f"bin/{tool.name}")
            if root is None:
                raise RuntimeError("Could not find sdkmanager in the downloaded command-line tools archive.")
            _replace_dir(root, sdk / "cmdline-tools" / "latest")
        finally:
            shutil.rmtree(staging, ignore_errors=True)
            archive.unlink(missing_ok=True)
        _make_executable(sdk / "cmdline-tools" / "latest" / "bin")

    if not java_available():
        raise RuntimeError("Java is required to run the Android SDK tools. Install Java first.")

    packages = list(sdk_packages) if sdk_packages else default_sdk_packages(compile_sdk)
    if "platform-tools" not in packages:
        packages.insert(0, "platform-tools")

    progress("Accepting Android SDK licenses...")
    _run_sdkmanager(tool, sdk, ["--licenses"], input_text="y\n" * 100)
    progress(f"Installing SDK packages: {', '.join(packages)}")
    _run_sdkmanager(tool, sdk, packages)
    activate_android_sdk(sdk)
    progress(f"Installed Android SDK to {sdk}")
    return sdk
