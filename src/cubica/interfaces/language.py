"""The language the interfaces show, chosen once when the program starts.

Widgets and reports word their English texts with :func:`t`; the workbook receives
:func:`catalogue` as its ``translate`` function. English needs no catalogue.
"""

from __future__ import annotations

from cubica.domain.translation import ENGLISH_CATALOGUE, Catalogue

_current: Catalogue = ENGLISH_CATALOGUE


def use(catalogue: Catalogue) -> None:
    global _current
    _current = catalogue


def catalogue() -> Catalogue:
    return _current


def t(text: str) -> str:
    return _current(text)
