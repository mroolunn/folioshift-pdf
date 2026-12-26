"""Reversible local edits for a single signature. No cache on disk."""

from dataclasses import dataclass, replace
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

from signature_mask import auto_remove, crop_ink, load_signature, wand_mask


@dataclass(frozen=True)
class SignatureImage:
    png: bytes
    width: float
    path: Path


@dataclass(frozen=True)
class _State:
    # 0 erases, 128 follows the automatic result, 255 restores the source.
    overrides: Image.Image
    bounds: tuple[int, int, int, int]
    strength: int | None = None


class SignatureEdit:
    def __init__(self, path):
        self.path = Path(path)
        self._source = self.original = load_signature(path)
        self._full_bounds = (0, 0, *self._source.size)
        self.state = self._initial()
        self.history = []
        self.future = []
        self.selection = None
        # A maximum of 64 MiB of one-channel undo masks.
        self.limit = min(
            30, 64 * 1024**2 // (self.original.width * self.original.height)
        )
        self._base = self.image = self.original

    def _initial(self):
        return _State(Image.new("L", self._source.size, 128), self._full_bounds)

    def _apply(self, state):
        # Keep the paper estimate in source coordinates. Re-estimating it on a
        # cropped patch could change already-cleaned pixels near the new edges.
        base = self._base
        if self.state.strength != state.strength:
            base = (
                self._source
                if state.strength is None
                else auto_remove(self._source, state.strength)
            )
        original = self.original
        if self.state.bounds != state.bounds:
            original = (
                self._source
                if state.bounds == self._full_bounds
                else self._source.crop(state.bounds)
            )
        result = base.crop(state.bounds)
        result.paste((0, 0, 0, 0), mask=state.overrides.point([255] + [0] * 255))
        result.paste(original, mask=state.overrides.point([0] * 255 + [255]))
        self._base = base
        self.original = original
        self.image = result
        self.state = state
        self.selection = None

    def _commit(self, state):
        previous = self.state
        self._apply(state)
        self.history.append(previous)
        del self.history[: -self.limit]
        self.future.clear()

    def undo(self):
        if self.history:
            previous = self.state
            self._apply(self.history[-1])
            self.history.pop()
            self.future.append(previous)

    def redo(self):
        if self.future:
            previous = self.state
            self._apply(self.future[-1])
            self.future.pop()
            self.history.append(previous)

    def reset(self):
        self._commit(self._initial())

    def automatic(self, strength):
        if strength != self.state.strength:
            self._commit(replace(self.state, strength=strength))

    def crop(self, box):
        """Crop in local pixels, with the right and bottom edges excluded."""
        if (
            not isinstance(box, (tuple, list))
            or len(box) != 4
            or not all(isinstance(v, int) and not isinstance(v, bool) for v in box)
        ):
            raise ValueError("Choose a crop with four integer pixel coordinates.")
        left, top, right, bottom = box
        width, height = self.image.size
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            raise ValueError("Choose a nonempty crop inside the image.")
        if (left, top, right, bottom) == (0, 0, width, height):
            return
        x, y = self.state.bounds[:2]
        bounds = (x + left, y + top, x + right, y + bottom)
        self._commit(
            replace(self.state, bounds=bounds, overrides=self.state.overrides.crop(box))
        )

    def select(self, tool, points, tolerance=28, contiguous=True, combine="replace"):
        if combine == "subtract" and self.selection is None:
            return
        if tool == "Wand":
            area = wand_mask(self.image, points[0], tolerance, contiguous)
        else:
            area = Image.new("L", self.original.size)
            pen = ImageDraw.Draw(area)
            if tool == "Box":
                (x, y), (u, v) = points[0], points[-1]
                pen.rectangle((min(x, u), min(y, v), max(x, u), max(y, v)), fill=255)
            elif tool == "Lasso" and len(set(points)) >= 3:
                pen.polygon(points, fill=255)
            else:
                if combine == "replace":
                    self.selection = None
                return
        if self.selection is not None:
            if combine == "add":
                area = ImageChops.lighter(self.selection, area)
            elif combine == "subtract":
                area = ImageChops.subtract(self.selection, area)
        self.selection = area if area.getbbox() else None

    def cut(self, keep=False):
        if self.selection is None:
            return
        area = ImageChops.invert(self.selection) if keep else self.selection
        layer = self.state.overrides.copy()
        layer.paste(0, mask=area)
        self._commit(replace(self.state, overrides=layer))

    def brush(self, points, diameter, restore=False):
        layer = self.state.overrides.copy()
        pen = ImageDraw.Draw(layer)
        color = 255 if restore else 0
        pen.line(points, fill=color, width=diameter, joint="curve")
        r = diameter // 2
        for x, y in (points[0], points[-1]):
            if diameter == 1:
                pen.point((x, y), fill=color)
            else:
                pen.ellipse(
                    (x - r, y - r, x - r + diameter - 1, y - r + diameter - 1),
                    fill=color,
                )
        self._commit(replace(self.state, overrides=layer))

    def export(self, width, trim=True):
        image = crop_ink(self.image) if trim else self.image.copy()
        alpha = image.getchannel("A")
        if not alpha.getbbox():
            raise ValueError(
                "No visible ink remains. Undo an edit or reduce the strength."
            )
        # Do not embed photo metadata or hidden pixels from discarded regions.
        image.info.clear()
        image.paste((0, 0, 0, 0), mask=alpha.point([255] + [0] * 255))
        png = BytesIO()
        image.save(png, "PNG")
        return SignatureImage(png.getvalue(), width, self.path)
