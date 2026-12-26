"""Snapshot selected objects without retaining live pages or copying form scripts."""

from dataclasses import dataclass
from uuid import uuid4

import text_markup
from engine import letters, pdf, spans
from selection import Object, replay, same, write_span


@dataclass
class Group:
    objects: list[Object]
    text: list
    drawings: list
    ticks: list
    fields: list
    markup: list


def capture(data, number, objects):
    with pdf.open(stream=data, filetype="pdf") as doc:
        page = doc[number]
        items = list(spans(page))
        text, boxes, ticks, fields = [], [], [], []
        for obj in objects:
            if obj.kind == "text":
                text.append(items[obj.key])
            elif obj.kind == "drawing":
                boxes.append(obj.rect)
            elif obj.kind == "tick":
                ticks.append(page.load_annot(obj.key).vertices)
            elif obj.kind == "checkbox":
                widget = page.load_widget(obj.key)
                attrs = {
                    key: getattr(widget, key)
                    for key in (
                        "rect",
                        "field_label",
                        "field_flags",
                        "border_color",
                        "border_width",
                        "border_style",
                        "fill_color",
                        "text_color",
                    )
                }
                attrs["checked"] = widget.field_value not in (None, False, "", "Off")
                fields.append(attrs)
        markup = [(a.type[0], rect) for a, rect, _ in text_markup.linked(page, text)]
        # Widget and ink appearances are handled separately above.
        doc.xref_set_key(page.xref, "Annots", "null")
        page = doc.reload_page(page)
        drawings = [
            path
            for path in page.get_drawings()
            if any(same(path["rect"], box) for box in boxes)
        ]
        if any(not any(same(d["rect"], box) for d in drawings) for box in boxes):
            raise ValueError("Could not copy a drawing. Reselect the group.")
        return Group(objects, text, drawings, ticks, fields, markup)


def placement(page, group, occupied, point):
    bounds = page.rect * page.derotation_matrix
    area = pdf.Rect(group.objects[0].rect)
    for obj in group.objects[1:]:
        area |= obj.rect
    if area.width > bounds.width + 0.01 or area.height > bounds.height + 0.01:
        raise ValueError(
            "This group is larger than the page. Copy a smaller selection."
        )
    if point is not None:
        origin = (area * page.rotation_matrix).tl * page.derotation_matrix
        target = pdf.Point(*point) * page.derotation_matrix
        delta = target - origin
        start = area.tl + delta
    else:
        start = area.tl
    x = max(bounds.x0, min(start.x, bounds.x1 - area.width))
    y = max(bounds.y0, min(start.y, bounds.y1 - area.height))

    # Search from the original position outward. Never silently overlay text.
    def available(left, top):
        dx, dy = left - area.x0, top - area.y0
        shift = pdf.Rect(dx, dy, dx, dy)
        nearby = [r for r in obstacles if r.intersects(area + shift)]
        if not any(
            (obj.rect + shift).intersects(r) for obj in group.objects for r in nearby
        ):
            return shift

    obstacles = [r.rect + (-1, -1, 1, 1) for r in occupied]
    obstacles.extend(w.rect for w in page.widgets())
    shift = available(x, y)
    if shift is not None:
        return shift
    if point is not None:
        raise ValueError("That spot is occupied. Right-click a clear area to paste.")
    # Try nearby rows and columns, including narrow gaps at the page edges.
    xs = {x, bounds.x0, bounds.x1 - area.width}
    ys = {y, bounds.y0, bounds.y1 - area.height}
    for r in obstacles:
        xs.update((r.x0 - area.width - 6, r.x1 + 6))
        ys.update((r.y0 - area.height - 6, r.y1 + 6))
    xs = sorted(
        (v for v in xs if 0 <= v <= bounds.x1 - area.width), key=lambda v: abs(v - x)
    )[:48]
    ys = sorted(
        (v for v in ys if 0 <= v <= bounds.y1 - area.height), key=lambda v: abs(v - y)
    )[:64]
    for left, top in sorted(
        ((a, b) for a in xs for b in ys),
        key=lambda pair: abs(pair[0] - x) + abs(pair[1] - y),
    ):
        shift = available(left, top)
        if shift is not None:
            return shift
    raise ValueError(
        "No clear space found. Right-click a blank area or copy fewer objects."
    )


def paste_group(data, number, group, occupied, point=None):
    with pdf.open(stream=data, filetype="pdf") as doc:
        page = doc[number]
        shift = placement(page, group, occupied, point)
        expected = letters(spans(page)) + letters(group.text)
        for path in group.drawings:
            replay(page, path, shift)
        for item in group.text:
            write_span(page, item, shift.tl)
        for kind, rect in group.markup:
            text_markup.add(page, kind, rect + shift)
        for strokes in group.ticks:
            annot = page.add_ink_annot(
                [
                    [tuple(pdf.Point(*v) + shift.tl) for v in stroke]
                    for stroke in strokes
                ]
            )
            annot.set_info(subject="PDF Editor tick")
            annot.set_border(width=1.7)
            annot.set_colors(stroke=(0.03, 0.28, 0.62))
            annot.update()
        states = {}
        for source in group.fields:
            widget = pdf.Widget()
            widget.field_type = pdf.PDF_WIDGET_TYPE_CHECKBOX
            widget.field_name = "FolioShift_" + uuid4().hex
            for key, value in source.items():
                if key not in ("rect", "checked") and value is not None:
                    setattr(widget, key, value)
            widget.rect = source["rect"] + shift
            widget.field_value = source["checked"]
            states[widget.field_name] = source["checked"]
            page.add_widget(widget)
        result = doc.tobytes(garbage=3, deflate=True)
    with pdf.open(stream=result, filetype="pdf") as check:
        page = check[number]
        if letters(spans(page)) != expected:
            raise ValueError("Could not verify pasted text. No changes made.")
        actual = {
            w.field_name: w.field_value not in (None, False, "", "Off")
            for w in page.widgets()
        }
        if any(actual.get(name) != state for name, state in states.items()):
            raise ValueError("Could not preserve checkbox state. No changes made.")
    return result, shift
