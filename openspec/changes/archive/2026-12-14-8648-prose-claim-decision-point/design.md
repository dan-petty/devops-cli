# Design: Prose-Only Claim Decision Point (#8648)

## Architecture

- **Decision point**: `docs.prose_claim` in `src/devops_cli/roadmap/steps/docs_audit_prose_claim.py` defines bands `continue`, `review`, `flag`, question `missing_implementation`, and `requires_fit_bar=True`. Start cuts (`cases: 0`) allow `shadow` and refuse `on` until 30 labelled cases pass the fit bar.
- **Evidence**: `build_prose_claim_evidence` packages document `path`, `line`, capped `claim` text, and capped `git grep` code matches for distinctive terms (with a Python fallback when `.git` is absent).
- **Windowing**: `extract_prose_only_claims` collects prose-only lines (no inline code spans) in `(path, line)` order. `select_prose_claim_window` advances by `roadmap.docs_audit.prose_claim_limit` each ISO week with wrap-around and logs claims outside the window.
- **Mode handling**: `off` makes zero calls; `shadow` logs decision records without adding finding groups; `on` adds one `possible missing implementation` group for `flag` and none for `continue` or `review`. `--dry-run` makes zero calls.
