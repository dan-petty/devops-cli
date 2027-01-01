# Tasks

## 1. Renewal

Kind: configuration. Changes: `pyproject.toml`.

- [ ] 1.1 Confirm that no released `pillow` holds the fix, and record the newest release and the date read for the pull request comment. When a newer release resolves, stop the renewal and follow SECURITY.md, "A finding with no fix": bump the lock and delete the entry in this pull request, and record the release and date in the comment on #10969.
  - Verification: `$ uv lock --upgrade-package pillow --dry-run`
- [ ] 1.2 Renew the entry in `pyproject.toml` so that its comment says `Expires 2027-01-05`.
  - Verification: `$ grep -c 'Expires 2027-01-05' pyproject.toml`
  - Verification: `$ uv run python -c 'from datetime import date; from pathlib import Path; from devops_cli.security.ignore_expiry import evaluate_ignore_expiry as e; assert e(Path("pyproject.toml"), scanners=set(), today=date(2027, 1, 2)).exit_code == 0; assert e(Path("pyproject.toml"), scanners=set(), today=date(2027, 1, 3)).exit_code == 0'`
  - Verification: `$ uv run devops scan report --skip bandit,trivy,kubelinter,kubeconform`

## 2. Tracking issue

Kind: data. Changes: one comment on the open issue #10969.

- [ ] 2.1 Post one comment on #10969 with `uv run devops gh issue comment 10969 --body "The entry of GHSA-rr9w-vmjp-9cg9 in [tool.uv.audit] of pyproject.toml now ends on 2027-01-05. After that day the 14-day limit of SECURITY.md, \"A finding with no fix\", stops the renewals. If no fixed pillow release exists then, the owner decides: renew the entry to a date that the owner names, or fix."`
  - Verification: `$ uv run devops gh issue view 10969 --comments`

## Workflow follow-up

- The bump of `pillow` and the removal of the entry are work of the open issue #10969; after 2027-01-05 the owner decides the longer ignore in #10969.
- Pending an agent: after the merge, read the comment on #10969 with `uv run devops gh issue view 10969 --comments` and post in one comment on #12350 that the comment names 2027-01-05 and the decision of the owner.
