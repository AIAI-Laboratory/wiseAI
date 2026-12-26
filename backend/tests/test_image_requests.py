import unittest

from app.image_requests import format_prompt, image_size, quality_level


class ImageRequestsTests(unittest.TestCase):
    def test_fixed_aspect_sizes(self) -> None:
        self.assertEqual(image_size("1:1", "1k"), "1024x1024")
        self.assertEqual(image_size("4:5", "1k"), "1024x1280")
        self.assertEqual(image_size("16:9", "2k"), "2560x1440")

    def test_auto_without_input(self) -> None:
        self.assertEqual(image_size("auto", "1k"), "1024x1024")
        self.assertEqual(image_size("auto", "2k"), "2048x2048")

    def test_auto_matches_input_ratio_rounded_to_16(self) -> None:
        self.assertEqual(image_size("auto", "1k", (1200, 800)), "1248x832")
        self.assertEqual(image_size("auto", "1k", (4000, 400)), "auto")

    def test_unsupported_aspect_raises(self) -> None:
        with self.assertRaises(ValueError):
            image_size("21:9", "1k")

    def test_format_prompt_with_avoid(self) -> None:
        self.assertEqual(format_prompt("  a red mug  "), "a red mug")
        self.assertEqual(format_prompt("a red mug", "blurry, watermark"), "a red mug\n\nAvoid: blurry, watermark")

    def test_quality_mapping(self) -> None:
        self.assertEqual(quality_level("fast"), "low")
        self.assertEqual(quality_level("standard"), "medium")
        self.assertEqual(quality_level("best"), "high")
        self.assertEqual(quality_level("unknown"), "medium")


if __name__ == "__main__":
    unittest.main()
