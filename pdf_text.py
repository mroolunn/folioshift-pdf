"""Font-aware line placement, Unicode shaping and conservative export optimization."""

import re
from functools import lru_cache
from pathlib import Path

import pymupdf as pdf
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication, QTextLayout


def is_myanmar(text):
    return any(
        0x1000 <= ord(ch) <= 0x109F
        or 0xA9E0 <= ord(ch) <= 0xA9FF
        or 0xAA60 <= ord(ch) <= 0xAA7F
        for ch in text
    )


@lru_cache(maxsize=2)
def _register(path):
    # Explicit registration also makes the font available to headless Qt tests.
    if QFontDatabase.addApplicationFont(path) < 0:
        raise ValueError("Could not load the Myanmar Text font.")


def _shape(text, path):
    """Use Qt's text engine for cluster reordering, substitution and positioning."""
    if QGuiApplication.instance() is None:
        raise ValueError("Myanmar text requires the desktop text layout engine.")
    _register(path)
    font = QFont("Myanmar Text")
    font.setBold(Path(path).stem == "mmrtextb")
    font.setPixelSize(1000)
    font.setHintingPreference(QFont.PreferNoHinting)
    layout = QTextLayout(text, font)
    layout.beginLayout()
    line = layout.createLine()
    line.setLineWidth(1e8)
    layout.endLayout()
    glyphs = []
    for run in layout.glyphRuns(0, -1, QTextLayout.GlyphRunRetrievalFlag.RetrieveAll):
        if run.rawFont().familyName() != "Myanmar Text" or run.isRightToLeft():
            raise ValueError("The Myanmar Text font cannot display all of this line.")
        for gid, pos, index in zip(
            run.glyphIndexes(), run.positions(), run.stringIndexes()
        ):
            if not gid:
                raise ValueError("A required glyph is missing from Myanmar Text.")
            glyphs.append(
                (gid, pos.x() / 1000, (line.ascent() - pos.y()) / 1000, index)
            )
    if not glyphs or len(glyphs) > 65534 or any(ord(c) > 65535 for c in text):
        raise ValueError("This line cannot be shaped safely.")
    return line.naturalTextWidth() / 1000, glyphs


def _unicode_font(page, base, glyphs, value, width):
    """Map each positioned glyph back to its part of the original Unicode cluster.

    Myanmar marks can be drawn *before* their base character. A glyph ID can
    represent different character sequences in different clusters, so give each
    occurrence its own CID. Share the embedded TrueType program across lines.
    """
    doc = page.parent

    def obj(raw, stream=None):
        ref = doc.get_new_xref()
        doc.update_object(ref, raw)
        if stream is not None:
            doc.update_stream(ref, stream)
        return ref

    # String indexes from Qt are UTF-16 code-unit indexes. Only BMP lines enter
    # this path. A ligature may carry multiple characters on its final glyph.
    cmap = [
        "/CIDInit /ProcSet findresource begin",
        "12 dict begin",
        "begincmap",
        "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def",
        "/CMapName /Adobe-Identity-UCS def",
        "/CMapType 2 def",
        "1 begincodespacerange",
        "<0000> <ffff>",
        "endcodespacerange",
    ]
    gid_map = bytearray(b"\0\0")
    widths = []
    start = 0
    for j, (gid, x, _, cluster) in enumerate(glyphs):
        if j % 100 == 0:
            cmap.append(f"{min(100, len(glyphs) - j)} beginbfchar")
        if j + 1 < len(glyphs):
            _, next_x, _, index = glyphs[j + 1]
            end = start + 1 if index == cluster else index
        else:
            next_x, end = width, len(value)
        if end <= start or cluster > start:
            raise ValueError("This Myanmar cluster cannot be represented safely.")
        chars = value[start:end].encode("utf-16-be").hex()
        cmap.append(f"<{j + 1:04x}> <{chars}>")
        if j % 100 == 99 or j == len(glyphs) - 1:
            cmap.append("endbfchar")
        gid_map.extend(gid.to_bytes(2, "big"))
        widths.append(f"{max(0, next_x - x) * 1000:.3f}")
        start = end
    cmap.extend(
        ("endcmap", "CMapName currentdict /CMap defineresource pop", "end", "end", "")
    )
    mapping = obj("<<>>", "\n".join(cmap).encode())
    glyph_map = obj("<<>>", bytes(gid_map))
    parent = next(f[0] for f in page.get_fonts() if f[4] == base)
    child = int(doc.xref_get_key(parent, "DescendantFonts")[1][1:].split()[0])
    cid = obj(doc.xref_object(child))
    doc.xref_set_key(cid, "CIDToGIDMap", f"{glyph_map} 0 R")
    doc.xref_set_key(cid, "W", "[1 [" + " ".join(widths) + "]]")
    face = obj(doc.xref_object(parent))
    doc.xref_set_key(face, "DescendantFonts", f"[{cid} 0 R]")
    doc.xref_set_key(face, "ToUnicode", f"{mapping} 0 R")
    name = f"FolioShiftRun{face}"
    while any(f[4] == name for f in page.get_fonts()):
        name += "X"
    # The resource and Font dictionaries may independently be indirect.
    ref, key = page.xref, ""
    for part in ("Resources", "Font"):
        key += part
        kind, raw = doc.xref_get_key(ref, key)
        if kind == "xref":
            ref, key = int(raw.split()[0]), ""
        elif kind == "dict":
            key += "/"
        else:
            raise ValueError("Could not attach the shaped font to this page.")
    doc.xref_set_key(ref, key + name, f"{face} 0 R")
    return name


