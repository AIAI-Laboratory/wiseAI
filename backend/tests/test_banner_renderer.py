import io
import unittest

from PIL import Image

from app.banner_renderer import render_banner_copy


def png_bytes(image: Image.Image) -> bytes:
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


class BannerRendererTests(unittest.TestCase):
    def test_renders_exact_copy_on_a_safe_lower_left_panel(self) -> None:
        source = Image.new("RGB", (640, 360), (80, 120, 150))
        rendered = render_banner_copy(
            png_bytes(source),
            "Bikini BI02 bèo nhún",
            "Thiết kế hai mảnh phong cách Hàn Quốc",
            target_size=(640, 360),
        )

        with Image.open(io.BytesIO(rendered)) as output:
            self.assertEqual(output.size, (640, 360))
            self.assertEqual(output.mode, "RGB")
            self.assertNotEqual(output.getpixel((70, 330)), source.getpixel((70, 330)))
            self.assertEqual(output.getpixel((620, 340)), source.getpixel((620, 340)))

    def test_long_vietnamese_copy_is_scaled_and_wrapped_instead_of_dropped(self) -> None:
        source = Image.new("RGB", (640, 360), (220, 210, 195))
        rendered = render_banner_copy(
            png_bytes(source),
            "Thiết kế bikini hai mảnh bèo nhún thanh lịch dành cho mùa hè",
            "Chất liệu mềm mại, kiểu dáng nổi bật, dễ phối trong nhiều dịp nghỉ dưỡng",
            target_size=(640, 360),
        )

        with Image.open(io.BytesIO(rendered)) as output:
            self.assertEqual(output.size, (640, 360))
            self.assertNotEqual(output.tobytes(), source.tobytes())

    def test_invalid_or_blank_headline_is_rejected(self) -> None:
        source = png_bytes(Image.new("RGB", (640, 360), "white"))
        with self.assertRaises(ValueError):
            render_banner_copy(source, "   ", target_size=(640, 360))


if __name__ == "__main__":
    unittest.main()
