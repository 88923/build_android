from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build_android.utils import prereqs


def _make_java_home(root: Path) -> Path:
    bin_dir = root / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    (bin_dir / ("java.exe" if os.name == "nt" else "java")).write_text("", encoding="utf-8")
    return root


class DetectMissingToolsTests(unittest.TestCase):
    def test_gradle_wrapper_java_home_error(self) -> None:
        output = (
            "[08:15:54] ERROR: JAVA_HOME is not set and no 'java' command could be found in your PATH.\n"
            "[08:15:54]\n"
            "[08:15:54] Please set the JAVA_HOME variable in your environment to match the\n"
            "[08:15:54] location of your Java installation."
        )
        self.assertEqual(prereqs.detect_missing_tools(output), ["java"])

    def test_sdk_and_gradle_errors(self) -> None:
        self.assertEqual(
            prereqs.detect_missing_tools(
                "SDK location not found. Define a valid SDK location with an ANDROID_HOME"
            ),
            ["android_sdk"],
        )
        self.assertEqual(
            prereqs.detect_missing_tools(
                "'gradle' is not recognized as an internal or external command"
            ),
            ["gradle"],
        )

    def test_reports_multiple_tools_in_order(self) -> None:
        output = "JAVA_HOME is not set\nSDK location not found\n'gradle' is not recognized"
        self.assertEqual(prereqs.detect_missing_tools(output), ["java", "android_sdk", "gradle"])

    def test_ignores_unrelated_build_output(self) -> None:
        output = "BUILD SUCCESSFUL in 12s\nTask :app:assembleDebug"
        self.assertEqual(prereqs.detect_missing_tools(output), [])


class ManagedEnvironmentTests(unittest.TestCase):
    def _create_managed_tools(self, tmp: str) -> tuple[Path, Path, Path]:
        tools = Path(tmp) / "tools"
        jdk = _make_java_home(tools / "jdk-17")
        sdk = tools / "android-sdk"
        (sdk / "platform-tools").mkdir(parents=True, exist_ok=True)
        gradle_bin = tools / "gradle-8.14.5" / "bin"
        gradle_bin.mkdir(parents=True, exist_ok=True)
        (gradle_bin / ("gradle.bat" if os.name == "nt" else "gradle")).write_text(
            "", encoding="utf-8"
        )
        return tools, jdk, sdk

    def test_configures_managed_tools_when_env_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tools, jdk, sdk = self._create_managed_tools(tmp)
            env = {"BUILD_ANDROID_TOOLS_DIR": str(tools), "PATH": ""}
            with patch.dict(os.environ, env, clear=True):
                prereqs.configure_managed_environment()

                self.assertEqual(Path(os.environ["JAVA_HOME"]).resolve(), jdk.resolve())
                self.assertEqual(Path(os.environ["ANDROID_HOME"]).resolve(), sdk.resolve())
                self.assertEqual(Path(os.environ["ANDROID_SDK_ROOT"]).resolve(), sdk.resolve())
                self.assertIn(str(jdk / "bin"), os.environ["PATH"])
                self.assertIn(str(sdk / "platform-tools"), os.environ["PATH"])

                self.assertTrue(prereqs.tool_available("java"))
                self.assertTrue(prereqs.tool_available("android_sdk"))

    def test_keeps_valid_existing_java_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tools, _, _ = self._create_managed_tools(tmp)
            system_jdk = _make_java_home(Path(tmp) / "system-jdk")
            env = {
                "BUILD_ANDROID_TOOLS_DIR": str(tools),
                "JAVA_HOME": str(system_jdk),
                "PATH": "",
            }
            with patch.dict(os.environ, env, clear=True):
                prereqs.configure_managed_environment()
                self.assertEqual(Path(os.environ["JAVA_HOME"]).resolve(), system_jdk.resolve())

    def test_adds_valid_java_home_bin_to_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            system_jdk = _make_java_home(Path(tmp) / "system-jdk")
            env = {
                "BUILD_ANDROID_TOOLS_DIR": str(Path(tmp) / "missing"),
                "JAVA_HOME": str(system_jdk),
                "PATH": "",
            }
            with patch.dict(os.environ, env, clear=True):
                prereqs.configure_managed_environment()
                self.assertEqual(
                    os.environ["PATH"].split(os.pathsep)[0],
                    str(system_jdk / "bin"),
                )

    def test_gradle_available_through_project_wrapper(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            android_dir = Path(tmp) / "project" / "android"
            android_dir.mkdir(parents=True)
            wrapper = android_dir / ("gradlew.bat" if os.name == "nt" else "gradlew")
            wrapper.write_text("", encoding="utf-8")
            env = {"BUILD_ANDROID_TOOLS_DIR": str(Path(tmp) / "missing"), "PATH": ""}
            with patch.dict(os.environ, env, clear=True):
                self.assertTrue(prereqs.tool_available("gradle", android_dir=android_dir))
                self.assertFalse(prereqs.tool_available("gradle", android_dir=Path(tmp)))


class DefaultSdkPackagesTests(unittest.TestCase):
    def test_known_and_unknown_compile_sdk(self) -> None:
        self.assertEqual(
            prereqs.default_sdk_packages(34),
            ["platform-tools", "platforms;android-34", "build-tools;34.0.0"],
        )
        self.assertIn("platforms;android-99", prereqs.default_sdk_packages(99))


if __name__ == "__main__":
    unittest.main()
