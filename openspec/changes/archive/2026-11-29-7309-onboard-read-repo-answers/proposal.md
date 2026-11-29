# Proposal: #7309

## Why
When `.copier-answers.yml` is absent, `devops repos onboard` read live GitHub labels rather than `.github/labels.yml`, included the three template-managed scopes (`ci`, `deps`, `docs`) in the derived `scopes` answer, and did not show each template answer's source (`option`, `repository`, or `default`) in the plan report.

## What Changes
- Read `.github/labels.yml` on the default branch in `_derive_repo_answers` (falling back to live repository labels when `.github/labels.yml` is absent) and exclude template-managed scopes (`ci`, `deps`, `docs`) in `derive_answers`.
- Compute `(name, value, source)` tuples via `answer_sources` in `src/devops_cli/github/onboard/baseline.py` (`AnswerEntry` in `model.py`) and render them under `Template answers:` in `render_report` (`run.py`).
- Add tests covering `.github/labels.yml` scope derivation and answer source reporting in `tests/github/onboard/test_onboard_baseline.py`.

## Capabilities

### Modified Capabilities
- `repos-onboard`: Exclude template scopes when deriving `scopes` from `.github/labels.yml` and display each template answer with its source (`option`, `repository`, or `default`).

## Impact
`src/devops_cli/github/onboard/` and `tests/github/onboard/test_onboard_baseline.py`.

## Feasibility
Confirmed against `src/devops_cli/github/onboard/baseline.py`, `src/devops_cli/github/onboard/run.py`, and `openspec/specs/repos-onboard/spec.md`.

## Existing Tool Considered
Copier (in use) renders the template from passed answers; deriving `scopes` from `.github/labels.yml` and reporting answer sources in the onboard plan stays ~40 lines of onboard logic.
