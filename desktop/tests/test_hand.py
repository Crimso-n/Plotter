import io
import time
import zipfile

import numpy as np
import pytest
from conftest import fixture, lines

from drawing_robot.core.documents import DocumentError, docx_text, open_text
from drawing_robot.core.hand import Hand, write
from drawing_robot.core.sheet import Sheet

TEXT = "Dober dan, Žan! Čez cesto teče šest ježev, ćevapčiči in Đuro.\n"


@pytest.mark.parametrize("i", range(8))
def test_pages_equal_the_page(i):
    e = fixture("hand")[i]
    # the web page leaves out tabs and "…"; here a tab is a space and "…" three dots, so put in something neither of them writes
    text = e["text"].replace("\t", "").replace("…", "\u200d")
    got = write(text, Hand(**e["o"]), Sheet())
    assert len(got) == len(e["pages"])
    for a, b in zip(got, e["pages"]):
        b = lines(b)
        assert [len(l) for l in a] == [len(l) for l in b]
        assert max(np.abs(p - q).max() for p, q in zip(a, b)) < .0011


def test_same_seed_same_page_new_seed_new_page():
    a, b, c = (write(TEXT, Hand(seed=s), Sheet())[0] for s in (3, 3, 4))
    assert np.array_equal(a.points, b.points) and not np.array_equal(a.points[:50], c.points[:50])
    neat = [write(TEXT, Hand(seed=s, mess=0), Sheet())[0].points for s in (3, 4)]
    assert np.array_equal(*neat)


@pytest.mark.parametrize("sheet", [Sheet(), Sheet("A6", True), Sheet("A5")])
@pytest.mark.parametrize("font", ["print", "cursive"])
def test_nothing_leaves_the_paper(sheet, font):
    text = "# " + "Naslov " * 8 + "\n" + TEXT * 12 + "https://example.com/" + "very_long_address/" * 12 + "\n- " + "W" * 90 + "\n1. konec"
    pages = write(text, Hand(font, 15, 1, 3, 2), sheet)
    assert len(pages) > 1
    for p in pages:
        assert len(p) and (p.points > 0).all() and (p.points < [sheet.w, sheet.h]).all()


def test_odd_characters():
    n = lambda s: sum(len(p) for p in write(s, Hand(mess=0), Sheet()))
    assert n("") == 0 and n("  \n\n \t ") == 0 and len(write("", Hand(), Sheet())) == 1
    assert n("a😀b") == n("a?b") and n("👩‍🚀") == n("??") and n("漢") == n("?")
    assert n("…") == n("...") and n("a\tb") == n("a b") and n("\x07a\ufeff") == n("a")
    assert n("c\u030ces\u030cnja") == n("češnja") and n("ł") > 0          # letters stored as base and accent


def test_quick_enough():
    t = time.perf_counter()
    write(TEXT * 40, Hand(size=4), Sheet())
    assert time.perf_counter() - t < 1


W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'


def word(body, styles=None, numbering=None):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("word/document.xml", f'<?xml version="1.0" encoding="UTF-8"?><w:document {W}><w:body>{body}</w:body></w:document>')
        if styles:
            z.writestr("word/styles.xml", f"<w:styles {W}>{styles}</w:styles>")
        if numbering:
            z.writestr("word/numbering.xml", f"<w:numbering {W}>{numbering}</w:numbering>")
    return b.getvalue()


def par(text, style=None, num=None, level=0):
    p = (f'<w:pStyle w:val="{style}"/>' if style else "") + (f'<w:numPr><w:ilvl w:val="{level}"/><w:numId w:val="{num}"/></w:numPr>' if num else "")
    return f"<w:p><w:pPr>{p}</w:pPr><w:r><w:t>{text}</w:t></w:r></w:p>"


STYLES = '<w:style w:styleId="H1"><w:name w:val="heading 1"/></w:style><w:style w:styleId="N"><w:name w:val="Normal"/></w:style>'
LEVELS = '<w:abstractNum w:abstractNumId="{}"><w:lvl w:ilvl="0"><w:numFmt w:val="{}"/></w:lvl><w:lvl w:ilvl="1"><w:numFmt w:val="lowerLetter"/></w:lvl></w:abstractNum>'
NUMBERS = LEVELS.format(5, "decimal") + LEVELS.format(6, "bullet") + '<w:num w:numId="1"><w:abstractNumId w:val="5"/></w:num><w:num w:numId="2"><w:abstractNumId w:val="6"/></w:num>'


def test_word_file(tmp_path):
    body = (par("Laboratorij: č š ž", "H1") + par("Prvi", num=1) + par("Drugi", "N", num=1) + par("notri", num=1, level=1) + par("Tretji", num=1)
            + par("notri", num=1, level=1) + par("pika", num=2) + par("") + par("") + par("") + par("")
            + "<w:p><w:r><w:t>a</w:t><w:tab/><w:t>b</w:t><w:br/><w:t>c</w:t></w:r><w:del><w:r><w:delText>gone</w:delText></w:r></w:del></w:p>"
            + "<w:p><w:r><w:t>pred</w:t></w:r><w:r><mc:AlternateContent><mc:Choice><w:txbxContent>" + par("okvir") + "</w:txbxContent></mc:Choice><mc:Fallback>"
            + par("okvir") + "</mc:Fallback></mc:AlternateContent></w:r></w:p>")
    want = "# Laboratorij: č š ž\n1. Prvi\n2. Drugi\n1. notri\n3. Tretji\n1. notri\n- pika\n\na    b\nc\npred\nokvir"
    f = tmp_path / "Zapiski č.docx"
    f.write_bytes(word(body, STYLES, NUMBERS))
    assert docx_text(f.read_bytes()) == want == open_text(f)
    assert docx_text(word(par("samo besedilo"))) == "samo besedilo"


@pytest.mark.parametrize("name,data,say", [
    ("a.docx", b"not a zip", "isn’t a Word file"), ("a.docx", word("")[:200], "isn’t a Word file"),
    ("a.doc", b"\xd0\xcf\x11\xe0", "older Word"), ("a.txt", b"\x00\x01\x02\x00" * 50, "isn’t text"), ("a.pdf", b"%PDF-1.7 ...", "PDF"), ("a.txt", b" \r\n", "no text in a.txt")])
def test_files_that_are_no_text(tmp_path, name, data, say):
    f = tmp_path / name
    f.write_bytes(data)
    with pytest.raises(DocumentError, match=say):
        open_text(f)
    with pytest.raises(DocumentError, match="find"):
        open_text(tmp_path / "gone.txt")


@pytest.mark.parametrize("code", ["utf-8", "utf-8-sig", "cp1250", "utf-16"])
def test_text_files_from_anywhere(tmp_path, code):
    f = tmp_path / "a.txt"
    f.write_bytes("Črta š\r\nžaga".encode(code))
    assert open_text(f) == "Črta š\nžaga"
