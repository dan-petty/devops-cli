# Design

## Decisions
- Add `find_secret` alongside `redact_text` in `src/devops_cli/security/sanitizer.py`, computing the first differing offset via `os.path.commonprefix([text, redacted])` so the 1-based line number comes from the unchanged prefix even when rules span lines (`google[\s-]service[\s-]account`, multi-line private keys).
- Locate the `<masked-...>` label from `_MASKED_LABEL_RE` matches spanning or starting at the diff offset (`match.end() > idx`, falling back to `match.end() == idx`) so earlier literal `<masked-...>` markers do not mask the new finding and secrets beginning with `<` still resolve their label.
- Include `{path}`, `{line}`, and `{label}` in `stage_secret` while never including matched secret values or raw line text.

## Rejected alternatives
- Running `gitleaks` for `RuleID`/`StartLine`: rejected because its rules diverge from `redact_text`.
- Including the raw offending line in `stage_secret`: rejected because `stage.failed_detail` flows to GitHub issue records and comments.
