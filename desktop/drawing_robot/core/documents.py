"""Reading notes from Word and text files, as plain text with "# " headings and "1. " and "- " lists."""
import io
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SKIP = {W + "txbxContent", W + "moveFrom", "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"}
LARGEST = 60_000_000


class DocumentError(Exception):
    """Says in plain words why a file cannot be used."""


def open_text(path):
    path = Path(path)
    name = path.name
    text = _text(path, name)
    if not text.strip():
        raise DocumentError(f"There’s no text in {name}.")
    return text


def _text(path, name):
    try:
        with open(path, "rb") as f:
            data = f.read(LARGEST)
    except FileNotFoundError:
        raise DocumentError(f"Can’t find {name}. It may have been moved or deleted.") from None
    except OSError:
        raise DocumentError(f"Can’t read {name}. Check that no other program has it open and that you may open it.") from None
    if path.suffix.lower() == ".docx":
        try:
            return docx_text(data)
        except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, ValueError, EOFError, NotImplementedError, RuntimeError):
            raise DocumentError(f"{name} isn’t a Word file this program can read. Open it in Word, save it again as .docx and try once more.") from None
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise DocumentError(f"{name} is an older Word file. Open it in Word, save it as .docx and open that.")
    if data.startswith(b"%PDF"):
        raise DocumentError(f"{name} is a PDF. Copy its text and paste it here instead.")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16", "replace")
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = data.decode("cp1250", "replace")         # how older Windows programs here save č, š and ž
    if text.count("\0") + text.count("\ufffd") > len(text) * .02:
        raise DocumentError(f"{name} isn’t text. Open a Word file (.docx) or a text file (.txt).")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def docx_text(data):
    """The text of a .docx file, given as bytes."""
    parts = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for part in ("document", "styles", "numbering"):
            try:
                info = z.getinfo(f"word/{part}.xml")
            except KeyError:
                if part == "document":
                    raise
                continue
            if info.file_size > LARGEST:
                raise ValueError("too big")
            parts[part] = ElementTree.fromstring(z.read(info))

    def val(el, *path):
        for tag in path:
            el = el.find(W + tag) if el is not None else None
        return el.get(W + "val") if el is not None else None

    heads = set()
    for s in parts["styles"].iter(W + "style") if "styles" in parts else ():
        key = s.get(W + "styleId") or ""
        if re.match("heading|naslov|title", (val(s, "name") or ""), re.I) or re.match("heading|naslov|title", key, re.I):
            heads.add(key)
    kind, list_of, count = {}, {}, {}
    if "numbering" in parts:
        for a in parts["numbering"].iter(W + "abstractNum"):
            for level in a.iter(W + "lvl"):
                kind[a.get(W + "abstractNumId"), level.get(W + "ilvl")] = val(level, "numFmt")
        for n in parts["numbering"].iter(W + "num"):
            list_of[n.get(W + "numId")] = val(n, "abstractNumId")

    def words(el):
        """The text of one paragraph; paragraphs of a text box inside it come out on their own."""
        for e in el:
            if e.tag in SKIP:
                continue
            if e.tag == W + "t":
                yield e.text or ""
            elif e.tag == W + "tab":
                yield "    "
            elif e.tag in (W + "br", W + "cr"):
                yield "\n"
            elif e.tag == W + "noBreakHyphen":
                yield "-"
            elif e.tag != W + "pPr":
                yield from words(e)

    def paragraphs(el):
        for e in el:
            if e.tag == W + "p":
                yield e
            if e.tag != "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback":
                yield from paragraphs(e)

    out = []
    for p in paragraphs(parts["document"]):
        text, first = "".join(words(p)), ""
        style, num, level = val(p, "pPr", "pStyle"), val(p, "pPr", "numPr", "numId"), val(p, "pPr", "numPr", "ilvl") or "0"
        if text.strip() and num and num != "0":
            if kind.get((list_of.get(num), level), "bullet") == "bullet":
                first = "- "
            else:
                count[num, level] = count.get((num, level), 0) + 1
                for key in [k for k in count if k[0] == num and k[1] > level]:
                    del count[key]
                first = f"{count[num, level]}. "
        out.append(("# " if style in heads and text.strip() else "") + first + text)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
