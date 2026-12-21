import os
import tempfile
from collections import Counter
from pathlib import Path

import pymupdf as pdf

pdf.TOOLS.set_small_glyph_heights(True)
FONTS = {
    "Arial": "arial",
    "Times New Roman": "times",
    "Courier New": "cour",
    "Calibri": "calibri",
    "Cambria": "cambria",
    "Verdana": "verdana",
    "Tahoma": "tahoma",
    "Segoe UI": "segoeui",
    "Georgia": "georgia",
}


def match(s):
    name = s["font"].lower().replace(" ", "").split("+")[-1]
    fallback = (
        "Courier New"
        if s["flags"] & 8
        else "Times New Roman"
        if s["flags"] & 4
        else "Arial"
    )
    return next((f for f in FONTS if f.lower().replace(" ", "") in name), fallback)


def face(f, b, i):
    root = FONTS[f]
    suffix = ("", "b", "i", "z")[b + 2 * i]
    if f in ("Arial", "Times New Roman", "Courier New"):
        suffix = ("", "bd", "i", "bi")[b + 2 * i]
    if f == "Segoe UI":
        root = ("segoeui", "segoeuib", "segoeuii", "segoeuiz")[b + 2 * i]
        suffix = ""
    path = Path(os.environ["WINDIR"]) / "Fonts" / (root + suffix + ".ttf")
    if not path.exists():
        raise ValueError(
            "This font style is unavailable. Choose another font or turn off bold or italic."
        )
    return str(path)


def spans(page):
    flags = pdf.TEXTFLAGS_RAWDICT & ~pdf.TEXT_PRESERVE_IMAGES
    if next(page.widgets(), None) is not None:
        # Checkbox appearance glyphs are form state, not editable page text.
        rotation = page.rotation
        try:
            if rotation:
                page.set_rotation(0)
            display = page.get_displaylist(annots=False)
            raw = pdf.TextPage(display.get_textpage(flags)).extractRAWDICT()
        finally:
            if rotation:
                page.set_rotation(rotation)
    else:
        raw = page.get_text("rawdict", flags=flags)
    for block in raw["blocks"]:
        for line in block.get("lines", []):
            for s in line["spans"]:
                s["text"] = "".join(ch["c"] for ch in s["chars"]).replace(chr(160), " ")
                if s["text"].strip():
                    s["horizontal"] = (
                        line["dir"][0] > 0.9999 and s.get("alpha", 255) == 255
                    )
                    yield s


def letters(items):
    return Counter(c for s in items for c in s["text"] if not c.isspace())


def change(data, n, k, value, f, size, b, i, color, fit):
    with pdf.open(stream=data, filetype="pdf") as doc:
        p = doc[n]
        if any(a.type[0] == pdf.PDF_ANNOT_REDACT for a in p.annots()):
            raise ValueError(
                "This page contains pending redactions. Resolve them before editing."
            )
        items = list(spans(p))
        s = items.pop(k)
        if not s["horizontal"]:
            raise ValueError("Only horizontal, opaque text can be edited.")
        box = pdf.Rect(s["bbox"])
        pt = pdf.Point(s["origin"])
        bounds = p.rect * p.derotation_matrix
        if value.strip():
            if any(0x590 <= ord(c) <= 0x109F for c in value):
                raise ValueError(
                    "This script requires complex text shaping, which is unavailable in this editor."
                )
            path = face(f, b, i)
            font = pdf.Font(fontfile=path)
            if any(not font.has_glyph(ord(c)) for c in value):
                raise ValueError(
                    "This font lacks a character. Please choose another font."
                )
            width = font.text_length(value, fontsize=size)
            if fit and width > box.width:
                size *= box.width / width
                if size < 3:
                    raise ValueError(
                        "The replacement would be too small. Shorten it or disable auto-fit."
                    )
            area = pdf.Rect(
                pt.x,
                pt.y - size * 0.7,
                pt.x + font.text_length(value, fontsize=size),
                pt.y + size * 0.13,
            )
            if not bounds.contains(area):
                raise ValueError(
                    "The text would go outside the page. Shorten it or reduce the size."
                )
            for other in items:
                overlap = area & pdf.Rect(other["bbox"])
                if overlap.width > 1 and overlap.height > size * 0.2:
                    raise ValueError(
                        "The replacement would overlap other text. Reduce the size or shorten it."
                    )
        # Only touch a narrow band inside the selected glyphs.
        band = pdf.Rect(
            box.x0 + box.width * 0.001,
            box.y0 + box.height * 0.42,
            box.x1 - box.width * 0.001,
            box.y0 + box.height * 0.58,
        )
        if any(
            band.intersects(link["from"] * p.derotation_matrix)
            for link in p.get_links()
        ):
            raise ValueError(
                "Editing linked text could remove the link. This selection is protected."
            )
        p.add_redact_annot(band, fill=False, cross_out=False)
        p.apply_redactions(images=0, graphics=0, text=0)
        expected = letters(items)
        if letters(spans(p)) != expected:
            raise ValueError(
                "Could not isolate this selection from nearby text. No change was made."
            )
        if value.strip():
            name = "Edit" + Path(path).stem
            p.insert_text(
                pt,
                value,
                fontname=name,
                fontfile=path,
                fontsize=size,
                color=tuple(int(color[j : j + 2], 16) / 255 for j in (1, 3, 5)),
            )
            expected.update(c for c in value if not c.isspace())
        result = doc.tobytes(garbage=3, deflate=True)
    with pdf.open(stream=result, filetype="pdf") as check:
        if letters(spans(check[n])) != expected:
            raise ValueError("The saved text could not be verified. Try another font.")
    return result


