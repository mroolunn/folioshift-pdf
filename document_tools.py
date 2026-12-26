"""Document-level edits staged on disposable PDFs."""

from math import isfinite
from pathlib import Path

from engine import pdf


def restricted(d):
    return (
        d.needs_pass
        or d.get_sigflags() > 0
        or not d.permissions & pdf.PDF_PERM_MODIFY
        or bool(d.metadata.get("encryption"))
    )


def validate_source(d):
    if not d.is_pdf or restricted(d) or not len(d):
        raise ValueError("Only editable, unrestricted PDFs can be combined or changed.")


def packed(doc):
    data = doc.tobytes(garbage=3, deflate=True)
    with pdf.open(stream=data, filetype="pdf") as check:
        if len(check) != len(doc) or not len(check):
            raise ValueError("Unable to verify the new page count.")
    return data


def insert_document(doc, source, at=-1, first=0, last=None):
    """Copy pages and carry visible section titles to their new destinations."""
    last = len(source) - 1 if last is None else last
    offset = (len(doc) if at < 0 else at) - first
    doc.insert_pdf(source, from_page=first, to_page=last, start_at=at)
    toc = doc.get_toc(simple=False)
    extra = []
    for level, title, page in source.get_toc():
        if first < page <= last + 1:
            level = min(level, extra[-1][0] + 1 if extra else 1)
            extra.append([level, title, page + offset])
    if extra:
        doc.set_toc(toc + extra)


def create_document(paths=()):
    with pdf.open() as doc:
        if not paths:
            doc.new_page()
        for file in paths:
            path = Path(file)
            if path.suffix.lower() == ".pdf":
                with pdf.open(path) as incoming:
                    validate_source(incoming)
                    insert_document(doc, incoming)
            else:
                add_image_page(doc, path)
        return packed(doc)


def add_image_page(doc, path, at=-1):
    with pdf.open(path) as image:
        if image.is_pdf or len(image) != 1:
            raise ValueError("Select one PNG or JPEG per page.")
        with pdf.open(stream=image.convert_to_pdf(), filetype="pdf") as converted:
            doc.insert_pdf(converted, start_at=at)


def change_pages(data, n, op, arg=None):
    with pdf.open(stream=data, filetype="pdf") as d:
        validate_source(d)
        if op in ("right", "left"):
            p = d[n]
            p.set_rotation((p.rotation + (90 if op == "right" else -90)) % 360)
        elif op == "delete":
            if len(d) == 1:
                raise ValueError("The document must have at least one page.")
            page = d[n]
            for widget in list(page.widgets()):
                page.delete_widget(widget)
            d.delete_page(n)
            n = min(n, len(d) - 1)
        elif op == "move":
            index = int(arg)
            if not 0 <= index < len(d):
                raise ValueError("Choose a valid destination.")
            if n == index:
                return data, n
            d.move_page(n, -1 if index == len(d) - 1 else index + int(index > n))
            n = index
        elif op == "blank":
            box = d[n].rect
            n += 1
            d.new_page(pno=n, width=box.width, height=box.height)
        elif op == "duplicate":
            with pdf.open(stream=data, filetype="pdf") as other:
                d.insert_pdf(other, from_page=n, to_page=n, start_at=n + 1)
            n += 1
        elif op == "insert":
            n += 1
            at = n
            for path in arg:
                if Path(path).suffix.lower() == ".pdf":
                    with pdf.open(path) as other:
                        validate_source(other)
                        insert_document(d, other, at)
                        at += len(other)
                else:
                    add_image_page(d, path, at)
                    at += 1
        else:
            raise ValueError("Unknown page action.")
        return packed(d), n


def extract(data, first, last):
    with pdf.open(stream=data, filetype="pdf") as source, pdf.open() as out:
        validate_source(source)
        if not 0 <= first <= last < len(source):
            raise ValueError("Choose a valid page range.")
        insert_document(out, source, first=first, last=last)
        return packed(out)


def annotate(data, n, tool, xy, value=None):
    with pdf.open(stream=data, filetype="pdf") as d:
        validate_source(d)
        p = d[n]
        pt = pdf.Point(*xy) * p.derotation_matrix

        def protect_fields(bounds):
            if any(bounds.intersects(field.rect) for field in p.widgets()):
                raise ValueError("This would cover a form field. Choose a clear area.")

        if tool == "Comment":
            protect_fields(pdf.Rect(pt.x, pt.y, pt.x + 20, pt.y + 20))
            a = p.add_text_annot(pt, value)
        elif tool in ("Underline", "Strikeout"):
            quad = pdf.Rect(value)
            fn = p.add_underline_annot if tool == "Underline" else p.add_strikeout_annot
            a = fn(quad)
        elif tool == "Sign":
            # Handwritten ink only. No certificate or digital signature claims.
            strokes = [
                [
                    pdf.Point(x + xy[0], y + xy[1]) * p.derotation_matrix
                    for x, y in stroke
                ]
                for stroke in value
            ]
            points = [pt for line in strokes for pt in line]
            box = pdf.Rect(
                min(q.x for q in points) - 1,
                min(q.y for q in points) - 1,
                max(q.x for q in points) + 1,
                max(q.y for q in points) + 1,
            )
            if not (p.rect * p.derotation_matrix).contains(box):
                raise ValueError("Choose a point farther from the page edge.")
            protect_fields(box)
            a = p.add_ink_annot([[tuple(q) for q in stroke] for stroke in strokes])
            a.set_colors(stroke=(0.05, 0.16, 0.37))
            a.set_border(width=1.4)
        elif tool in ("Image", "Signature image"):
            source, width = value
            if not all(isfinite(v) for v in (*xy, width)) or width <= 0:
                raise ValueError("Choose a valid image position and positive width.")
            pix = pdf.Pixmap(source)
            height = width * pix.height / pix.width
            bounds = pdf.Rect(*xy, xy[0] + width, xy[1] + height)
            if bounds.is_empty or not p.rect.contains(bounds):
                raise ValueError(
                    "Image would extend beyond the page. Reduce width or move it."
                )
            rect = bounds * p.derotation_matrix
            protect_fields(rect)
            # PyMuPDF can apply an offset crop box twice on rotated pages.
            # Work in unrotated page coordinates and restore the view afterwards.
            rotation = p.rotation
            args = (
                {"stream": source}
                if tool == "Signature image"
                else {"filename": source}
            )
            if rotation:
                p.set_rotation(0)
            try:
                p.insert_image(rect, rotate=rotation, **args)
            finally:
                if rotation:
                    p.set_rotation(rotation)
            return packed(d)
        else:
            raise ValueError("Unknown annotation.")
        a.set_info(subject="FolioShift " + tool)
        a.update()
        return packed(d)


def find_hits(data, term):
    with pdf.open(stream=data, filetype="pdf") as doc:
        return [
            (p.number, tuple(r * p.rotation_matrix))
            for p in doc
            for r in p.search_for(term)
        ]
