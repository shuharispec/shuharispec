import tempfile
import unittest
from pathlib import Path

from release import (
    compute_sha256,
    compute_staging_version,
    merge_manifest,
    validate_manifest_sync,
    validate_tag_version,
)


class ReleaseHelperTests(unittest.TestCase):
    def test_compute_staging_version(self):
        self.assertEqual(
            compute_staging_version("1.1.0", "abcdef123456", "20261218"),
            "1.1.0-staging.20261218.abcdef12",
        )

    def test_validate_tag_version(self):
        self.assertEqual(validate_tag_version("v1.1.0-rc.1", "1.1.0"), "1.1.0-rc.1")
        self.assertEqual(validate_tag_version("v1.1.0", "1.1.0"), "1.1.0")
        with self.assertRaises(ValueError):
            validate_tag_version("v1.2.0", "1.1.0")

    def test_validate_manifest_sync(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "kit").mkdir()
            (root / "package.json").write_text('{"version": "1.3.1"}\n', encoding="utf-8")
            (root / "plugin.json").write_text('{"version": "1.3.1"}\n', encoding="utf-8")
            (root / "kit" / "VERSION").write_text("1.3.1\n", encoding="utf-8")

            self.assertEqual(validate_manifest_sync(root), "1.3.1")
            self.assertEqual(validate_tag_version("v1.3.1-rc.1", "1.3.1", repo_root=root), "1.3.1-rc.1")

            (root / "plugin.json").write_text('{"version": "1.1.0"}\n', encoding="utf-8")
            with self.assertRaises(ValueError):
                validate_manifest_sync(root)
            with self.assertRaises(ValueError):
                validate_tag_version("v1.3.1", "1.3.1", repo_root=root)

    def test_merge_manifest_preserves_other_channels(self):
        existing = {
            "schemaVersion": 1,
            "channels": {
                "prod": {"version": "1.0.0", "tarballUrl": "https://example.com/1.0.0.tgz"}
            },
        }
        merged = merge_manifest(
            existing,
            "staging",
            {"version": "1.1.0-staging.20261218.abc", "tarballUrl": "https://example.com/s.tgz"},
            updated_at="2026-12-18T20:00:00Z",
        )
        self.assertIn("prod", merged["channels"])
        self.assertIn("staging", merged["channels"])
        self.assertEqual(merged["channels"]["prod"]["version"], "1.0.0")

    def test_compute_sha256(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "sample.tgz"
            p.write_bytes(b"shuharispec")
            digest = compute_sha256(p)
            self.assertEqual(len(digest), 64)
            self.assertEqual(digest, compute_sha256(p))


if __name__ == "__main__":
    unittest.main()
