# Proposal: #11796

## Why

`redact_text` in `src/devops_cli/security/sanitizer.py` reads the key of a JSON document inside a string when the quote marks of that document are a backslash and a quote mark. JSON also permits the escape `\u0022` for a quote mark, and some writers, such as `System.Text.Json` of .NET, use it by default. With that escape, the rules find no key and the value stays readable at depths one through four (#11796).

## What Changes

- `redact_text` treats the escape `\u0022`, with one to fifteen backslashes before it, as a JSON quote mark in the rules for a credential name and its value. It masks the value at depths zero through four and keeps each escape token in place, with its backslashes, so the text stays valid JSON and a second call changes nothing.
- The unicode-aware rules run only for a text that holds `u0022`. A text without that escape uses the existing compiled patterns unchanged, with one substring test, so the masking time of an ordinary log stays within the 5 percent budget of the issue.
- The capability `secret-masking` gains requirements for the unicode-escaped quote mark, the valid and stable result, and the unchanged path for a log without the escape. The output of `redact_text` is observable behavior, so the change carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `secret-masking`: three requirements are added for the masking of a JSON value under a key whose quote marks use the `\u0022` escape, the validity and idempotence of the result, and the path for a log without that escape. No existing requirement is modified.

## Impact

- Code: `src/devops_cli/security/sanitizer.py`.
- Tests: `tests/security/test_secret_redaction.py`.
- No option, setting, message, manifest, label or dependency changes. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- The reproduction script of #11796, run with `uv run python` on this tree at `aa1985d9c` (one scaffold commit above `origin/main` at `b14d085b8`), printed `0 masked` and then `readable` at depths 1 through 4. The script wraps `json.dumps({key: value, "user": "alice"})` in `json.dumps({"body": text})` and replaces each `\"` with `\u0022`.
- The number of backslashes in a row before `u0022` in that text is 1 at depth 1, 2 at depth 2, 4 at depth 3 and 8 at depth 4, from `re.finditer(r'(\\+)u0022', text)` over each document. A pattern `\\{1,15}u0022` covers depths 1 through 4 and stops at the existing bound of 15 backslashes in `_NEXT_CREDENTIAL` (`src/devops_cli/security/sanitizer.py:322`).
- The failing rules read a quote mark as `\\?["']` in `_SEPARATOR` (`src/devops_cli/security/sanitizer.py:436`), in the opening mark of `_NAMED_VALUE_RE` (`:465`) and in `_QUOTED_CHAR` (`:447`). They accept no `u0022` token, so no key matches.
- The capability `secret-masking` holds 38 requirements (`grep -c '^### Requirement:' openspec/specs/secret-masking/spec.md`). Three added requirements stay below the limit of 80. Of the two other active changes, none modifies `secret-masking`.
- Open issue #11776 and open pull request #11786 address the ordinary backslash-quote limit at depths two and deeper. This change handles the `\u0022` escape only, adds no MODIFIED requirement, and changes no requirement that those items change.

## Existing Tool Considered

The alternatives check of 2026-12-26 in the issue body records verdict `none`, Tool: none found. Its two searches found log redactor libraries that mask structured records by key, and no library that masks a raw text string with `\u0022`-escaped quotes. The change extends the internal masker `redact_text` (`src/devops_cli/security/sanitizer.py:1066`) and adds no dependency. The written cost is about 2,000 tokens and 1 hour elapsed to build and keep the extension. It deletes no internal code.