def save_copy(data, source, target):
    if target.resolve() == source.resolve() or (
        target.exists() and target.samefile(source)
    ):
        raise ValueError("Choose a different file name to preserve the original.")
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(data)
            out.close()
            with pdf.open(tmp, filetype="pdf") as check:
                assert len(check)
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)


def marks(page):
    """Group nearly identical fill and stroke paths into one selectable mark."""
    groups = []
    for drawing in page.get_drawings():
        r = pdf.Rect(drawing["rect"])
        if r.is_infinite or min(r.width, r.height) > 90 or max(r.width, r.height) < 0.2:
            continue
        if r.width > 100 and r.height > 8 or r.height > 100 and r.width > 8:
            continue
        pad = max(1, 10 * (drawing.get("width") or 0) + 0.5)
        for group in groups:
            if max(abs(a - b) for a, b in zip(group[0], r)) <= 1.2:
                group[1] = max(group[1], pad)
                group[2] += 1
                break
        else:
            groups.append([r, pad, 1])
    return sorted(groups, key=lambda g: g[0].get_area())


def remove_mark(data, n, mark):
    r, pad, count = mark
    area = r + (-pad, -pad, pad, pad)
    with pdf.open(stream=data, filetype="pdf") as d:
        p = d[n]
        if any(a.type[0] == pdf.PDF_ANNOT_REDACT for a in p.annots()):
            raise ValueError("Resolve pending redactions before removing marks.")
        if any(
            area.intersects(link["from"] * p.derotation_matrix)
            for link in p.get_links()
        ):
            raise ValueError("This mark overlaps a link.")
        before = p.get_drawings()
        original = letters(spans(p))
        p.add_redact_annot(area, fill=False, cross_out=False)
        p.apply_redactions(
            images=pdf.PDF_REDACT_IMAGE_NONE,
            graphics=pdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
            text=pdf.PDF_REDACT_TEXT_NONE,
        )
        result = d.tobytes(garbage=3, deflate=True)
    with pdf.open(stream=result, filetype="pdf") as check:
        p = check[n]
        after = p.get_drawings()
        if len(before) - len(after) != count or any(
            max(abs(a - b) for a, b in zip(r, x["rect"])) <= 1.2 for x in after
        ):
            raise ValueError("Could not isolate this drawing. No changes made.")
        if letters(spans(p)) != original:
            raise ValueError("Could not preserve nearby text. No changes made.")
    return result


def place(data, n, kind, xy, options=None):
    with pdf.open(stream=data, filetype="pdf") as doc:
        p = doc[n]
        pt = pdf.Point(*xy) * p.derotation_matrix
        if kind == "Add text":
            value, f, size, b, i, color, _ = options
            if not value.strip():
                return data
            path = face(f, b, i)
            font = pdf.Font(fontfile=path)
            if any(
                not font.has_glyph(ord(c)) or 0x590 <= ord(c) <= 0x109F for c in value
            ):
                raise ValueError("Choose a supported font and script.")
            x, y = xy
            width = font.text_length(value, fontsize=size)
            if (
                x + width > p.rect.width
                or y - size * 0.8 < 0
                or y + size * 0.25 > p.rect.height
            ):
                raise ValueError(
                    "Text goes outside the page. Reduce the size or move the starting point."
                )
            p.insert_text(
                pt,
                value,
                fontfile=path,
                fontname="Edit" + Path(path).stem,
                fontsize=size,
                rotate=p.rotation,
                color=tuple(int(color[j : j + 2], 16) / 255 for j in (1, 3, 5)),
            )
        elif kind == "Highlight":
            rect = pdf.Rect(options)
            existing = next(
                (
                    a
                    for a in p.annots()
                    if a.type[0] == pdf.PDF_ANNOT_HIGHLIGHT
                    and a.info.get("subject") == "PDF Editor highlight"
                    and max(
                        abs(a1 - b1)
                        for a1, b1 in zip((*a.vertices[0], *a.vertices[3]), rect)
                    )
                    < 2
                ),
                None,
            )
            if existing:
                p.delete_annot(existing)
            else:
                annot = p.add_highlight_annot(rect)
                annot.set_info(subject="PDF Editor highlight")
                annot.update()
        else:
            existing = next(
                (
                    a
                    for a in p.annots()
                    if a.type[0] == pdf.PDF_ANNOT_INK
                    and a.info.get("subject") == "PDF Editor tick"
                    and any(
                        abs(pt.x - x) <= 6 and abs(pt.y - y) <= 6
                        for x, y in a.vertices[0]
                    )
                ),
                None,
            )
            if existing:
                p.delete_annot(existing)
            else:
                x, y = xy
                pts = [
                    pdf.Point(x + dx, y + dy) * p.derotation_matrix
                    for dx, dy in [(-4.5, 0), (-1, 3.5), (5, -4)]
                ]
                annot = p.add_ink_annot([[tuple(q) for q in pts]])
                annot.set_info(subject="PDF Editor tick")
                annot.set_border(width=1.7)
                annot.set_colors(stroke=(0.03, 0.28, 0.62))
                annot.update()
        return doc.tobytes(garbage=3, deflate=True)
