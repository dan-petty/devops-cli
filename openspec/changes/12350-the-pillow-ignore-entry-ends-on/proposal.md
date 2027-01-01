# Proposal: #12350

## Why
The `uv audit` ignore entry of GHSA-rr9w-vmjp-9cg9 (`pillow`, severity medium) in `[tool.uv.audit]` of `pyproject.toml` ends on 2027-01-03. From 2027-01-02 (UTC), `devops scan report` exits 1 (`src/devops_cli/security/ignore_expiry.py:49`), so the required check `Static Analysis` fails on each pull request (#12350).

## What Changes
- Renew the ignore entry of GHSA-rr9w-vmjp-9cg9 in `pyproject.toml` to end on 2027-01-05. SECURITY.md, "A finding with no fix", allows 3 days for each renewal and at most 14 days in all; the first entry is of 2026-12-22, so the last day 14 days after it is 2027-01-05.
- Post one comment on the open issue #10969 that names the new date 2027-01-05 and the decision that the owner must make if no fix is released: renew to a date that the owner names, or fix.
- No code changes. The change has no spec delta and `.openspec.yaml` sets `skip_specs: true`: it edits only the expiry date in the comment of a configuration entry, and the scan report reads that comment as before.
- No test is added: the change adds no product behavior, and no test asserts a value of a configuration file (docs/TESTING.md, "Which change gets a test"). The command `uv run devops scan report --skip bandit,trivy,kubelinter,kubeconform` proves the result.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
None.

## Impact
`pyproject.toml` (`[tool.uv.audit]`). The check `Static Analysis` passes on 2027-01-02 and 2027-01-03 (UTC). The open issue #10969 holds the bump of `pillow` and the removal of the entry. The change fits one pull request.

## Existing Tool Considered
`uv audit` has the setting `ignore-until-fixed`, which holds the entry in `[tool.uv.audit]`, and `devops scan report` already reads the `Expires YYYY-MM-DD` comment of the entry (`src/devops_cli/security/ignore_expiry.py:215`). No new tool is necessary. The change deletes no internal code.

## Feasibility
**Premise verdict:** holds

Read on 2027-01-01: `uv.lock:2738` pins `pillow` 13.0.0, and `uv lock --upgrade-package pillow --dry-run` prints `No lockfile changes detected`, so no newer release holds the fix. The advisory names 13.0.0 as the last affected version and names no fixed version. The issue records that the `main` branch of `pillow` holds the fix and that the project plans its next release for 2 January.

`evaluate_ignore_expiry` (`src/devops_cli/security/ignore_expiry.py:288`) on 2027-01-02 gives exit code 1 for `pyproject.toml` of `main`. The same file with `Expires 2027-01-05` gives exit code 0 on 2027-01-02 and 2027-01-03, and 1 on 2027-01-04.
