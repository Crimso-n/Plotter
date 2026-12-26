"""Text as handwriting: letters of single lines, each a little different, laid out on pages."""
import math
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from .lines import Lines
from .picture import ASSETS

MARGIN = 15
SIZE, GAP = (3, 15), (1.4, 3)
# letters the fonts lack, built from a base letter: caron, acute, and the two barred d's
BUILT = {"č": "c^", "š": "s^", "ž": "z^", "ć": "c'", "đ": "d-", "Č": "C^", "Š": "S^", "Ž": "Z^", "Ć": "C'", "Đ": "D="}
SAME = {"„": '"', "“": '"', "”": '"', "‚": ",", "‘": "'", "’": "'", "•": "-", "−": "-", "\u2011": "-"}


@dataclass(frozen=True)
class Hand:
    font: str = "print"         # or "cursive"
    size: float = 6             # height of a capital letter, mm
    mess: float = .5            # 0 = every letter the same, 1 = untidy
    gap: float = 2              # line spacing, times the size
    seed: int = 1               # another number gives another page in the same hand


@lru_cache
def _font(name):
    """Letters as (advance, [strokes]), in units of the font."""
    font = {}
    for row in (ASSETS / "hand" / f"{name}.txt").read_text("utf-8").split("\n"):
        if row:
            advance, strokes = row[1:].split(":")
            font[row[0]] = float(advance), [np.array(s.split(" "), float).reshape(-1, 2) for s in strokes.split("|") if s]
    return font


def _height(strokes):
    return max(s[:, 1].max() for s in strokes)


@lru_cache(maxsize=None)
def _letter(name, ch):
    """(advance, strokes) for a character; its base letter or "?" if there is none, None for what is not written at all."""
    font = _font(name)
    if ch in font:
        return font[ch]
    if ch in BUILT:
        base, mark = BUILT[ch]
        advance, strokes = font[base]
        u, top, every = _height(font["H"][1]), _height(strokes), np.concatenate(strokes)
        x = every[every[:, 1] > top * .6, 0]
        lo, hi = x.min(), x.max()
        mid = (lo + hi) / 2
        extra = {"^": [[mid - .13 * u, top + .3 * u], [mid, top + .12 * u], [mid + .13 * u, top + .3 * u]],
                 "'": [[mid - .02 * u, top + .12 * u], [mid + .14 * u, top + .32 * u]],
                 "-": [[hi - .22 * u, top * .8], [hi + .14 * u, top * .8]],
                 "=": [[lo - .1 * u, .5 * u], [lo + .3 * u, .5 * u]]}[mark]
        return advance, strokes + [np.array(extra)]
    if ch in SAME:
        return font[SAME[ch]]
    if unicodedata.category(ch)[0] in "MC" and unicodedata.category(ch) not in ("Co", "Cn"):
        return None                                         # accents on their own, joiners, control characters
    return font.get(unicodedata.normalize("NFD", ch)[0]) or font["?"]


@lru_cache(maxsize=4096)
def _drawn(name, ch, k):
    """Points of a letter at most .4 mm apart at k mm per unit, and where each stroke starts."""
    strokes = []
    for s in _letter(name, ch)[1]:
        p = [s[:1]]
        for a, b in zip(s, s[1:]):
            n = max(1, math.ceil(math.hypot(*(b - a)) * k / .4))
            p.append(a + (b - a) * np.arange(1, n + 1)[:, None] / n)
        strokes.append(np.concatenate(p))
    return Lines.of(strokes)


def _random(s):
    """Evenly spread numbers from 0 to 1, always the same ones for the same seed (mulberry32, as in the web page)."""
    full = 0xFFFFFFFF
    s &= full

    def number():
        nonlocal s
        s = (s + 0x6D2B79F5) & full
        t = ((s ^ s >> 15) * (1 | s)) & full
        t = (t + ((t ^ t >> 7) * (61 | t) & full)) & full ^ t
        return (t ^ t >> 14) / 4294967296
    return number


