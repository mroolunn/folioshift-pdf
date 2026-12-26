"""Offline cleanup for handwritten signatures. No file writes or network access."""

from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageOps

_MAX_SIDE = 2048
_MAX_PIXELS = 48_000_000
_MAX_BYTES = 64 * 1024 * 1024
_FORMATS = ("PNG", "JPEG", "WEBP", "BMP")


def _clean(image):
    """Discard photo metadata and invisible RGB before exporting a signature."""
    image.info.clear()
    alpha = image.getchannel("A")
    if alpha.getextrema()[0] == 0:
        image.paste((0, 0, 0, 0), mask=alpha.point([255] + [0] * 255))
    return image


def load_signature(path):
    """Read a single still photo, honor its camera orientation and limit working size."""
    try:
        if Path(path).stat().st_size > _MAX_BYTES:
            raise ValueError("Choose an image no larger than 64 MB.")
        with Image.open(path, formats=_FORMATS) as src:
            if src.width * src.height > _MAX_PIXELS or max(src.size) > 32768:
                raise ValueError("Choose a smaller image, up to 48 megapixels.")
            if getattr(src, "is_animated", False):
                raise ValueError("Choose a still image for the signature.")
            # Ask JPEG decoders to reduce resolution before allocating the full raster.
            src.draft("RGB", (_MAX_SIDE, _MAX_SIDE))
            ImageOps.exif_transpose(src, in_place=True)
            if src.mode == "I;16":
                # Convert a full-range grayscale scan before Pillow can clamp
                # every sample above 255 to white. Match any PNG transparency
                # key at the original precision, before rounding the luminance.
                key = src.info.pop("transparency", None)
                gray = src.point(lambda value: value * (1 / 257)).convert("L")
                if key is not None:
                    alpha = [255] * 65536
                    alpha[key] = 0
                    gray.putalpha(src.convert("I").point(alpha, "L"))
                src = gray
            if src.mode in ("P", "1") or "transparency" in src.info:
                src = src.convert("RGBA")
            src.thumbnail((_MAX_SIDE, _MAX_SIDE), Image.Resampling.LANCZOS)
            return _clean(src.convert("RGBA"))
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ValueError("This image is too large. Choose a smaller photo.") from exc
    except (OSError, SyntaxError) as exc:
        raise ValueError(
            "Cannot read this image. Choose a PNG, JPEG, WebP or BMP."
        ) from exc


def _paper(rgba):
    """Approximate the paper behind the ink, retaining local color and lighting."""
    # Work at a reduced size. The closing operation fills dark pen strokes,
    # then restores gradual shadows instead of assuming the whole sheet is white.
    scale = min(1, 280 / max(rgba.size))
    size = tuple(max(1, round(n * scale)) for n in rgba.size)
    small = rgba.resize(size, Image.Resampling.BOX)
    paper = Image.new("RGB", size, "white")
    paper.paste(small, mask=small.getchannel("A"))
    paper = paper.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(9))
    paper = paper.filter(ImageFilter.BoxBlur(1))
    # Do not treat a very broad, saturated pen stroke as a new paper color.
    r, g, b = paper.split()
    floor = ImageChops.lighter(ImageChops.lighter(r, g), b).point(
        lambda x: max(120, x - 42)
    )
    return tuple(
        ImageChops.lighter(channel, floor).resize(rgba.size, Image.Resampling.BILINEAR)
        for channel in (r, g, b)
    )


def auto_remove(image, strength=50):
    """Return RGBA ink with soft edges. Higher strength rejects fainter contrasts."""
    rgba = image.convert("RGBA")
    paper = _paper(rgba)
    *channels, alpha = rgba.split()
    # Normalize each channel's contrast against its local paper level. The
    # premultiplied La conversion computes 255 * (paper - channel) / paper in C.
    contrast = Image.new("L", rgba.size)
    for channel, base in zip(channels, paper):
        delta = ImageChops.subtract(base, channel)
        normalized = Image.merge("La", (delta, base)).convert("LA").getchannel("L")
        contrast = ImageChops.lighter(contrast, normalized)

    strength = min(100, max(0, strength))
    low = 2 + 0.006 * strength**2
    high = 168 + 0.60 * strength
    matte = contrast.point(
        [max(0, min(255, round(255 * (v - low) / (high - low)))) for v in range(256)]
    )
    # Undo the paper's contribution before applying alpha. Keeping the original
    # pale RGB along antialiased edges would produce a light halo on a dark PDF.
    remaining = ImageChops.invert(matte)
    ink = tuple(
        ImageChops.subtract(channel, ImageChops.multiply(base, remaining))
        for channel, base in zip(channels, paper)
    )
    result = Image.merge("RGBa", (*ink, matte)).convert("RGBA")
    result.putalpha(ImageChops.multiply(alpha, matte))
    return _clean(result)


def _connected(mask, seed):
    """Keep the seed's four-connected component using horizontal scanline runs."""
    width = mask.width
    remaining = bytearray(mask.tobytes())
    pending = []

    def take(pixel):
        row = pixel // width * width
        left = remaining.rfind(b"\0", row, pixel) + 1
        left = max(left, row)
        right = remaining.find(b"\0", pixel, row + width)
        if right < 0:
            right = row + width
        remaining[left:right] = b"\0" * (right - left)
        pending.append((left, right))
        return right

    take(seed)
    while pending:
        left, right = pending.pop()
        for delta in (-width, width):
            start, end = left + delta, right + delta
            if start < 0 or end > len(remaining):
                continue
            while start < end:
                hit = remaining.find(b"\xff", start, end)
                if hit < 0:
                    break
                start = take(hit)
    rest = Image.frombytes("L", mask.size, bytes(remaining))
    return ImageChops.subtract(mask, rest)


def wand_mask(image, xy, tolerance=28, contiguous=True):
    """Return an L mask, 255 for selected pixels and 0 elsewhere."""
    x, y = xy
    if not (0 <= x < image.width and 0 <= y < image.height):
        raise ValueError("Click inside the signature image.")
    x, y = int(x), int(y)
    # Ignore hidden RGB under transparent pixels, but distinguish alpha levels.
    rgba = image.convert("RGBA").convert("RGBa")
    seed = Image.new("RGBa", rgba.size, rgba.getpixel((x, y)))
    r, g, b, a = ImageChops.difference(rgba, seed).split()
    distance = ImageChops.lighter(ImageChops.lighter(r, g), ImageChops.lighter(b, a))
    limit = round(min(100, max(0, tolerance)) * 2.55)
    mask = distance.point([255 if n <= limit else 0 for n in range(256)])
    if not contiguous or mask.getextrema()[0] == 255:
        return mask
    return _connected(mask, y * image.width + x)


def crop_ink(image):
    """Trim empty margins and retain a small cushion around every visible stroke."""
    rgba = image.convert("RGBA")
    box = rgba.getchannel("A").getbbox()
    if not box:
        raise ValueError("No visible ink remains. Undo an edit or reduce the strength.")
    left, top, right, bottom = box
    pad = min(12, max(2, round(max(right - left, bottom - top) * 0.01)))
    bounds = (
        max(0, left - pad),
        max(0, top - pad),
        min(rgba.width, right + pad),
        min(rgba.height, bottom + pad),
    )
    return _clean(rgba.crop(bounds))
