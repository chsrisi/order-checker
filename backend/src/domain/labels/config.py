"""The versioned label configuration (P-305): ``templates.json`` and ``stocks.json`` beside this
module, read-only on the server. Checked as a whole when loaded; a broken file stops the
labels, never the server."""

from __future__ import annotations

import functools
from dataclasses import dataclass
from pathlib import Path

from .model import LabelKind, LabelType, LabelLayout, LabelStock, LabelStocks, LabelTemplates

HERE = Path(__file__).parent


@dataclass(frozen=True)
class LabelConfig:
    types: dict[str, LabelType]
    layouts: dict[str, LabelLayout]
    stocks: dict[str, LabelStock]

    def layout(self, layout_id: str) -> LabelLayout:
        try:
            return self.layouts[layout_id]
        except KeyError:
            raise ValueError(f"unknown layout {layout_id}") from None

    def stock(self, stock_id: str) -> LabelStock:
        try:
            return self.stocks[stock_id]
        except KeyError:
            raise ValueError(f"unknown stock {stock_id}") from None

    def type(self, kind: LabelKind) -> LabelType:
        return self.types[kind]


def check(templates: LabelTemplates, stocks: LabelStocks) -> LabelConfig:
    """Cross-check the two files; raises ``ValueError``."""
    stock_map: dict[str, LabelStock] = {}
    for stock in stocks.stocks:
        if stock.id in stock_map:
            raise ValueError(f"stock {stock.id} twice")
        stock_map[stock.id] = stock
    types: dict[str, LabelType] = {}
    for t in templates.types:
        if t.kind in types:
            raise ValueError(f"label type {t.kind} twice")
        types[t.kind] = t
    missing = {"item", "carton", "location"} - set(types)
    if missing:
        raise ValueError(f"label type(s) missing: {', '.join(sorted(missing))}")
    layouts: dict[str, LabelLayout] = {}
    for layout in templates.layouts:
        if layout.id in layouts:
            raise ValueError(f"layout {layout.id} twice")
        if layout.stock not in stock_map:
            raise ValueError(f"layout {layout.id}: unknown stock {layout.stock}")
        layout.check(stock_map[layout.stock])
        layouts[layout.id] = layout
    return LabelConfig(types, layouts, stock_map)


def load(directory: Path = HERE) -> LabelConfig:
    templates = LabelTemplates.model_validate_json(
        (directory / "templates.json").read_text(encoding="utf-8")
    )
    stocks = LabelStocks.model_validate_json(
        (directory / "stocks.json").read_text(encoding="utf-8")
    )
    return check(templates, stocks)


@functools.cache
def current() -> LabelConfig:
    """The shipped configuration, loaded once."""
    return load()
