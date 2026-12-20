# Tasks

## 1. Leave out code scanning that row 10 cannot provide

Kind: behavior. Reads: `src/devops_cli/github/onboard/settings_rows.py`, `src/devops_cli/github/onboard/model.py`, `tests/github/onboard/test_onboard_rows.py`, `tests/support/github_repository.py`. Changes: `src/devops_cli/github/onboard/settings_rows.py`, `tests/github/onboard/test_onboard_rows.py`, `tests/support/github_repository.py`.

- [ ] 1.1 Write the failing tests first in `tests/github/onboard/test_onboard_rows.py`, and give `RepositoryState` in `tests/support/github_repository.py` the field `code_scanning_status: int | None = None`. Make the `GET /repos/<repo>/code-scanning/default-setup` route answer `github_json({"message": "Not available"}, status=self.code_scanning_status)` when the field is an integer, and keep its HTTP 200 answer when the field is `None`. Hold a baseline `main` ruleset with the existing `_CODE_SCANNING` rule through `_serve_baseline_with_rules`. Assert: a private repository without GitHub Advanced Security, with `code_scanning_status` set to 404 and to 403, gives row 10 state `present`, no `code_scanning` line in `changes`, a warning line that holds `code_scanning` and `not available`, `drift_counts(planned).drift == 0`, and no write in `--confirm --only 10`; a public repository with the probe at 200 gives row 10 state `pending` with a `rules.code_scanning` change line; a private repository with `security_and_analysis` holding the two keys of `REPOSITORY_SETTINGS` and the probe at 200 gives row 10 state `pending` with a `rules.code_scanning` change line. Set the private repository fields after `_onboarded`: `private = True`, `payload["private"] = True`, `payload["visibility"] = "private"`, and `payload["security_and_analysis"] = None`.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py -q -k "row_10_code_scanning"` (fails before 1.2, passes after)

- [ ] 1.2 In `src/devops_cli/github/onboard/settings_rows.py`, replace the `code_quality` special case of `_available_rulesets` with a module-level table of rule features, as `design.md` (Decisions) gives it: a rule type, a probe suffix under the repository, the HTTP statuses that mean the feature is absent, and the reason text. Hold `code_quality` with status 404 and its existing warning text, and `code_scanning` with statuses 403 and 404 and the warning `ruleset <name>: the baseline adds no code_scanning: not available on this plan: GitHub answers 403 or 404`. Add a helper that reads the probe with `session.rest("GET", ...)` and uses `_status` to catch a `DevOpsCLIError` of a listed status; let any other error reach the row guard. Probe a feature only when at least one baseline ruleset holds a rule of that type. Drop each unavailable rule type from the baseline rulesets before the merge, and add its warning line for each ruleset that held it. Keep the `code_quality` warning text exact. Row 10 gets state `present` when no other difference remains.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py -q -k "row_10_code_scanning or code_quality"`
  - Verification: `$ uv run ruff check src/devops_cli/github/onboard/settings_rows.py tests/github/onboard/test_onboard_rows.py tests/support/github_repository.py`
  - Verification: `$ uv run mypy src/devops_cli/github/onboard/settings_rows.py`

## 2. Prove the row 3 and drift count behavior

Kind: other (test-only edits). Reads: `tests/github/onboard/test_onboard_rows.py`, `src/devops_cli/github/onboard/drift.py`, `src/devops_cli/github/onboard/model.py`. Changes: `tests/github/onboard/test_onboard_rows.py`.

- [ ] 2.1 Add tests for the existing behavior that #10827 depends on. For a private repository without GitHub Advanced Security, set the private payload fields, `state.private_reporting = 404`, `state.code_scanning_status = 404`, and `state.immutable_releases = False`; assert row 3 with `--only 3` is `pending` with `changes == ("immutable_releases: true",)` and a reason that names `private_vulnerability_reporting` and `code_scanning_default_setup` as `not available on this plan`. Set `immutable_releases = True`, assert row 3 is `present` with the same unavailable reason and `drift_counts(planned).drift == 0`, and assert a confirmed run sends no write for the two unavailable settings. Add a direct `drift_counts` test with an `OnboardReport` of one `RowState.PENDING` row and one `RowState.NOT_AVAILABLE` row: assert `drift == 1`, `not_readable == 0`, and `state is DriftState.DRIFT`; with only the `not available` row assert `drift == 0`.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py -q -k "row_3_code_scanning or drift_count_not_available"`

## 3. Describe the row 10 behavior in the command document

Kind: documents. Reads: `docs/repos/onboard.md`. Changes: `docs/repos/onboard.md`.

- [ ] 3.1 In the row 10 entry of the table in `docs/repos/onboard.md`, add that row 10 leaves out the `code_scanning` rule of the baseline when `GET /repos/<repo>/code-scanning/default-setup` answers 403 or 404, reports the rule as not available with a ` ! ` line, and keeps the rule for a public repository or a private repository with GitHub Advanced Security. Write the prose in ASD-STE100. Edit no generated document by hand.
  - Verification: `$ uv run devops docs check`

## 4. Integration checks

Kind: other. Reads: `openspec/changes/10827-drift-counts-rows-the-plan-cannot/.openspec.yaml`. Changes: none.

- [ ] 4.1 Run the tests of the change, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/github/onboard/test_onboard_rows.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 10827-drift-counts-rows-the-plan-cannot --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10827-drift-counts-rows-the-plan-cannot` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change reaches the nightly `repos-drift` job, run `uv run devops repos onboard dan-petty/homelab --plan --only 3,10`; when row 10 is `present`, holds no `code_scanning` change line, and names `code_scanning` as not available, post in one comment on #10827 that row 10 is `present` and the `code_scanning` rule is not available; if row 10 names a `code_scanning` change, post the row output and its warning lines.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