def _fix_unicode_map(doc, font):
    # Some Windows fonts lead to unpadded five-digit destinations in the
    # generated ToUnicode map. PDF expects UTF-16BE, including surrogate pairs.
    kind, value = doc.xref_get_key(font, "ToUnicode")
    if kind != "xref":
        return
    mapping = int(value.split()[0])
    raw = doc.xref_stream(mapping)

    def encode(m):
        code = int(m[1], 16)
        if not 0x10000 <= code <= 0x10FFFF:
            return m[0]
        return b"<" + chr(code).encode("utf-16-be").hex().encode() + b">"

    clean = re.sub(rb"<([0-9A-Fa-f]{5,6})>(?=\s*$)", encode, raw, flags=re.M)
    if clean != raw:
        dest = doc.get_new_xref()
        doc.update_object(dest, "<<>>")
        doc.update_stream(dest, clean)
        doc.xref_set_key(font, "ToUnicode", f"{dest} 0 R")


class TextLine:
    """Measure and write using the same glyphs, size and optional horizontal scale."""

    def __init__(self, value, path):
        self.value = value
        self.path = path
        self.glyphs = None
        if "\n" in value or "\r" in value:
            raise ValueError("Enter one line of text at a time.")
        if any(0x590 <= ord(c) < 0x1000 for c in value):
            raise ValueError("This script is not supported by the text editor.")
        font = pdf.Font(fontfile=path)
        if any(not font.has_glyph(ord(c)) for c in value):
            raise ValueError("This font lacks a character. Choose another font.")
        if is_myanmar(value):
            self.width, self.glyphs = _shape(value, path)
        else:
            self.width = font.text_length(value, fontsize=1)

    def _name(self, page):
        # An exported subset cannot be reused for arbitrary new glyphs.
        base = "FolioShift" + Path(self.path).stem
        fonts = {item[4]: item for item in page.get_fonts()}
        name = base
        count = 0
        while name in fonts:
            xref, _, _, fullname = fonts[name][:4]
            if (
                "+" not in fullname
                and page.parent.xref_get_key(xref, "FolioShiftFont")[1] == "true"
                and page.parent.extract_font(xref)[3] == Path(self.path).read_bytes()
            ):
                return name
            count += 1
            name = base + str(count)
        xref = page.insert_font(fontname=name, fontfile=self.path)
        _fix_unicode_map(page.parent, xref)
        page.parent.xref_set_key(xref, "FolioShiftFont", "true")
        return name

    def insert(self, page, pt, size, color, rotate=0, stretch=1, overlay=True):
        name = self._name(page)
        if self.glyphs is None:
            page.insert_text(
                pt,
                self.value,
                fontsize=size,
                fontname=name,
                fontfile=self.path,
                color=color,
                rotate=rotate,
                overlay=overlay,
                morph=(pt, pdf.Matrix(stretch, 1)) if stretch != 1 else None,
            )
            return
        name = _unicode_font(page, name, self.glyphs, self.value, self.width)
        origin = pt * ~page.transformation_matrix
        matrix = pdf.Matrix(stretch, 1).prerotate(rotate)
        commands = [
            "q",
            "BT",
            f"/{name} {size:.6f} Tf",
            "{:.6f} {:.6f} {:.6f} rg".format(*color),
        ]
        linear = " ".join(f"{c:.6f}" for c in tuple(matrix)[:4])
        for cid, (_, x, y, _) in enumerate(self.glyphs, 1):
            pos = origin + pdf.Point(x * size, y * size) * matrix
            commands.append(f"{linear} {pos.x:.5f} {pos.y:.5f} Tm <{cid:04x}> Tj")
        commands.extend(("ET", "Q"))
        shape = page.new_shape()
        shape.text_cont = "\n" + "\n".join(commands) + "\n"
        shape.commit(overlay=overlay)


def optimized_copy(data):
    """Subset only newly added fonts. Keep the original bytes on any ambiguity."""
    if b"/FolioShiftFont" not in data:
        return data
    try:
        with pdf.open(stream=data, filetype="pdf") as doc:
            if (
                doc.is_encrypted
                or doc.metadata.get("encryption")
                or doc.get_sigflags() > 0
            ):
                return data
            # A form may need its full variable-text font after export.
            if doc.xref_get_key(doc.pdf_catalog(), "AcroForm/DR/Font")[0] != "null":
                return data
            edited = set()
            for page in doc:
                for xref, ext, _, name, *_ in page.get_fonts(full=True):
                    if ext not in ("ttf", "otf", "cff"):
                        continue
                    if doc.xref_get_key(xref, "FolioShiftFont")[1] != "true":
                        # MuPDF's optimizer is document-wide. Do not change
                        # embedded typefaces supplied by the document author.
                        return data
                    if "+" not in name:
                        edited.add(page.number)
            if not edited:
                return data
            doc.subset_fonts()
            candidate = doc.tobytes(garbage=3, deflate=True)
        if len(candidate) >= len(data):
            return data
        with (
            pdf.open(stream=data, filetype="pdf") as old,
            pdf.open(stream=candidate, filetype="pdf") as new,
        ):
            for i in edited:
                before, after = old[i], new[i]
                scale = min(1, 1200 / max(before.rect.width, before.rect.height))
                m = pdf.Matrix(scale, scale)
                if (
                    before.get_text() != after.get_text()
                    or before.get_pixmap(matrix=m).samples
                    != after.get_pixmap(matrix=m).samples
                ):
                    return data
        return candidate
    except (RuntimeError, ValueError, TypeError, OverflowError, pdf.mupdf.FzErrorBase):
        # Optimization must never prevent a normal Save a copy.
        return data
