"""Offline smoke tests. Never import hardware drivers or start the web server."""

import ast
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gallery import Gallery


class FrameTests(unittest.TestCase):
    def test_device_sources_parse(self):
        tracked = subprocess.check_output(
            ["git", "ls-files", "-z", "--", ":(top,glob)*.py"], cwd=ROOT
        ).decode().split("\0")
        self.assertIn("main.py", tracked)
        for name in tracked:
            if not name or name == "secrets.py":
                continue
            source = ROOT / name
            self.assertFalse(source.is_symlink(), name)
            with self.subTest(source=source.name):
                tree = ast.parse(source.read_bytes(), str(source), feature_version=(3, 10))
                compile(tree, str(source), "exec")

    def test_recover_after_interrupted_save(self):
        with tempfile.TemporaryDirectory() as directory:
            card = Path(directory)
            for name in ("000007.jpg", "000011.png", "junk.png"):
                (card / name).touch()
            (card / "gallery.json").write_text('{"current":')
            # MicroPython ilistdir returns tuples with the name first.
            def entries(folder):
                return [(p.name, 0x8000, 0) for p in Path(folder).iterdir()]

            with patch("os.ilistdir", entries, create=True):
                photos = Gallery(directory)
                self.assertEqual(photos.current, "000011.png")
                self.assertEqual(photos.step(1), "000007.jpg")
                upload = card / "upload.tmp"
                upload.touch()
                self.assertEqual(photos.add(str(upload), "jpg"), "000012.jpg")
                photos.remove("000012.jpg")
                reopened = Gallery(directory)
                self.assertEqual(reopened.names, ["000007.jpg", "000011.png"])
                self.assertEqual(reopened.next_id, 13)


if __name__ == "__main__":
    unittest.main()
