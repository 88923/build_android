from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from build_android.android.config import load_config
from build_android.utils import bootstrap


class EnsureDefaultsTests(unittest.TestCase):
    def test_creates_loadable_version_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch.object(bootstrap, "ROOT", root):
                bootstrap.ensure_build_android_defaults()

            self.assertTrue((root / "README.txt").is_file())
            self.assertTrue((root / "LICENSE.txt").is_file())
            config = load_config(root)
            self.assertIsNotNone(config)
            self.assertEqual(config.android_dir, "android")
            self.assertIsNotNone(config.github_actions)
            self.assertFalse(config.github_actions["enabled"])

    def test_keeps_existing_version_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            existing = root / "version.json"
            existing.write_text('{"version": "9.9.9"}', encoding="utf-8")
            with patch.object(bootstrap, "ROOT", root):
                bootstrap.ensure_build_android_defaults()

            self.assertEqual(existing.read_text(encoding="utf-8"), '{"version": "9.9.9"}')


if __name__ == "__main__":
    unittest.main()
