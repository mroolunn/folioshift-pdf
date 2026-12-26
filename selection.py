"""Single-page mixed selections. All edits are staged in a disposable document."""

from dataclasses import dataclass

import text_markup
from engine import letters, marks, match, pdf, spans, text_line
from form_fields import locked


@dataclass
class Object:
    kind: str
    rect: pdf.Rect
    key: int


def inventory(page, items):
    """Use a disposable page so widget appearances are not counted as drawings."""
    objects = []
    for a in page.annots():
        if (
            a.type[0] == pdf.PDF_ANNOT_INK
            and a.info.get("subject") == "PDF Editor tick"
        ):
            pts = [pdf.Point(*q) for q in a.vertices[0]]
            r = pdf.Rect(
                min(q.x for q in pts),
                min(q.y for q in pts),
                max(q.x for q in pts),
                max(q.y for q in pts),
            )
            objects.append(Object("tick", r, a.xref))
    for w in page.widgets():
        if w.field_type == pdf.PDF_WIDGET_TYPE_CHECKBOX:
            objects.append(Object("checkbox", w.rect, w.xref))
    doc = page.parent
    doc.xref_set_key(page.xref, "Annots", "null")
    page = doc.reload_page(page)
    for i, (r, _, _) in enumerate(marks(page)):
        objects.append(Object("drawing", r + (-0.05, -0.05, 0.05, 0.05), i))
    objects.extend(Object("text", pdf.Rect(s["bbox"]), i) for i, s in enumerate(items))
    return objects


def same(a, b):
    return max(abs(x - y) for x, y in zip(a, b)) <= 1.2


def replay(page, d, offset):
    shape = page.new_shape()
    for op, *pts in d["items"]:
        if op == "re":
            shape.draw_rect(pts[0] + offset)
        elif op == "qu":
            shape.draw_quad(pdf.Quad([v + offset.tl for v in pts[0]]))
        elif op in ("l", "c"):
            fn = shape.draw_line if op == "l" else shape.draw_bezier
            fn(*(v + offset.tl for v in pts))
        else:
            raise ValueError("Unsupported path. The selection has not changed.")
    shape.finish(
        width=d.get("width") or 1,
        color=d.get("color"),
        fill=d.get("fill"),
        closePath=bool(d.get("closePath")),
        even_odd=bool(d.get("even_odd")),
        lineCap=max(d.get("lineCap") or (0,)),
        lineJoin=int(d.get("lineJoin") or 0),
        dashes=d.get("dashes"),
        fill_opacity=d.get("fill_opacity") or 1,
        stroke_opacity=d.get("stroke_opacity") or 1,
    )
    shape.commit()


def write_span(page, s, delta):
    if not s["horizontal"]:
        raise ValueError("This selection includes rotated or transparent text.")
    value = s["text"]
    line = text_line(value, match(s), bool(s["flags"] & 16), bool(s["flags"] & 2))
    start = pdf.Point(s["origin"]) + delta
    width = line.width * s["size"]
    stretch = pdf.Rect(s["bbox"]).width / max(0.01, width)
    line.insert(page, start, s["size"], pdf.sRGB_to_pdf(s["color"]), stretch=stretch)


