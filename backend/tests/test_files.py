import os
import tempfile
import unittest
from pathlib import Path

from app.files import image_entries, image_summary


class ImageEntriesTests(unittest.TestCase):
    def test_recursive_listing_includes_nested_output_images_but_skips_hidden_folders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "top.png").write_bytes(b"image")
            nested = root / "2026-12-23" / "run-1"
            nested.mkdir(parents=True)
            (nested / "nested.webp").write_bytes(b"image")
            hidden = root / ".trash"
            hidden.mkdir()
            (hidden / "hidden.png").write_bytes(b"image")

            direct = image_entries(root)
            recursive = image_entries(root, recursive=True)

        self.assertEqual([entry[1] for entry in direct], ["top.png"])
        self.assertEqual({entry[1] for entry in recursive}, {"top.png", "nested.webp"})

    def test_image_summary_counts_recursive_visible_images_and_selects_newest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            older = root / "older.png"
            newer = root / "run" / "newer.webp"
            newer.parent.mkdir()
            older.write_bytes(b"image")
            newer.write_bytes(b"image")
            (root / ".hidden.png").write_bytes(b"image")
            older.touch()
            newer.touch()
            os.utime(older, (100, 100))
            os.utime(newer, (200, 200))

            summary = image_summary(root)

        self.assertEqual(summary, (2, str(newer)))


if __name__ == "__main__":
    unittest.main()
