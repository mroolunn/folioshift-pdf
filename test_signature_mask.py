"""Synthetic signatures and selection masks, with no real handwriting."""

import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops, ImageDraw, ImageFilter, features

from signature_mask import auto_remove, crop_ink, load_signature, wand_mask


class SignatureTests(unittest.TestCase):
    def test_loader_honors_orientation_and_limits_size(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "photo.jpg"
            img = Image.new("RGB", (3000, 750), "white")
            ImageDraw.Draw(img).rectangle((0, 0, 900, 750), fill="black")
            exif = Image.Exif()
            exif[274] = 6  # Rotate clockwise into the orientation shown by the camera.
            exif[315] = "Synthetic author"
            img.save(file, exif=exif)
            loaded = load_signature(file)
            self.assertEqual(loaded.mode, "RGBA")
            self.assertEqual(loaded.size, (512, 2048))
            self.assertLess(loaded.getpixel((250, 100))[0], 15)
            self.assertGreater(loaded.getpixel((250, 1880))[0], 240)
            self.assertFalse(loaded.info)
            self.assertFalse(loaded.getexif())

    def test_grayscale_scans_keep_tones_and_precise_transparency(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scan.png"
            scan = Image.new("I;16", (64, 32), 65535)
            scan.putpixel((15, 4), 2345)
            scan.putpixel((16, 4), 2346)
            scan.putpixel((17, 4), 33000)
            scan.save(path)
            loaded = load_signature(path)
            self.assertEqual(loaded.getpixel((15, 4)), (9, 9, 9, 255))
            self.assertEqual(loaded.getpixel((17, 4)), (128, 128, 128, 255))
            self.assertEqual(loaded.getpixel((0, 0)), (255, 255, 255, 255))
            scan.save(path, transparency=2346)
            loaded = load_signature(path)
            self.assertEqual(loaded.getpixel((15, 4)), (9, 9, 9, 255))
            self.assertEqual(loaded.getpixel((16, 4)), (0, 0, 0, 0))

    def test_loader_formats_and_guardrails(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = Image.new("RGB", (64, 48), "navy")
            for ext in ("png", "bmp", "webp"):
                if ext == "webp" and not features.check("webp"):
                    continue
                with self.subTest(extension=ext):
                    file = root / f"photo.{ext}"
                    source.save(file)
                    loaded = load_signature(file)
                    self.assertEqual(loaded.mode, "RGBA")
                    self.assertEqual(loaded.size, source.size)
            bad = root / "photo.gif"
            source.save(bad)
            with self.assertRaises(ValueError):
                load_signature(bad)
            with (
                patch("signature_mask._MAX_PIXELS", 100),
                self.assertRaises(ValueError),
            ):
                load_signature(root / "photo.png")
            with patch("signature_mask._MAX_BYTES", 20), self.assertRaises(ValueError):
                load_signature(root / "photo.png")

    def test_closed_colored_strokes_and_shadowed_paper(self):
        ramp = (
            Image.linear_gradient("L").resize((380, 180)).point(lambda x: 150 + x * 0.4)
        )
        paper = Image.merge(
            "RGB", (ramp, ramp.point(lambda x: x - 4), ramp.point(lambda x: x - 9))
        )
        pen = ImageDraw.Draw(paper)
        pen.ellipse((30, 30, 120, 140), outline=(18, 40, 170), width=5)
        pen.line((150, 78, 280, 78), fill=(5, 6, 8), width=3)
        pen.line((150, 112, 280, 112), fill=(198, 14, 45), width=4)
        before = paper.tobytes()
        cleaned = auto_remove(paper)
        self.assertEqual(cleaned.getpixel((32, 85)), (18, 40, 170, 255))
        self.assertEqual(cleaned.getpixel((260, 78)), (5, 6, 8, 255))
        self.assertEqual(cleaned.getpixel((260, 112)), (198, 14, 45, 255))
        for xy in ((10, 10), (75, 85), (60, 170), (310, 22)):
            self.assertEqual(cleaned.getpixel(xy), (0, 0, 0, 0))
        self.assertEqual(paper.tobytes(), before)

    def test_soft_edges_and_strength(self):
        paper = Image.new("RGB", (110, 80), "white")
        ImageDraw.Draw(paper).line((15, 40, 85, 40), "black", width=4)
        paper = paper.filter(ImageFilter.GaussianBlur(1))
        paper.putpixel((35, 17), (225, 225, 225))
        soft, medium, strong = (auto_remove(paper, n) for n in (0, 50, 100))
        r, g, b, alpha = medium.getpixel((44, 38))
        self.assertGreater(alpha, 0)
        self.assertLess(alpha, 255)
        self.assertLess(max(r, g, b), 90)
        self.assertGreater(soft.getpixel((35, 17))[3], strong.getpixel((35, 17))[3])
        for a, b in ((strong, medium), (medium, soft)):
            lighter = ImageChops.subtract(a.getchannel("A"), b.getchannel("A"))
            self.assertIsNone(lighter.getbbox())

    def test_transparent_ink_crop_and_empty_image(self):
        original = Image.new("RGBA", (160, 90), (244, 188, 71, 0))
        original.info["note"] = "discard"
        ImageDraw.Draw(original).line((20, 35, 99, 35), fill=(7, 21, 103, 130))
        clean = auto_remove(original)
        self.assertEqual(clean.getpixel((30, 35)), (7, 21, 103, 130))
        self.assertEqual(clean.getpixel((0, 0)), (0, 0, 0, 0))
        self.assertEqual(original.getpixel((0, 0)), (244, 188, 71, 0))
        self.assertFalse(clean.info)
        self.assertEqual(crop_ink(clean).size, (84, 5))
        self.assertEqual(crop_ink(original).getpixel((0, 0)), (0, 0, 0, 0))
        with self.assertRaises(ValueError):
            crop_ink(auto_remove(Image.new("RGB", (90, 40), "white")))

    def test_wand_contiguous_tolerance_and_transparency(self):
        image = Image.new("RGBA", (35, 20), "white")
        pen = ImageDraw.Draw(image)
        pen.rectangle((16, 0, 17, 19), fill="black")
        pen.rectangle((3, 5, 9, 13), fill=(230, 232, 240, 255))
        pen.point((5, 9), fill=(255, 0, 0, 0))
        pen.point((5, 10), fill=(0, 255, 0, 0))
        left = wand_mask(image, (0, 0))
        self.assertEqual(left.mode, "L")
        self.assertEqual(left.getbbox(), (0, 0, 16, 20))
        self.assertEqual(left.getpixel((4, 6)), 255)
        self.assertEqual(wand_mask(image, (0, 0), 0).getpixel((4, 6)), 0)
        self.assertEqual(
            wand_mask(image, (0, 0), contiguous=False).getpixel((29, 3)), 255
        )
        self.assertEqual(wand_mask(image, (5, 9), 0).getbbox(), (5, 9, 6, 11))
        self.assertEqual(wand_mask(image, (8, 4), 100).getextrema(), (255, 255))
        with self.assertRaises(ValueError):
            wand_mask(image, (-0.1, 0))

    def test_scanlines_agree_with_four_neighbor_reference(self):
        rng = random.Random(726)
        for width, height in ((1, 9), (9, 1), (21, 23), (35, 20)):
            image = Image.new("RGB", (width, height))
            for y in range(height):
                for x in range(width):
                    if rng.random() < 0.32:
                        image.putpixel((x, y), (255, 255, 255))
            for origin in ((0, 0), (width - 1, height - 1), (width // 2, height // 2)):
                expected = Image.new("L", image.size)
                points = [origin]
                while points:
                    x, y = points.pop()
                    if not (0 <= x < width and 0 <= y < height):
                        continue
                    if expected.getpixel((x, y)) or image.getpixel(
                        (x, y)
                    ) != image.getpixel(origin):
                        continue
                    expected.putpixel((x, y), 255)
                    points.extend(((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)))
                self.assertEqual(
                    wand_mask(image, origin, 0).tobytes(), expected.tobytes()
                )


if __name__ == "__main__":
    unittest.main(verbosity=2)
