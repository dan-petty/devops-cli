# Proposal

## Why

The alert `RepositorySettingsDrift` stays active for `dan-petty/homelab` because row 10 counts the
`code_scanning` rule of the baseline ruleset. The repository is private and has no GitHub Advanced
Security, so the `code-scanning/default-setup` endpoint answers HTTP 403 or 404 and the rule cannot
exist (#10827). Row 3 already reports `code_scanning_default_setup` as not available, but row 10
still plans the `code_scanning` rule as a pending difference. The template baseline
`github/repository.yaml` must keep the `code_scanning` rule for repositories that can have code
scanning. The change makes row 10 treat the rule as not available when the repository cannot have
it. The alert then fires only for a row that a person or an agent can fix.

## What Changes

- Row 10 probes `GET /repos/<repo>/code-scanning/default-setup` when a baseline ruleset holds a
  `code_scanning` rule. An answer of HTTP 403 or 404 marks the rule as not available: row 10
  leaves the rule out of the baseline ruleset, reports that `code_scanning` is not available, plans
  no change for it, and does not count it as drift. An answer of HTTP 200 keeps the rule, so a
  public repository and a private repository with GitHub Advanced Security still get the
  `code_scanning` rule as a pending difference when it is absent.
- Row 3 keeps the existing behavior: an unavailable `code_scanning_default_setup` endpoint is not
  available, and `immutable_releases` stays pending when the live repository does not set it. Tests
  prove both cases for a private repository without GitHub Advanced Security.
- Tests prove that the drift count includes pending rows and excludes `not available` rows. The
  drift count and the row states already have this behavior; the change adds no code for it.
- The fake GitHub of `tests/support/github_repository.py` can answer a chosen HTTP status for
  `GET /repos/<repo>/code-scanning/default-setup`, so the tests cover 403 and 404 offline.
- `docs/repos/onboard.md` states that row 10 leaves out the `code_scanning` rule when the
  repository cannot have code scanning, as it already states for `code_quality`.
- The change adds no change to `github/repository.yaml`, no change to the settings of
  `dan-petty/homelab`, and no new dependency. The behavior of `devops repos onboard` changes, so
  the change carries a spec delta for `repos-onboard/cli`. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `repos-onboard/cli`: row 10 leaves out a baseline `code_scanning` rule and reports it as not
  available when `GET /repos/<repo>/code-scanning/default-setup` answers HTTP 403 or 404; the row
  keeps the rule for a repository that can have code scanning.

## Impact

- Changed code: `src/devops_cli/github/onboard/settings_rows.py` (row 10 availability probe and
  warning line, beside `_available_rulesets`).
- Changed test support: `tests/support/github_repository.py` (the fake status of
  `GET /repos/<repo>/code-scanning/default-setup`).
- Changed tests: `tests/github/onboard/test_onboard_rows.py` (row 10, row 3 and drift count cases).
- Changed document: `docs/repos/onboard.md` (row 10 description).
- Unchanged: `github/repository.yaml`, `src/devops_cli/github/onboard/drift.py`,
  `src/devops_cli/github/onboard/model.py`, the alert rule `RepositorySettingsDrift`, and each
  manifest of `k8s/devops/`.

## Feasibility

**Premise verdict:** holds

- Issue #10827 is open in the read-only snapshot, and its problem statement gives the plan output
  of `dan-petty/homelab` for rows 3 and 10.
- Row 3 already treats HTTP 403 and 404 of `code-scanning/default-setup` as not available:
  `src/devops_cli/github/onboard/settings_rows.py:402-407` gives the missing status, and
  `src/devops_cli/github/onboard/settings_rows.py:434-446` appends `code_scanning_default_setup`
  to the reason `not available on this plan: ...`. Row 3 compares `immutable_releases` through
  `_TOGGLES` at `src/devops_cli/github/onboard/settings_rows.py:424-433`, so it stays pending when
  the live value differs.
- Row 10 removes only a `code_quality` baseline rule when its feature is absent:
  `src/devops_cli/github/onboard/settings_rows.py:1182-1207` (`_available_rulesets`) checks
  `/code-quality/setup` and never checks `/code-scanning/default-setup`, and
  `src/devops_cli/github/onboard/settings_rows.py:1272` uses that result for each ruleset. The
  baseline holds the `code_scanning` rule at `github/repository.yaml:58-63`. Thus a private
  repository without code scanning keeps a pending `code_scanning` difference today.
- The drift count already excludes a `not available` row: `src/devops_cli/github/onboard/drift.py:22-29`
  lists only `pending`, `failed`, `waiting`, `missing` and `invalid`, and
  `src/devops_cli/github/onboard/model.py:34-38` lists only `pending`, `missing` and `invalid`.
  Row 4 returns `RowState.NOT_AVAILABLE` for a 404 at
  `src/devops_cli/github/onboard/settings_rows.py:452-457`.
- The fake GitHub answers the code scanning default setup probe with HTTP 200 always:
  `tests/support/github_repository.py:329` holds the body and
  `tests/support/github_repository.py:501-505` sends it with `github_json`. The fake needs a
  configurable failure status before an offline test can model the private repository.
- `uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py -q -k "code_quality or unavailable_security_toggle"`
  passed 5 tests on this tree. The test of row 10 for a missing Code Quality is at
  `tests/github/onboard/test_onboard_rows.py:1918-1940`, and it shows the pattern that row 10
  uses for a feature that the plan lacks.

## Existing Tool Considered

The alternatives check of 2026-12-20 in the body of #10827 gives verdict `none` and found no open
tool that does availability-aware drift counting of repository settings. The need is inside
`devops repos onboard`, so the change builds in the repository code. The written cost is about
60 changed lines in `src/devops_cli/github/onboard/settings_rows.py` and about 100 lines of tests,
estimated at 30,000 tokens and 2 to 4 hours of elapsed time. Internal code deleted: none. The
change adds no dependency and keeps no new tool.
