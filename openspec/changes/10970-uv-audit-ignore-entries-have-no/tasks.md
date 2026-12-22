# Tasks

## 1. Read and report the uv audit expiry table

Kind: behavior. Reads: `src/devops_cli/security/ignore_expiry.py`, `src/devops_cli/commands/scan.py`, `src/devops_cli/security/registry.py`, `tests/security/test_ignore_expiry.py`, `tests/support/fakes/scanners.py`. Changes: `tests/security/test_ignore_expiry.py`, `src/devops_cli/security/ignore_expiry.py`.

- [ ] 1.1 Write the failing tests first in `tests/security/test_ignore_expiry.py`. Add a helper that writes a `pyproject.toml` with `[tool.uv.audit]` and `[[tool.devops.uv-audit-ignore-expiry]]`. Assert that `evaluate_ignore_expiry` with `scanners={"bandit"}` and today `date(2026, 12, 24)` returns one entry for `GHSA-rr9w-vmjp-9cg9` with `expires_on=date(2026, 12, 25)`, issue `#10969`, source `pyproject.toml` and `days_left=1`; also cover an ID in the `ignore` array. Assert that a row whose ID is absent from both ignore arrays is skipped with exit status 0. Assert the 3 UTC day boundary lists the entry with exit 0, the 1 UTC day before boundary lists it with exit 1, and the 4 UTC day boundary returns no entry with exit 0. Add a CLI test with the `scanner_fake` fixture that runs `scan report --scanner bandit` on a tree with a near-expiry uv audit row and asserts exit 1 with the finding ID, the end date and `pyproject.toml` in the output. On the base these tests fail because `ignore_expiry.py` reads no `pyproject.toml`.
  - Verification: `$ uv run pytest -n 4 tests/security/test_ignore_expiry.py` (fails before 1.2, passes after)
- [ ] 1.2 Add `_read_uv_audit_ignores(path, today)` to `src/devops_cli/security/ignore_expiry.py`. Parse `pyproject.toml` with `tomllib.load`, collect the string IDs from the `ignore` and `ignore-until-fixed` lists under `[tool.uv.audit]`, and for each dict row under `[[tool.devops.uv-audit-ignore-expiry]]` whose `id` is in that set call `_parse_entry(row.get("id"), row.get("expired_at"), row.get("statement"), source=path.name, today=today)`. Skip a row whose `id` is absent from the ignore arrays. In `collect_expiring_ignores` (`src/devops_cli/security/ignore_expiry.py:205`), append this reader's entries for `root / "pyproject.toml"` when that file exists, in every call regardless of `scanners`, before the existing sort. Do not change `_ignore_files`, `_read_ignore_file`, `_read_osv_ignores`, the scanner registry, `UvAuditScanner`, or `src/devops_cli/commands/scan.py`. Keep each new function under the complexity and nesting caps in `CONTRIBUTING.md` Quality limits.
  - Verification: `$ uv run pytest -n 4 tests/security/test_ignore_expiry.py`
  - Verification: `$ uv run ruff check src/devops_cli/security/ignore_expiry.py tests/security/test_ignore_expiry.py`
  - Verification: `$ uv run mypy src/devops_cli/security/ignore_expiry.py`

## 2. Record the expiration of the existing uv audit ignore

Kind: data. Reads: `pyproject.toml`. Changes: `pyproject.toml`.

- [ ] 2.1 In `pyproject.toml`, add a `[[tool.devops.uv-audit-ignore-expiry]]` table beside `[tool.uv.audit]` with `id = "GHSA-rr9w-vmjp-9cg9"`, `expired_at = "2026-12-25"` and a `statement` that names pillow 13.0.0, CVE-2026-137940 and `#10969`. Remove the expiry date `2026-12-25` from the `[tool.uv.audit]` comment and keep the package, pinned version and tracking issue there. Do not change `ignore-until-fixed` or `preview-features`.
  - Verification: `$ git grep -n "tool.devops.uv-audit-ignore-expiry" -- pyproject.toml`
  - Verification: `$ uv run python -c "import tomllib; print(tomllib.load(open('pyproject.toml', 'rb'))['tool']['devops']['uv-audit-ignore-expiry'])"`
  - Verification: `$ ! git grep -n "Expires 2026-12-25" -- pyproject.toml`

## 3. Document how uv audit expiry dates are read

Kind: documents. Reads: `SECURITY.md`, `docs/ROUTINE_TASKS.md`, `src/devops_cli/security/ignore_expiry.py`. Changes: `SECURITY.md`.

- [ ] 3.1 Update `SECURITY.md` in "A finding with no fix": in "The newest release holds the vulnerable version", "What the agent does" and "Renewal", state that a `uv audit` ignore entry keeps its finding ID in `[tool.uv.audit]` `ignore` or `ignore-until-fixed` of `pyproject.toml` and its expiry date in `expired_at` of a matching `[[tool.devops.uv-audit-ignore-expiry]]` row, with `statement` holding the package, pinned version and tracking issue. State that `expired_at` uses the `YYYY-MM-DD` UTC date format. State that `uv run devops scan report` reads the table at the target root even when `uv-audit` does not run, lists the entry when it ends within 3 UTC days or has ended, and exits 1 when it ends within 1 UTC day or has ended. Remove the sentence that the report does not read the entries of `uv audit`. Write the prose in ASD-STE100. Do not add `expired_at:` with a colon. Do not change `docs/ROUTINE_TASKS.md`.
  - Verification: `$ git grep -n "tool.devops.uv-audit-ignore-expiry" -- SECURITY.md`
  - Verification: `$ git grep -n "expired_at" -- SECURITY.md`
  - Verification: `$ git grep -n "YYYY-MM-DD" -- SECURITY.md`
  - Verification: `$ uv run devops docs check`

## 4. Integration checks

Kind: other. Reads: `openspec/changes/10970-uv-audit-ignore-entries-have-no/.openspec.yaml`. Changes: none.

- [ ] 4.1 Run the targeted tests and the repository checks.
  - Verification: `$ uv run pytest -n 4 tests/security/test_ignore_expiry.py`
  - Verification: `$ make lint`
  - Verification: `$ uv run devops openspec validate 10970-uv-audit-ignore-entries-have-no --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10970-uv-audit-ignore-entries-have-no` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run devops scan report --scanner bandit --format json .` and post the `expiring_ignores` object for `GHSA-rr9w-vmjp-9cg9` in one comment on #10970. The object should show `finding_id` `GHSA-rr9w-vmjp-9cg9`, `expires_on` `2026-12-25`, `issue` `#10969` and `source` `pyproject.toml`; the command exits 1 when the date is within 1 UTC day or has passed.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
