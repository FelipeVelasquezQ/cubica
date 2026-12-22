"""Wording of CUBICA's English texts in another language, from a catalogue of data.

A catalogue holds exact phrases and patterns. A pattern is a regular expression over a whole
English text with named groups, and a template that receives them; it covers texts that carry
values, such as ``"29 line items"`` or a warning that names a layer. Group names say how a value
is worded: ``n`` and ``num_*`` are numbers, ``raw_*`` stay as they are (layer names, marks), and
any other group is looked up as a phrase. Texts joined by " · " or a line break are worded part by
part. A text the catalogue does not cover stays in English.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from string import Formatter

ENGLISH = "en"


@dataclass(frozen=True)
class Catalogue:
    language: str
    name: str
    thousands: str = ","
    decimal: str = "."
    phrases: dict[str, str] = field(default_factory=dict)
    patterns: tuple[tuple[re.Pattern[str], str], ...] = ()

    def __call__(self, text: str) -> str:
        return self.word(text)

    def word(self, text: str) -> str:
        core = text.strip()
        if core != text:  # log lines carry their indentation and line breaks
            start = text.index(core) if core else len(text)
            return text[:start] + self.word(core) + text[start + len(core) :]
        worded = self._whole(text)
        if worded is not None:
            return worded
        # labels join separate facts: "12 layers · 4 to confirm", "6 layers drawn\n12 layers read"
        for separator in ("\n", " · "):
            if separator in text:
                return separator.join(self.word(part) for part in text.split(separator))
        # warnings of a take-off start with the plan they come from: "plan.dxf: ..."
        plan, sep, rest = text.partition(": ")
        if sep:
            worded = self._whole(rest)
            if worded is not None:
                return plan + sep + worded
        return text

    def covers(self, text: str) -> bool:
        return self.word(text) != text or self.phrases.get(text) == text

    def _whole(self, text: str) -> str | None:
        if text in self.phrases:
            return self.phrases[text]
        for pattern, template in self.patterns:
            match = pattern.fullmatch(text)
            if match:
                return template.format(
                    **{key: self._group(key, value) for key, value in match.groupdict().items()}
                )
        return None

    def number(self, text: str) -> str:
        """'1,234.5' -> the catalogue's separators."""
        return text.replace(",", "\0").replace(".", self.decimal).replace("\0", self.thousands)

    def _group(self, key: str, value: str | None) -> str:
        if value is None:
            return ""
        if key == "n" or key.startswith("num_"):
            return self.number(value)
        if key.startswith("raw_"):
            return value
        worded = self.word(value)
        if worded == value and value[:1].islower():  # a name lowered to sit inside a sentence
            capital = self.word(value[:1].upper() + value[1:])
            worded = capital[:1].lower() + capital[1:]
        return worded


ENGLISH_CATALOGUE = Catalogue(ENGLISH, "English")


def catalogue_from_data(data: dict) -> Catalogue:
    """Build a catalogue from its JSON form (see ``data/locales``)."""
    numbers = data.get("numbers", {})
    return Catalogue(
        language=data["language"],
        name=data["name"],
        thousands=numbers.get("thousands", ","),
        decimal=numbers.get("decimal", "."),
        phrases=dict(data.get("phrases", {})),
        patterns=tuple(_pattern(entry) for entry in data.get("patterns", [])),
    )


def _pattern(entry: dict) -> tuple[re.Pattern[str], str]:
    """A pattern entry, refused here when it could only fail later, while a text is worded."""
    try:
        pattern = re.compile(entry["match"])
    except re.error as exc:
        raise ValueError(f"pattern '{entry['match']}' is not a valid expression: {exc}") from exc
    fields = {name for _text, name, _spec, _conv in Formatter().parse(entry["text"]) if name}
    unknown = fields - set(pattern.groupindex)
    if unknown:
        raise ValueError(
            f"pattern '{entry['match']}': its text names groups it does not have: "
            + ", ".join(sorted(unknown))
        )
    return pattern, entry["text"]
