import os
import re
import tempfile
from collections import Counter
from pathlib import Path

import pymupdf as pdf

import form_fields
import text_markup
from pdf_text import TextLine, is_myanmar, optimized_copy

form_field = form_fields.form_field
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
    "Myanmar Text": "mmrtext",
}


def match(s):
    if is_myanmar(s.get("text", "")):
        return "Myanmar Text"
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
    if f == "Myanmar Text" and i:
        raise ValueError("Myanmar Text has no italic style. Turn off Italic.")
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


def text_line(value, family, bold, italic):
    if is_myanmar(value):
        family = "Myanmar Text"
    return TextLine(value, face(family, bold, italic))


def _rgb(color):
    return tuple(int(color[j : j + 2], 16) / 255 for j in (1, 3, 5))


def _contents(page, refs):
    page.parent.xref_set_key(
        page.xref, "Contents", "[" + " ".join(f"{ref} 0 R" for ref in refs) + "]"
    )


# A common flat PDF contains one font setup followed by independent,
# absolutely positioned text objects. Only split this strict subset. An
# arbitrary content stream may share transformations, clips or graphics state.
_FONT = re.compile(rb"1 0 0 1 0 0 cm\s+BT (/[A-Za-z0-9._-]+ [\d.]+ Tf [\d.]+ TL) ET")
_LINE = re.compile(rb"BT (1 0 0 1 [-\d.]+ [-\d.]+ Tm \((?:[^()\\]|\\.)*\) Tj T\*) ET")


def _isolate_lines(page):
    original = page.get_contents()
    if len(original) != 1:
        return
    doc = page.parent
    raw = doc.xref_stream(original[0])
    if len(raw) > 512000:
        return
    lines = raw.strip().splitlines()
    if not 3 <= len(lines) <= 257:
        return
    setup = _FONT.fullmatch(lines[0].strip())
    if not setup:
        return
    commands = [_LINE.fullmatch(line.strip()) for line in lines[1:]]
    if not all(commands):
        return

    def snapshot():
        m = pdf.Matrix(1, 1)
        if max(page.rect.width, page.rect.height) > 1400:
            z = 1400 / max(page.rect.width, page.rect.height)
            m = pdf.Matrix(z, z)
        return (
            [(s["text"], s["origin"], s["bbox"]) for s in spans(page)],
            page.get_pixmap(matrix=m, annots=False).samples,
        )

    before = snapshot()
    refs = []
    for cmd in commands:
        ref = doc.get_new_xref()
        doc.update_object(ref, "<<>>")
        doc.update_stream(ref, b"q\nBT\n" + setup[1] + b"\n" + cmd[1] + b"\nET\nQ\n")
        refs.append(ref)
    _contents(page, refs)
    if before != snapshot():
        _contents(page, original)


