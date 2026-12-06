# Tasks

## 1. Investigation & Proof

- [x] 1.1 Verify `prHourlyLimit` default (`2`), `dependencyDashboardCheck` bypasses in Renovate `45.14.1`, `#6030` `userContentEdits` 100-entry window, and `#6854`/`#6918` reopen evidence.
  - Verification: `$ uv run devops gh api repos/renovatebot/renovate/contents/lib/workers/repository/update/branch/index.ts?ref=45.14.1`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md` `The hourly limit` bullet and remove `"The cause of the burst is not known"`.
  - Verification: `$ ! git grep -n "The cause of the burst is not known" docs/CLUSTER.md`
- [x] 2.2 Run docs tests and `make lint`.
  - Verification: `$ uv run pytest -n 0 -q tests/docs/test_docs.py && make lint`
