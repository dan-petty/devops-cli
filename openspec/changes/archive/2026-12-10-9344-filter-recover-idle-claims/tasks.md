## 1. Filter Idle-Claim Candidates in recover_checkouts

Kind: behavior.

- [x] 1.1 Add failing regression test in `tests/roadmap/test_roadmap_idle_claims.py` for an aged `owner/agent` claim on a `<!-- devops roadmap onboard -->` issue.
  Verification: `$ uv run pytest -q -n0 tests/roadmap/test_roadmap_idle_claims.py tests/roadmap/test_checkout_recovery.py`
- [x] 1.2 Pass `select_items(issues)` from `recover_checkouts` to `recover_idle_claims` in `src/devops_cli/roadmap/checkout.py`.
  Verification: `$ uv run pytest -q -n0 tests/roadmap/test_roadmap_idle_claims.py tests/roadmap/test_checkout_recovery.py`
