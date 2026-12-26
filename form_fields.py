"""AcroForm edits on disposable documents. Preserve the author's button appearances."""

import re

import pymupdf as pdf

_KINDS = {
    pdf.PDF_WIDGET_TYPE_CHECKBOX: "checkbox",
    pdf.PDF_WIDGET_TYPE_RADIOBUTTON: "radio",
    pdf.PDF_WIDGET_TYPE_TEXT: "text",
    pdf.PDF_WIDGET_TYPE_COMBOBOX: "choice",
    pdf.PDF_WIDGET_TYPE_LISTBOX: "choice",
}
_LOCKED = (
    pdf.PDF_ANNOT_IS_READ_ONLY
    | pdf.PDF_ANNOT_IS_LOCKED
    | pdf.PDF_ANNOT_IS_LOCKED_CONTENTS
    | pdf.PDF_ANNOT_IS_HIDDEN
    | pdf.PDF_ANNOT_IS_INVISIBLE
    | pdf.PDF_ANNOT_IS_NO_VIEW
)


def _number(doc, xref, key):
    kind, raw = doc.xref_get_key(xref, key)
    return int(raw.split()[0]) if kind in ("int", "xref") else 0


def _refs(doc, xref, key):
    kind, raw = doc.xref_get_key(xref, key)
    if kind == "xref":
        raw = doc.xref_object(int(raw.split()[0]))
    return [int(item) for item in re.findall(r"(\d+)\s+\d+\s+R\b", raw)]


def _field_group(doc, xref):
    """Validate the path from this widget back to the canonical field tree."""
    node, seen = xref, set()
    owner = xref if doc.xref_get_key(node, "T")[0] != "null" else None
    while parent := _number(doc, node, "Parent"):
        if parent in seen or node not in _refs(doc, parent, "Kids"):
            raise ValueError("This form has a broken field hierarchy.")
        seen.add(parent)
        node = parent
        if owner is None and doc.xref_get_key(node, "T")[0] != "null":
            owner = parent
    if owner is None or node not in _refs(doc, doc.pdf_catalog(), "AcroForm/Fields"):
        raise ValueError("This field is missing from the PDF form definition.")
    return owner, _refs(doc, owner, "Kids") or [xref]


def locked(doc, widget):
    return bool(
        widget.field_flags & pdf.PDF_FIELD_IS_READ_ONLY
        or _number(doc, widget.xref, "F") & _LOCKED
    )


def _find(page, point):
    hits = [w for w in page.widgets() if w.rect.contains(point)]
    if len(hits) > 1:
        raise ValueError("Overlapping fields cannot be filled safely.")
    return hits[0] if hits else None


def _kind(w):
    kind = _KINDS.get(w.field_type, "unsupported")
    flags = w.field_flags
    if kind == "text" and flags & (
        pdf.PDF_TX_FIELD_IS_PASSWORD
        | pdf.PDF_TX_FIELD_IS_FILE_SELECT
        | pdf.PDF_TX_FIELD_IS_RICH_TEXT
    ):
        return "unsupported"
    if kind == "choice" and (
        flags & pdf.PDF_CH_FIELD_IS_MULTI_SELECT
        or not w.choice_values
        or any(not isinstance(s, str) for s in w.choice_values)
    ):
        return "unsupported"
    return kind


def form_field(data, n, xy):
    """Describe one field at a point in displayed page coordinates."""
    with pdf.open(stream=data, filetype="pdf") as d:
        page = d[n]
        w = _find(page, pdf.Point(*xy) * page.derotation_matrix)
        if w is None:
            return None
        kind = _kind(w)
        return {
            "kind": kind,
            "name": w.field_name or w.field_label or "Unnamed field",
            "value": (w.field_value or "") if kind != "unsupported" else "",
            "choices": list(w.choice_values or ()) if kind == "choice" else [],
            "readonly": locked(d, w),
            "multiline": kind == "text"
            and bool(w.field_flags & pdf.PDF_TX_FIELD_IS_MULTILINE),
        }


def _appearances(doc, xref):
    kind, raw = doc.xref_get_key(xref, "AP/N")
    if kind == "xref":
        raw = doc.xref_object(int(raw.split()[0]))
    # Reuse the exact PDF names (including #xx escapes) from the appearance map.
    pairs = re.findall(r"/([^\s/<>\[\]()]+)\s+(\d+)\s+\d+\s+R\b", raw)
    if len(pairs) != 2 or not any(name == "Off" for name, _ in pairs):
        raise ValueError("This button needs two distinct normal appearances.")
    if not all(doc.xref_is_stream(int(ref)) for _, ref in pairs):
        raise ValueError("Missing button appearance stream.")
    return next(name for name, _ in pairs if name != "Off")


