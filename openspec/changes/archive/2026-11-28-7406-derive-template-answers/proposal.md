# Proposal: #7406

## Why
When `devops repos onboard <repo>` runs without answer flags on a repository that has no `.copier-answers.yml`, `render_answers` passes empty `scopes` and omits `release_type`. Copier then uses its template default `simple` and renders `version.txt` (`0.0.0`), overwriting existing release-please and scope setups as seen in `#7307`.

## What Changes
- Add `derive_answers(config_text, labels)` in `src/devops_cli/github/onboard/baseline.py` to read `release_type` from `release-please-config.json` and sorted `scopes` from `scope/*` labels, raising `BaselineUnreadableError` naming `--release-type` when the JSON config cannot parse.
- Extend `render_answers` with optional `derived` answers so explicit CLI flags override derived values while omitted flags inherit them.
- In `_Run.read_baseline` (`src/devops_cli/github/onboard/run.py`), read `release-please-config.json` and repository labels when `.copier-answers.yml` is absent and no overriding flag was given.
- Record those two row-2 reads in `READS` (`src/devops_cli/github/onboard/routes.py`).

## Capabilities

### Modified Capabilities
- `repos-onboard`: Derive default `release_type` and `scopes` template answers from `release-please-config.json` and `scope/*` labels when `.copier-answers.yml` is absent.

## Impact
- `src/devops_cli/github/onboard/baseline.py`
- `src/devops_cli/github/onboard/run.py`
- `src/devops_cli/github/onboard/routes.py`
- `tests/github/onboard/test_onboard_baseline.py`

## Feasibility
Verified against `src/devops_cli/github/onboard/baseline.py` (`render_answers`, `read_answers`), `src/devops_cli/github/onboard/run.py` (`_Run.read_baseline`), and `tests/support/github_repository.py`.

## Existing Tool Considered
The alternatives check on `#7406` found no external tool (`verdict: none`); Copier renders only from answers passed by its caller, so `baseline.py` derives those two fields directly (~40 lines of Python, ~10x cheaper than wrapping an external schema or build inspector).