def write(text, hand, sheet, check=lambda: None):
    """The text as pages of Lines, in the order a person writes. "# " starts a heading; "1. " and "- " start list items."""
    name, m, size = hand.font, hand.mess, hand.size
    room, unit, spare = sheet.w - 2 * MARGIN, _height(_font(name)["H"][1]), _font(name)[" "][0]
    number = _random(hand.seed * 7919 + 1)
    pages, page, y, row = [], [], MARGIN, 0

    def some():
        return number() + number() - 1                      # -1 to 1, mostly near 0

    def width(word, k):
        return sum(g[0] * k for g in (_letter(name, c) for c in word) if g)

    def pieces(word, k, most):
        """A word too long for a line, such as a web address, in parts that fit."""
        part = ""
        for c in word:
            if part and width(part + c, k) > most:
                yield part
                part = ""
            part += c
        yield part

    def put(words, k, x):
        """Write one line of words at height y. Returns where it ends."""
        tilt, phase, wave = math.tan(some() * .6 * m * math.pi / 180), number() * 6.3, room * (.6 + number() * .8)
        x += some() * .6 * m
        for i, word in enumerate(words):
            if i:
                x += spare * k * (1 + some() * .25 * m)
            for c in word:
                g = _letter(name, c)
                if not g:
                    continue
                wide, tall, turn = 1 + some() * .06 * m, 1 + some() * .07 * m, some() * 3 * m * math.pi / 180
                lean, lift, p1, p2 = some() * .07 * m, some() * .05 * size * m, number() * 6.3, number() * 6.3
                if g[1]:
                    shape = _drawn(name, c, k)
                    u, v = shape.points.T
                    a, b = (u * wide + v * lean) * k, v * tall * k
                    px, py = a * math.cos(turn) - b * math.sin(turn), a * math.sin(turn) + b * math.cos(turn)
                    at, shake = x + px, .03 * size * m
                    base = y + lift + (at - MARGIN) * tilt + .08 * size * m * np.sin((at - MARGIN) / wave * 6.3 + phase)
                    out = np.stack((at + shake * np.sin(py / size * 4 + p1), base - py + shake * np.sin(px / size * 4 + p2)), axis=1)
                    page.extend(out[s:e] for s, e in zip(shape.starts[:-1], shape.starts[1:]))
                x += g[0] * k * (1 + some() * .05 * m)
        return x

    def flush(line, k, x, head, first, step):
        nonlocal y, page, row
        check()
        if y + step > sheet.h - MARGIN + size * .3 and (page or y > MARGIN):
            pages.append(Lines.of(page))
            page, y = [], MARGIN
        y += step * (1.15 if first and head else 1)
        end = put(line, k, x)
        if head:                                            # a heading is underlined
            n = max(2, math.ceil((end - MARGIN) / 2))
            page.append(np.array([[MARGIN + (end - MARGIN) * j / n, y + size * 1.5 * .28 + math.sin(j * .9 + row) * .25 * m + some() * .12 * m] for j in range(n + 1)]))
        row += 1

    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ").replace("…", "...")
    for par in text.split("\n"):
        t = re.sub(r"^#\s+", "", par)
        head = t != par
        k, step = size * (1.5 if head else 1) / unit, size * hand.gap * (1.45 if head else 1)
        if not t.strip():
            y += step * .6
            continue
        item = re.match(r"([0-9]+\.|-)\s+", t)
        hang = width(item[0], k) + spare * k * .3 if item else 0
        line, used, first = [], 0, True
        for word in filter(None, t.split(" ")):
            for part in pieces(word, k, room - hang) if width(word, k) > room - hang else (word,):
                w = width(part, k)
                if line and used + spare * k + w > room - (0 if first else hang):
                    flush(line, k, MARGIN + (0 if first else hang), head, first, step)
                    line, used, first = [], 0, False
                used += (spare * k if line else 0) + w
                line.append(part)
        if line:
            flush(line, k, MARGIN + (0 if first else hang), head, first, step)
        if head:
            y += step * .25
    if page or not pages:
        pages.append(Lines.of(page))
    return pages