def _decoded(name):
    return "/" + re.sub(
        rb"#([a-fA-F0-9]{2})", lambda m: bytes.fromhex(m[1].decode()), name.encode()
    ).decode("utf-8", "replace")


def _button(doc, w, kind, owner, siblings):
    states = {ref: _appearances(doc, ref) for ref in siblings}
    state = states[w.xref]
    if kind == "checkbox" and doc.xref_get_key(w.xref, "AS")[1] == _decoded(state):
        state = "Off"
    expected = {}
    for ref, on in states.items():
        # Each radio button has its own /AS, but the whole group shares /V.
        chosen = on == state and (
            kind == "checkbox"
            or ref == w.xref
            or w.field_flags & pdf.PDF_BTN_FIELD_IS_RADIOS_IN_UNISON
        )
        appearance = on if chosen else "Off"
        expected[ref] = _decoded(appearance)
        if doc.xref_get_key(ref, "AS")[1] != expected[ref]:
            if _number(doc, ref, "F") & _LOCKED:
                raise ValueError("This form includes a locked button.")
            doc.xref_set_key(ref, "AS", "/" + appearance)
        if ref != owner and doc.xref_get_key(ref, "V")[0] != "null":
            doc.xref_set_key(ref, "V", "null")
    doc.xref_set_key(owner, "V", "/" + state)
    return _decoded(state), expected


def _entry(doc, w, kind, owner, siblings, value):
    if len(siblings) != 1:
        raise ValueError("This field has multiple linked appearances.")
    if value is None:
        raise ValueError("Enter a value for this field.")
    if not isinstance(value, str):
        raise TypeError("Field values must be strings.")
    if kind == "choice" and value not in w.choice_values:
        raise ValueError("Choose one of the listed options.")
    if kind == "text":
        if w.text_maxlen and len(value) > w.text_maxlen:
            raise ValueError(f"This field accepts at most {w.text_maxlen} characters.")
        if "\n" in value and not w.field_flags & pdf.PDF_TX_FIELD_IS_MULTILINE:
            raise ValueError("This field only allows one line.")
    if "\x00" in value:
        raise ValueError("Unsupported field value.")
    # Native setter preserves appearance properties. Disable keystroke and
    # validation actions supplied by the document.
    mu = pdf.mupdf
    if not mu.pdf_set_annot_field_value(
        mu.pdf_document_from_fz_document(doc), w._annot.this, value, 1
    ):
        raise ValueError("This PDF did not accept the new value.")
    if kind == "choice":
        doc.xref_set_key(owner, "I", f"[{w.choice_values.index(value)}]")
    mu.pdf_update_annot(w._annot.this)
    return value, {}


def fill_at(page, point, tool, value):
    """Return bytes, or None only for a flat-page tick outside any widget."""
    w = _find(page, point)
    if w is None:
        if tool == "Add tick":
            area = pdf.Rect(point.x - 6, point.y - 6, point.x + 6, point.y + 6)
            if any(area.intersects(other.rect) for other in page.widgets()):
                raise ValueError("Click inside a checkbox or away from form fields.")
            return None
        raise ValueError("Click an interactive field. Use Add tick for a flat form.")
    doc = page.parent
    kind = _kind(w)
    if locked(doc, w):
        raise ValueError("This form field is read only or locked.")
    if tool == "Add tick" and kind not in ("checkbox", "radio"):
        raise ValueError("Use Fill form on this field.")
    if kind == "unsupported":
        raise ValueError("This field type is not supported.")
    owner, siblings = _field_group(doc, w.xref)
    if kind in ("checkbox", "radio"):
        expected, states = _button(doc, w, kind, owner, siblings)
    else:
        expected, states = _entry(doc, w, kind, owner, siblings, value)

    # Retain xref numbers for verification. Do not rely on viewer regeneration.
    result = doc.tobytes(garbage=1, deflate=True)
    with pdf.open(stream=result, filetype="pdf") as check:
        if (
            _field_group(check, w.xref)[0] != owner
            or check.xref_get_key(owner, "V")[1] != expected
        ):
            raise ValueError("Could not verify the saved field value.")
        for ref, state in states.items():
            if check.xref_get_key(ref, "AS")[1] != state:
                raise ValueError("Could not verify the saved button state.")
        if not states:
            stream = _number(check, w.xref, "AP/N")
            if not stream or not check.xref_stream(stream):
                raise ValueError("Could not verify the saved field appearance.")
    return result
