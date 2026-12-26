# Design

## Context

See `proposal.md` - Why. `redact_text` (`src/devops_cli/security/sanitizer.py:1066`) applies `_SECRET_PATTERNS_DATA`, then `_mask_named_values` (`:782`) with `_NAMED_VALUE_RE` (`:465`), `_INNER_VALUE_RE` (`:525`) and `_NAMED_LIST_RE` (`:555`). A JSON key ends with the `key_quote` group of `_SEPARATOR` (`:436`), and a value in quote marks starts at the `open` group with the `mark` group of `_NAMED_VALUE_RE` (`:479`). The patterns accept a plain `"` with zero or one backslash, `_QUOTED_CHAR` (`:447`) reads an escaped character, and `_JSON_STRING_END` (`:417`) reads `"` as the end of an outer string. The reproduction with `uv run python` prints readable at depths 1 through 4, and the backslash count before `u0022` is 1, 2, 4 and 8 at depths 1 through 4.

## Goals / Non-Goals

**Goals:**

- Read a JSON key and its value in quote marks written as `\u0022` at depths zero through four.
- Keep every `\u0022` token and its backslashes, so the result is valid JSON and a second mask changes nothing.
- Keep the existing compiled patterns and their cost on a log without `u0022`.

**Non-Goals:**

- Ordinary backslash-quote documents at depths two and deeper; open issue #11776 and open pull request #11786 carry that work.
- Parsing and reserializing JSON text.
- A public signature, option or configuration change.

## Decisions

### Extend the escape-aware quote patterns with a unicode token

Define a module-level token for the escape, `\\{1,15}u0022`, beside the existing quote-mark patterns. Every pattern that reads a double quote mark of a JSON key or value gets a unicode branch beside the existing `double` branch. The branch covers the key quote of `_SEPARATOR`, the opening mark and closing backreference of `_NAMED_VALUE_RE`, the JSON string end of `_JSON_STRING_END`, the character check of `_QUOTED_CHAR`, the name-in-marks check of `_NO_NAME_IN_MARKS` (`:456`), and the same marks in `_INNER_VALUE_RE` and `_LIST_ITEM` (`:546`) where the named-value rules use them.

The unicode token is one quote mark. `_QUOTED_CHAR` must not consume `\u0022` as its generic `\u[^\r\n]` escape pair; the alternation that reads a character must exclude the whole token. The `open` group includes the full token, so the closing backreference matches the same token with the same backslashes. `_mask_named_value` replaces only the value between the opening and closing tokens, and the `(?!<masked-)` check after the opening token keeps a second call unchanged. A bare value under the key gets the token of `key_quote` through the existing `quote` value, so a number under such a key stays valid JSON.

### Keep two compiled rule sets with one presence guard

Compile the unicode-aware rule variants once at module import and leave the existing compiled patterns untouched. In `_mask_named_values`, test `"u0022" in text` and call a private `_mask_named_values_with_unicode_quotes` only for a text that matches; every other text runs the present `_NAMED_VALUE_RE` and `_NAMED_LIST_RE` objects with no new alternatives. The test for the substring is a single C-level scan. A log without `u0022` therefore does the same regex work as before, with one extra substring test, which keeps its mean time inside the 5 percent budget.

### Rejected alternatives

- **Parse each JSON candidate and reserialize it.** `redact_text` accepts free text and documents that a log cut inside a string; the requirement "A JSON document that a log cut inside a string" and the cases at `tests/security/test_secret_redaction.py:1308` and `:1678` show that a candidate is not always parseable JSON. `json.loads` fails on such text, and a reserialized document changes the escape form and whitespace, which breaks the exact output and idempotence that tests assert (for example `tests/security/test_secret_redaction.py:1537`).
- **Add the unicode alternatives to the existing patterns unconditionally.** Every call would test the added branches, including on the logs without `u0022` that the issue limits to 5 percent more time. It also changes the meaning of the `double` and `mark` groups that existing rules and tests depend on. The two rule sets and the `"u0022" in text` guard avoid both costs.
- **Replace each `\u0022` with `\"` before masking, then restore it.** The replacement changes the text that the rules see and the offsets that the replacements use; restoring the original escape form at the new offsets needs a mapping of every token. Keeping the token inside the patterns avoids the mapping and keeps the exact text.
- **Decode the string that holds the nested document and mask the decoded text.** That is the approach of open pull request #11786 for ordinary escaped quotes. It is a larger pass that parses and re-encodes JSON strings, and it does not trigger on a text whose quotes are all `\u0022`; the regex extension handles the new escape in the existing named-value rules.

## Risks / Trade-offs

- **[Backtracking on long backslash runs]** → The token caps the run at 15 backslashes, and the surrounding groups keep the existing atomic groups. The Hypothesis properties of `tests/security/test_redaction_properties.py` run over the changed rules.
- **[A `u0022` substring in ordinary text takes the larger path]** → Only text that contains the substring pays the unicode pattern cost; the issue limits the time of a log without the escape, and the guard is exact for the escape spelling.
- **[A false quote mark in non-JSON text changes a mask]** → The unicode token is accepted only where the rules already require a quote mark next to a credential key or separator. The scenarios and the existing property test cover masked idempotence.
- **[Depth five and deeper stay unmasked]** → The requirement stops at depth four, whose largest backslash run is 8; a depth five token has 16 backslashes and exceeds the existing 15-backslash convention (`src/devops_cli/security/sanitizer.py:322`). That limit is outside this change.

## Open Questions

None.
