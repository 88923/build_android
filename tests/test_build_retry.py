from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build_android.android import build

JAVA_ERROR = (
    "ERROR: JAVA_HOME is not set and no 'java' command could be found in your PATH."
)
SDK_ERROR = "SDK location not found. Define a valid SDK location with an ANDROID_HOME"


def _result(stdout: str = "", stderr: str = "", returncode: int = 1) -> SimpleNamespace:
    return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


class RunCmdSetupTests(unittest.TestCase):
    def test_configures_environment_before_running(self) -> None:
        with patch.object(build.prereqs, "configure_managed_environment") as configure, patch.object(
            build.subprocess,
            "run",
            return_value=_result(stdout="BUILD SUCCESSFUL", returncode=0),
        ) as run:
            build.run_cmd(["gradle", "assembleDebug"])

        configure.assert_called_once_with()
        self.assertEqual(run.call_args.kwargs["env"], build.os.environ.copy())

    def test_retries_after_setup_for_each_new_missing_tool(self) -> None:
        offers: list[list[str]] = []

        def fake_setup(missing, compile_sdk, sdk_packages):
            offers.append(list(missing))
            return True

        with patch.object(
            build.subprocess,
            "run",
            side_effect=[_result(stderr=JAVA_ERROR), _result(stderr=SDK_ERROR), _result(stdout="BUILD SUCCESSFUL", returncode=0)],
        ), patch.object(build, "_offer_setup", side_effect=fake_setup):
            build.run_cmd(["gradle", "assembleDebug"], compile_sdk=36)

        self.assertEqual(offers, [["java"], ["android_sdk"]])

    def test_does_not_reoffer_same_missing_tool(self) -> None:
        offers: list[list[str]] = []

        def fake_setup(missing, compile_sdk, sdk_packages):
            offers.append(list(missing))
            return True

        with patch.object(
            build.subprocess,
            "run",
            side_effect=[_result(stderr=JAVA_ERROR), _result(stderr=JAVA_ERROR)],
        ), patch.object(build, "_offer_setup", side_effect=fake_setup):
            with self.assertRaises(SystemExit):
                build.run_cmd(["gradle", "assembleDebug"])

        self.assertEqual(offers, [["java"]])

    def test_exits_when_setup_cancelled(self) -> None:
        with patch.object(
            build.subprocess, "run", return_value=_result(stderr=JAVA_ERROR)
        ), patch.object(build, "_offer_setup", return_value=False) as fake_setup:
            with self.assertRaises(SystemExit):
                build.run_cmd(["gradle", "assembleDebug"])

        fake_setup.assert_called_once()

    def test_success_does_not_offer_setup(self) -> None:
        with patch.object(
            build.subprocess, "run", return_value=_result(stdout="BUILD SUCCESSFUL", returncode=0)
        ), patch.object(build, "_offer_setup") as fake_setup:
            build.run_cmd(["gradle", "assembleDebug"])

        fake_setup.assert_not_called()


if __name__ == "__main__":
    unittest.main()
