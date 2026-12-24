# Tasks

## 1. Ignore data

- [ ] 1.1 In `[tool.uv.audit]` of `pyproject.toml`, change the comment of the `GHSA-rr9w-vmjp-9cg9` entry from `Expires 2026-12-25.` to `Expires 2026-12-28.` Keep the two-line comment, the finding ID, the package `pillow`, the pinned version `13.0.0`, `CVE-2026-137940`, the severity medium and the tracking issue #10969.
  - Verification: `$ uv run python -c "from datetime import date; from pathlib import Path; from devops_cli.security.ignore_expiry import evaluate_ignore_expiry; r = evaluate_ignore_expiry(Path('.'), scanners={'osv-scanner'}, today=date(2026, 12, 25)); assert r.exit_code == 0 and [e.expires_on.isoformat() for e in r.entries] == ['2026-12-28'] and r.entries[0].issue == '#10969', r.lines"`
- [ ] 1.2 Run the required Security Scan command and confirm it exits 0 on the day of the change, before 2026-12-27.
  - Verification: `$ uv run devops scan report --skip bandit,trivy,kubelinter,kubeconform`
- [ ] 1.3 Run the regression test that failed on the old expiry and confirm it passes.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_security_bandit.py::test_the_scan_report_runs_bandit_on_this_repository_with_the_gate_s_config`

## Workflow follow-up

- Pending an agent: after the merge, run `uv run devops scan report --skip bandit,trivy,kubelinter,kubeconform` on `main`. The review agent posts in one comment on #11235 that the command exits 0 and that no `GHSA-rr9w-vmjp-9cg9` entry is urgent with the expiry 2026-12-28.
- Pending an agent: on or before 2026-12-27, check the newest `pillow` release and the advisory GHSA-rr9w-vmjp-9cg9 in the open issue #10969. Bump `uv.lock` and remove the entry when a released version holds the fix; else renew the entry for 3 more days within the 14-day limit (last day 2027-01-05) and comment the new expiry on #10969. After 2027-01-05 the owner decides.
