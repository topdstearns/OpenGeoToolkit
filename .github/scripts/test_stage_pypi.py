import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from stage_pypi import stage


class StageRelease(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.tag = "v1.2.3"
        self.name = "opengeotoolkit-1.2.3-py3-none-any.whl"
        wheel = self.root / self.name
        wheel.write_bytes(b"test artifact")
        self.digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
        self.sums = self.root / "SHA256SUMS"
        self.sums.write_text(f"{self.digest}  {self.name}\n", encoding="utf-8")
        self.release = {
            "tag_name": self.tag, "draft": False, "prerelease": False,
            "assets": [{"name": self.name, "digest": "sha256:" + self.digest, "browser_download_url": wheel.as_uri()},
                       {"name": "SHA256SUMS", "browser_download_url": self.sums.as_uri()}],
        }
        self.dist = self.root / "dist"

    def test_first_publication_and_identical_retry(self):
        for index, existing in enumerate((None, self.digest)):
            with self.subTest(existing=existing), patch("stage_pypi.published_hash", return_value=existing):
                destination = self.dist.with_name(f"dist-{index}")
                self.assertEqual(stage(self.tag, self.release, destination), existing is None)
                self.assertEqual((destination / self.name).read_bytes(), b"test artifact")

    def test_refuses_changed_pypi_wheel(self):
        with patch("stage_pypi.published_hash", return_value="0" * 64), self.assertRaisesRegex(ValueError, "PyPI"):
            stage(self.tag, self.release, self.dist)
        self.assertFalse(self.dist.exists())

    def test_checks_asset_and_manifest_before_upload(self):
        self.release["assets"][0]["digest"] = "sha256:" + "0" * 64
        with self.assertRaisesRegex(ValueError, "asset digest"):
            stage(self.tag, self.release, self.dist)
        self.release["assets"][0]["digest"] = "sha256:" + self.digest
        self.sums.write_text("", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
            stage(self.tag, self.release, self.dist)
        self.assertFalse(self.dist.exists())