def transform(data, n, objects, movement=None):
    if not objects:
        return data
    with pdf.open(stream=data, filetype="pdf") as d:
        p = d[n]
        if any(a.type[0] == pdf.PDF_ANNOT_REDACT for a in p.annots()):
            raise ValueError("Resolve pending redactions first.")
        delta = (
            pdf.Point(*(movement or (0, 0))) * p.derotation_matrix
            - pdf.Point(0, 0) * p.derotation_matrix
        )
        shift = pdf.Rect(delta.x, delta.y, delta.x, delta.y)
        bounds = p.rect * p.derotation_matrix
        if movement and any(not bounds.contains(o.rect + shift) for o in objects):
            raise ValueError("Keep the whole selection inside the page.")
        original = list(spans(p))
        ids = {o.key for o in objects if o.kind == "text"}
        kept = [s for k, s in enumerate(original) if k not in ids]
        selected = [s for k, s in enumerate(original) if k in ids]
        boxes = [o.rect for o in objects if o.kind == "drawing"]
        if movement:
            stationary = [
                w.rect
                for w in p.widgets()
                if not any(o.kind == "checkbox" and o.key == w.xref for o in objects)
            ]
            for o in objects:
                if any((o.rect + shift).intersects(r) for r in stationary):
                    raise ValueError("The selection would cover a form field.")
                for s in kept:
                    hit = (o.rect + shift) & pdf.Rect(s["bbox"])
                    if (
                        hit.get_area()
                        > min(o.rect.get_area(), pdf.Rect(s["bbox"]).get_area()) * 0.20
                    ):
                        raise ValueError(
                            "The selection would cover existing text. Choose a clear area."
                        )
        links = [l["from"] * p.derotation_matrix for l in p.get_links()]

        def cut(r):
            if any(r.intersects(link) for link in links):
                raise ValueError("Selection overlaps a hyperlink.")
            p.add_redact_annot(r, fill=False, cross_out=False)

        if selected:
            destinations = [
                pdf.Rect(s["bbox"]) + shift if movement else None for s in selected
            ]
            text_markup.retarget(p, selected, destinations)
        # Keep form appearances and annotations separate from page content.
        kind, refs = d.xref_get_key(p.xref, "Annots")
        d.xref_set_key(p.xref, "Annots", "null")
        p = d.reload_page(p)
        paths = p.get_drawings()
        chosen = [a for a in paths if any(same(a["rect"], r) for r in boxes)]
        if boxes:
            for r, pad, _ in marks(p):
                if any(same(r, b) for b in boxes):
                    cut(r + (-pad, -pad, pad, pad))
                    p.apply_redactions(
                        images=0,
                        graphics=pdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                        text=pdf.PDF_REDACT_TEXT_NONE,
                    )
            remaining = p.get_drawings()
            if len(remaining) != len(paths) - len(chosen) or any(
                same(a["rect"], r) for a in remaining for r in boxes
            ):
                raise ValueError(
                    "Cannot separate these paths. Select the whole box and its contents."
                )
        if selected:
            for s in selected:
                r = pdf.Rect(s["bbox"])
                cut(
                    pdf.Rect(
                        r.x0 + r.width * 0.001,
                        r.y0 + r.height * 0.42,
                        r.x1 - r.width * 0.001,
                        r.y0 + r.height * 0.58,
                    )
                )
            p.apply_redactions(images=0, graphics=0, text=0)
            if letters(spans(p)) != letters(kept):
                raise ValueError("Could not isolate this text safely.")
        if movement:
            for path in chosen:
                replay(p, path, shift)
            for s in selected:
                write_span(p, s, delta)
        d.xref_set_key(p.xref, "Annots", refs if kind != "null" else "null")
        # Widget deletion can hold a reference to the next annotation. Do
        # it after the last page reload, with the original /Annots restored.
        p = d.reload_page(p)
        for o in objects:
            if o.kind == "tick":
                a = p.load_annot(o.key)
                strokes = [
                    [tuple(pdf.Point(*v) + delta) for v in stroke]
                    for stroke in a.vertices
                ]
                p.delete_annot(a)
                if movement:
                    a = p.add_ink_annot(strokes)
                    a.set_info(subject="PDF Editor tick")
                    a.set_border(width=1.7)
                    a.set_colors(stroke=(0.03, 0.28, 0.62))
                    a.update()
            if o.kind == "checkbox":
                w = p.load_widget(o.key)
                if locked(d, w):
                    raise ValueError("This form field is read only or locked.")
                if movement:
                    text_markup.move_rect(p, w.xref, w.rect, w.rect + shift)
                else:
                    p.delete_widget(w)
        result = d.tobytes(garbage=3, deflate=True)
    with pdf.open(stream=result, filetype="pdf") as check:
        if letters(spans(check[n])) != letters(original if movement else kept):
            raise ValueError("Text verification failed. No changes were applied.")
    return result