def _remove_standalone(page, selected, remaining):
    """Keep logical order when the selected line has its own isolated stream."""
    doc, refs = page.parent, page.get_contents()
    if len(refs) > 256:
        return None
    expected = [(s["text"], s["origin"]) for s in remaining]
    for idx, ref in enumerate(refs):
        raw = doc.xref_stream(ref).strip()
        if not (raw.startswith(b"q\nBT\n") and raw.endswith(b"ET\nQ")):
            continue
        try:
            _contents(page, [ref])
            isolated = list(spans(page))
            if len(isolated) != 1 or isolated[0]["text"] != selected["text"]:
                continue
            if any(kind != "fill-text" for kind, _ in page.get_bboxlog()):
                continue
            _contents(page, refs[:idx] + refs[idx + 1 :])
            if [(s["text"], s["origin"]) for s in spans(page)] == expected:
                return idx
        finally:
            _contents(page, refs)
    return None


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
            line = text_line(value, f, b, i)
            width = line.width * size
            if fit and width > box.width:
                size *= box.width / width
                if size < 3:
                    raise ValueError(
                        "The replacement would be too small. Shorten it or disable auto-fit."
                    )
            area = pdf.Rect(
                pt.x,
                pt.y - size * 0.7,
                pt.x + line.width * size,
                pt.y + size * 0.13,
            )
            if not bounds.contains(area):
                raise ValueError(
                    "The text would go outside the page. Shorten it or reduce the size."
                )
            if any(area.intersects(w.rect) for w in p.widgets()):
                raise ValueError("This would cover a form field. Shorten the text.")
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
        has_marks = any(text_markup.linked(p, [s]))
        if has_marks and not value.strip():
            text_markup.retarget(p, [s], [None])
        _isolate_lines(p)
        position = _remove_standalone(p, s, items)
        if position is not None:
            refs = p.get_contents()
            refs.pop(position)
            _contents(p, refs)
        else:
            p.add_redact_annot(band, fill=False, cross_out=False)
            p.apply_redactions(images=0, graphics=0, text=0)
        expected = letters(items)
        if letters(spans(p)) != expected:
            raise ValueError(
                "Could not isolate this selection from nearby text. No change was made."
            )
        if value.strip():
            # For a flattened multi-line stream, put the first replacement
            # back first only if no page artwork could cover the new text.
            prepend = (
                position is None
                and k == 0
                and not any(
                    kind != "fill-text" and pdf.Rect(rect).intersects(area)
                    for kind, rect in p.get_bboxlog()
                )
            )
            line.insert(p, pt, size, _rgb(color), overlay=not prepend)
            if position is not None:
                content = p.get_contents()
                content.insert(position, content.pop())
                _contents(p, content)
            if has_marks:
                replacement = min(
                    spans(p), key=lambda item: abs(pdf.Point(item["origin"]) - pt)
                )
                if abs(pdf.Point(replacement["origin"]) - pt) > 1:
                    raise ValueError("Could not relocate the mark on this line.")
                text_markup.retarget(p, [s], [pdf.Rect(replacement["bbox"])])
            expected.update(c for c in value if not c.isspace())
        result = doc.tobytes(garbage=3, deflate=True)
    with pdf.open(stream=result, filetype="pdf") as check:
        if letters(spans(check[n])) != expected:
            raise ValueError("The saved text could not be verified. Try another font.")
    return result


def save_copy(data, source, target):
    if target.resolve() == source.resolve() or (
        target.exists() and source.exists() and target.samefile(source)
    ):
        raise ValueError("Choose a different file name to preserve the original.")
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(optimized_copy(data))
            out.close()
            with pdf.open(tmp, filetype="pdf") as check:
                if not check.is_pdf or not len(check):
                    raise ValueError("The saved copy could not be verified.")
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
        if kind in ("Add tick", "Fill form"):
            updated = form_fields.fill_at(p, pt, kind, options)
            if updated is not None:
                return updated
        if kind == "Add text":
            value, f, size, b, i, color, _ = options
            if not value.strip():
                return data
            line = text_line(value, f, b, i)
            x, y = xy
            width = line.width * size
            if (
                x < 0
                or x + width > p.rect.width
                or y - size * 0.8 < 0
                or y + size * 0.25 > p.rect.height
            ):
                raise ValueError(
                    "Text goes outside the page. Reduce the size or move the starting point."
                )
            area = (
                pdf.Rect(x, y - size * 0.8, x + width, y + size * 0.25)
                * p.derotation_matrix
            )
            if any(area.intersects(w.rect) for w in p.widgets()):
                raise ValueError("Use Fill form instead of drawing text over a field.")
            if any(area.intersects(pdf.Rect(s["bbox"])) for s in spans(p)):
                raise ValueError("This would cover existing text. Choose a clear area.")
            line.insert(p, pt, size, _rgb(color), rotate=p.rotation)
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
                text_markup.add(p, pdf.PDF_ANNOT_HIGHLIGHT, rect)
        elif kind == "Add tick":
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
        else:
            raise ValueError("Choose a supported tool.")
        return doc.tobytes(garbage=3, deflate=True)
