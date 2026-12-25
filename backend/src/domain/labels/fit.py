"""Text fitting (P-308, D43): wrap and shrink into a box, then cut, decided once for every renderer."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .metrics import text_width
from .model import LINE_HEIGHT

STEP = 0.25  # mm between the sizes tried
ELLIPSIS = "…"


@dataclass(frozen=True)
class Fitted:
    lines: tuple[str, ...]
    size: float
    cut: bool = False


def _sizes(size: float, min_size: float) -> list[float]:
    out = []
    s = size
    while s > min_size + 1e-9:
        out.append(round(s, 3))
        s -= STEP
    out.append(min_size)
    return out


def _words(text: str) -> list[str]:
    """Where a line may break: at spaces, but never beside the middle dot of "name · code"."""
    return re.split(r"(?<!·) (?!·)", " ".join(text.split())) if text.strip() else []


def _split_word(word: str, width: float, size: float, bold: bool) -> list[str]:
    """A word wider than the box, broken between characters."""
    parts: list[str] = []
    cur = ""
    for ch in word:
        if cur and text_width(cur + ch, size, bold) > width:
            parts.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        parts.append(cur)
    return parts


def wrap(text: str, width: float, size: float, bold: bool = False) -> list[str]:
    """Greedy word wrap; words too wide for a line are broken."""
    lines: list[str] = []
    cur = ""
    for word in _words(text):
        for piece in (
            _split_word(word, width, size, bold) if text_width(word, size, bold) > width else [word]
        ):
            trial = f"{cur} {piece}" if cur else piece
            if cur and text_width(trial, size, bold) > width:
                lines.append(cur)
                cur = piece
            else:
                cur = trial
    if cur:
        lines.append(cur)
    return lines


def balance(text: str, width: float, size: float, bold: bool = False) -> list[str]:
    """``wrap`` into as few lines, of lengths as even as possible: no lone last word."""
    best = lines = wrap(text, width, size, bold)
    while len(lines) == len(best) > 1:
        best = lines
        widest = max(text_width(line, size, bold) for line in lines)
        if any(text_width(word, size, bold) >= widest for word in _words(text)):
            break
        lines = wrap(text, widest - 1e-6, size, bold)
    return best


def truncate(text: str, width: float, size: float, bold: bool = False) -> str:
    """``text`` cut so that it and an ellipsis fit ``width``."""
    while text and text_width(text + ELLIPSIS, size, bold) > width:
        text = text[:-1].rstrip()
    return text + ELLIPSIS


def fit(
    text: str,
    width: float,
    size: float,
    min_size: float,
    max_lines: int,
    bold: bool = False,
    height: float | None = None,
) -> Fitted:
    """Fit ``text`` into a box, the one way for every label: the largest size from ``size`` down
    to ``min_size`` whose lines (at most ``max_lines``, evenly filled) fit it whole; else with
    words broken; else cut at ``min_size``. ``height`` defaults to ``max_lines`` at ``size``."""
    text = " ".join(text.split())
    if not text:
        return Fitted((), size)
    if height is None:
        height = max_lines * size * LINE_HEIGHT
    sizes = _sizes(size, min_size)
    for break_words in (False, True):
        for s in sizes:
            if not break_words and any(text_width(w, s, bold) > width for w in _words(text)):
                continue
            lines = balance(text, width, s, bold)
            if len(lines) <= max_lines and len(lines) * s * LINE_HEIGHT <= height + 1e-9:
                return Fitted(tuple(lines), s)
    max_lines = max(1, min(max_lines, int(height / (min_size * LINE_HEIGHT) + 1e-9)))
    lines = wrap(text, width, min_size, bold)
    kept = lines[:max_lines]
    rest = " ".join([kept[-1], *lines[max_lines:]])
    kept[-1] = truncate(rest, width, min_size, bold)
    return Fitted(tuple(kept), min_size, cut=True)
