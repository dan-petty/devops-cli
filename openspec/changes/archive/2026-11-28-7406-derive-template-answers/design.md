# Design

## Decisions
- Keep `derive_answers(config_text, labels)` and `render_answers(..., derived=...)` pure in `src/devops_cli/github/onboard/baseline.py`, reading `release-please-config.json` and repository labels in `_Run.read_baseline` (`src/devops_cli/github/onboard/run.py`), so unit tests need no GitHub fake.
- Read `release-please-config.json` and `/repos/{repo}/labels` only when `.copier-answers.yml` is absent (and skip reading each input if its overriding CLI flag is set), keeping onboard runs on already-onboarded repositories unchanged.
- Reject unparseable `release-please-config.json` with `BaselineUnreadableError` naming `--release-type` instead of silently falling back to template defaults, while returning `{}` when neither file nor scope labels exist so new repositories keep Copier defaults.

## Rejected alternatives
- **Require explicit flags whenever no answers exist**: Breaks onboarding of new empty repositories that rightly use template defaults.
- **Pass `scopes` as a YAML list instead of comma-joined string**: Breaks `check_answer_flags` and the Copier template's comma-joined `scopes` string expectation.
