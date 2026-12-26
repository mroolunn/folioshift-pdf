"""Keep FolioShift's single-span markup attached to the same line."""

import pymupdf as pdf

_SUBJECTS = {
    pdf.PDF_ANNOT_HIGHLIGHT: "PDF Editor highlight",
    pdf.PDF_ANNOT_UNDERLINE: "FolioShift Underline",
    pdf.PDF_ANNOT_STRIKE_OUT: "FolioShift Strikeout",
}


def linked(page, spans):
    for annot in page.annots(types=list(_SUBJECTS)):
        if annot.info.get("subject") != _SUBJECTS[annot.type[0]]:
            continue
        vertices = annot.vertices
        if not vertices or len(vertices) != 4:
            continue
        rect = pdf.Rect(*vertices[0], *vertices[3])
        for index, span in enumerate(spans):
            if max(abs(a - b) for a, b in zip(rect, span["bbox"])) <= 1.2:
                yield annot, rect, index
                break


def add(page, kind, rect):
    create = {
        pdf.PDF_ANNOT_HIGHLIGHT: page.add_highlight_annot,
        pdf.PDF_ANNOT_UNDERLINE: page.add_underline_annot,
        pdf.PDF_ANNOT_STRIKE_OUT: page.add_strikeout_annot,
    }
    annot = create[kind](rect)
    annot.set_info(subject=_SUBJECTS[kind])
    annot.update()


def _array(values):
    return "[" + " ".join(f"{v:.6f}" for v in values) + "]"


def move_rect(page, xref, old, new):
    """Move an appearance without touching its form value, actions or metadata."""
    doc = page.parent
    to_pdf = ~page.transformation_matrix
    old_pdf, new_pdf = old * to_pdf, new * to_pdf
    raw = doc.xref_get_key(xref, "Rect")[1]
    bounds = pdf.Rect([float(v) for v in raw[1:-1].split()])
    doc.xref_set_key(xref, "Rect", _array(bounds + (new_pdf - old_pdf)))


def retarget(page, spans, destinations):
    """Pass None as a destination to remove the markup with its text."""
    for annot, rect, index in list(linked(page, spans)):
        if annot.flags & (
            pdf.PDF_ANNOT_IS_LOCKED
            | pdf.PDF_ANNOT_IS_READ_ONLY
            | pdf.PDF_ANNOT_IS_LOCKED_CONTENTS
        ):
            raise ValueError("A mark on this selection is locked.")
        dest = destinations[index]
        if dest is None:
            page.delete_annot(annot)
            continue
        move_rect(page, annot.xref, rect, dest)
        quad = [
            pt * ~page.transformation_matrix
            for pt in (dest.tl, dest.tr, dest.bl, dest.br)
        ]
        page.parent.xref_set_key(
            annot.xref, "QuadPoints", _array(v for pt in quad for v in pt)
        )
