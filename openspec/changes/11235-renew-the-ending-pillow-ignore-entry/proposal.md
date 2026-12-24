# Proposal: Renew the Pillow ignore entry GHSA-rr9w-vmjp-9cg9 of uv audit to 2026-12-28

## Why

The required check `Static Analysis` fails on pull requests after 2026-12-24 00:00 UTC (#11235): its step `Security Scan` runs `devops scan report`, which exits 1 because the `uv audit` ignore entry of GHSA-rr9w-vmjp-9cg9 in `pyproject.toml` ends on 2026-12-25, within 1 UTC day. On 2026-12-24 no released `pillow` holds the fix: the newest release on PyPI is 13.0.0, which `uv.lock` pins, and the advisory names no fixed version. `SECURITY.md`, "A finding with no fix", tells the agent to renew the entry for 3 more days.

## What Changes

- `pyproject.toml`, `[tool.uv.audit]`: change the comment of the `ignore-until-fixed` entry `GHSA-rr9w-vmjp-9cg9` from `Expires 2026-12-25.` to `Expires 2026-12-28.` Keep the finding ID, the package `pillow`, the pinned version `13.0.0`, the advisory `CVE-2026-137940`, the severity medium, the open tracking issue #10969 and the entry form.
- `skip_specs: true`: the change edits one expiry date in a comment of existing data. It adds no command, option, message or contract, and no requirement text changes. `devops scan report` already reads the `Expires YYYY-MM-DD` comment (`src/devops_cli/security/ignore_expiry.py:215`).
- The change fits one pull request.

## Capabilities

None.

## Impact

- `devops scan report --skip bandit,trivy,kubelinter,kubeconform` exits 1 on 2026-12-24 and exits 0 after the change. The required check `Static Analysis` and `test_the_scan_report_runs_bandit_on_this_repository_with_the_gate_s_config` pass again.
- The entry becomes urgent again (within 1 UTC day) on 2026-12-27, so the check fails from that day unless a new release holds the fix or the entry is renewed. The 14-day agent limit ends on 2027-01-05.
- `uv audit` reads the finding ID only. `uv.lock`, the finding list and the other scanners do not change.

## Feasibility

**Premise verdict:** holds

The premise was confirmed on 2026-12-24:

- `pyproject.toml:428-430` holds the comment `Expires 2026-12-25.` for the entry `GHSA-rr9w-vmjp-9cg9` under `ignore-until-fixed`.
- `uv run python -c "from datetime import date; from pathlib import Path; from devops_cli.security.ignore_expiry import evaluate_ignore_expiry; r = evaluate_ignore_expiry(Path('.'), scanners={'osv-scanner'}, today=date(2026, 12, 25)); print(r.exit_code, r.lines)"` prints `1 ('GHSA-rr9w-vmjp-9cg9  2026-12-25  #10969',)`.
- `uv run pytest -n 0 tests/commands/test_security_bandit.py::test_the_scan_report_runs_bandit_on_this_repository_with_the_gate_s_config -q` fails with `AssertionError: assert (1, True, ...) == (0, True, ...)`.
- `uv.lock:2726-2727` pins `pillow` 13.0.0. The comment of 2026-12-24 on the open issue #10969 records that 13.0.0 is the newest release on PyPI and that the advisory names no fixed version. The entry comment carries the open issue #10969 as its tracking issue.
- `SECURITY.md`, "A finding with no fix" (Renewal), renews an entry for 3 more days on or before its expiry day. The entry dates from 2026-12-22, so 2026-12-28 stays within the 14-day limit that ends on 2027-01-05.

## Existing Tool Considered

`uv audit` already reads `ignore-until-fixed` under `[tool.uv.audit]` of `pyproject.toml`, and `devops scan report` already reads the `Expires YYYY-MM-DD` comment through `_read_uv_audit_ignores` (`src/devops_cli/security/ignore_expiry.py:215`). This change edits one comment date and builds no code. Build cost: none. The change deletes no internal code.
