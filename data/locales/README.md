# data/locales

One JSON file per language, named by its code (`es.json`). English needs none: it is the
language of the code.

| Key | Contents |
|---|---|
| `language`, `name` | Code and the language's own name, shown in the window's language menu. |
| `numbers` | Thousands and decimal separators for numbers inside texts. |
| `phrases` | Exact English text -> its wording (descriptions, headings, assumptions, criteria). |
| `patterns` | A regular expression over a whole English text and a template for texts that carry values (warnings, counts). Groups `n` and `num_*` are numbers, `raw_*` stay as drawn (layer names), any other group is looked up as a phrase. |

Texts joined by ` · ` or a line break are worded part by part. Patterns are tried in order, so
the general count pattern (`12 layers`) comes last.

A text the catalogue does not cover stays in English. `tests/unit/test_translation.py` checks
that every library description, parameter, contract decision, assumption and concept is
covered; `tests/interfaces/test_gui_language.py` opens the window in Spanish and checks every
text it shows. The plan inventory in the activity log stays in English: it is a technical
listing.
