# Design

## Context

Row 10 of `devops repos onboard` merges the baseline ruleset with the live ruleset. The baseline
template renders a `code_scanning` rule with the CodeQL tool
(`github/repository.yaml:58-63`). A private repository without GitHub Advanced Security cannot
have that rule: GitHub answers HTTP 403 or 404 for `GET /repos/<repo>/code-scanning/default-setup`,
which row 3 already reads at `src/devops_cli/github/onboard/settings_rows.py:434-446`. Row 10
contains a feature check for `code_quality` only: `_available_rulesets` at
`src/devops_cli/github/onboard/settings_rows.py:1182-1207` probes `/code-quality/setup` and keeps
the `code_scanning` rule in the baseline. Row 10 therefore plans a pending `code_scanning`
difference for a repository that cannot have it (#10827).

The drift count already excludes a `not available` row: `_DRIFT_STATES` of
`src/devops_cli/github/onboard/drift.py:22-29` holds only `pending`, `failed`, `waiting`, `missing`
and `invalid`, and `_DRIFT_STATES` of `src/devops_cli/github/onboard/model.py:34-38` holds only
`pending`, `missing` and `invalid`. Row 3 keeps `immutable_releases` as a real pending difference
because `_TOGGLES` compares it through `_enabled` and `security_row` writes or plans it at
`src/devops_cli/github/onboard/settings_rows.py:424-433`. These two behaviors need tests, not new
code.

The offline harness always answers the code scanning default setup probe with HTTP 200:
`tests/support/github_repository.py:329` holds `code_scanning` and
`tests/support/github_repository.py:501-505` sends it with `github_json`.

## Goals / Non-Goals

**Goals:**

- Row 10 leaves out the baseline `code_scanning` rule when
  `GET /repos/<repo>/code-scanning/default-setup` answers HTTP 403 or 404, reports that
  `code_scanning` is not available, and has no pending `code_scanning` difference.
- Row 10 keeps the rule for a public repository and for a private repository with GitHub Advanced
  Security, where the probe answers HTTP 200.
- Tests prove the row 3 and drift count behaviors for the same private repository case.
- Offline tests cover the behavior with a fake status on the probe.

**Non-Goals:**

- No change to `github/repository.yaml`, to the settings of `dan-petty/homelab`, or to the alert
  rule `RepositorySettingsDrift`.
- No change to row 3 behavior or to the drift count states: both already have the required
  behavior.
- No write request in a plan to test availability.
- No change to any other baseline rule, and no removal of the `code_scanning` rule from a
  repository that can have code scanning.

## Decisions

- **One availability signal for rows 3 and 10.** Row 10 uses
  `GET /repos/<repo>/code-scanning/default-setup` with HTTP 403 and 404 as unavailable, the same
  signal and statuses that row 3 uses through `_settings_endpoint`
  (`src/devops_cli/github/onboard/settings_rows.py:402-407`). A 200 keeps the rule. A request error
  with another status is not swallowed: it reaches the row guard and makes the row `not readable`,
  as it does for other reads of row 10.
- **Probe only when the baseline holds the rule.** Row 10 sends the code scanning probe only when
  at least one baseline ruleset holds a `code_scanning` rule, as `_available_rulesets` already
  does for `code_quality` (`src/devops_cli/github/onboard/settings_rows.py:1189-1195`). A
  repository whose baseline has no such rule sends no request.
- **Table of rule features.** Replace the `code_quality` special case in `_available_rulesets`
  with a module-level table of rule features: the rule type, the probe suffix under the repository,
  the statuses that mean the feature is absent, and the reason text. Hold `code_quality` (status
  404, existing text) and `code_scanning` (statuses 403 and 404) in that table. A helper reads the
  probe with `session.rest("GET", ...)` and checks `_status(exc)` against `_status` in
  `src/devops_cli/github/onboard/settings_rows.py:157-160` for a `DevOpsCLIError`; `_read_or_none`
  catches only 404 and cannot handle 403. For each ruleset that holds an unavailable rule type,
  emit a warning line with the existing shape and drop that rule type from the baseline before
  the merge. Keep the `code_quality` warning text exact, because
  `tests/github/onboard/test_onboard_rows.py:1927-1937` asserts it.
- **Warning text.** The `code_scanning` warning line is
  `ruleset <name>: the baseline adds no code_scanning: not available on this plan: GitHub answers 403 or 404`.
  The warning contains `code_scanning` and `not available`, so the row result reports the rule as
  not available. Row 10 keeps state `present` when the rest of the live ruleset matches, so the
  drift count is 0; an existing difference in another rule keeps the row `pending`.
- **Fake status field.** Add `code_scanning_status: int | None = None` to `RepositoryState` in
  `tests/support/github_repository.py` beside `code_scanning`. The
  `GET /repos/<repo>/code-scanning/default-setup` route returns
  `github_json({"message": "Not available"}, status=self.code_scanning_status)` when the field is
  an integer, else its current 200 answer. Tests set the field to 404 or 403; the default stays 200
  so existing tests do not change.
- **Tests.** In `tests/github/onboard/test_onboard_rows.py`, use the existing `_CODE_SCANNING`
  rule at line 1948, `_serve_baseline_with_rules`, and `_onboarded`. For a private repository
  without GitHub Advanced Security, set `state.private = True`,
  `state.payload["private"] = True`, `state.payload["visibility"] = "private"`, and
  `state.payload["security_and_analysis"] = None` after `_onboarded` sets the baseline payload.
  Cover the probe at 404 and 403, the public 200 case, the private 200 case, row 3 with
  `immutable_releases = False` plus a 404 default setup and private reporting, and a direct
  `drift_counts` case with one `pending` row and one `not available` row.

## Rejected alternatives

- **Derive availability from `security_and_analysis`.** Rejected: this field is `None` for a
  private repository at `tests/support/github_repository.py:396-397`, but it adds a second rule
  that can disagree with the probe of row 3. Row 3 uses the default setup status at
  `src/devops_cli/github/onboard/settings_rows.py:402-407` and `:434-445`, so one signal keeps
  rows 3 and 10 consistent.
- **Try a ruleset write and treat 403 or 404 as unavailable.** Rejected: a plan sends no write.
  `RouteWriter.rest` only records a write unless `confirm` is true
  (`src/devops_cli/github/onboard/routes.py:461-467`), and a plan must show the difference without
  a write.
- **Remove the `code_scanning` rule from `github/repository.yaml`.** Rejected: the rule is
  required for public repositories and private repositories with GitHub Advanced Security
  (`github/repository.yaml:58-63`), and issue #10827 forbids a baseline change for a public
  repository. The row must decide availability for each repository.
- **Change the drift count to ignore `not available` rows.** Rejected: `drift.py:22-29` already
  omits `RowState.NOT_AVAILABLE`; no code change is necessary, and a count change could hide a
  real failure.

## Risks / Trade-offs

- [A repository has the endpoint but cannot use CodeQL] → the probe answers 200 and row 10 keeps
  the rule; the rule remains a pending difference that an operator can review.
- [A transient 403 or 404 of the probe hides a real difference] → the plan reports the rule as not
  available instead of clean, and the warning line names `code_scanning`; the next run reads the
  endpoint again.
- [A token lacks permission to read the code scanning setup and gets 403] → plan marks the rule as
  not available, as row 3 already does for `code_scanning_default_setup`; the warning line stays in
  the report so an operator can see the read result.
- [The code quality warning changes] → keep the existing warning text and test at
  `tests/github/onboard/test_onboard_rows.py:1927-1937` unchanged.

## Migration Plan

The change adds no manifest, setting or baseline change. Revert the pull request to remove the
behavior. After the release, the next nightly `repos-drift` run counts row 10 as `present` for
`dan-petty/homelab` once `immutable_releases` matches, and `RepositorySettingsDrift` clears on the
next evaluation of the 2-day window. No manual edit of the repository is part of this change.
