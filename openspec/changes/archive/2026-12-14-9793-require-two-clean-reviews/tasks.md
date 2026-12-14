## 1. Implementation
- [x] Add `CONST_PR_REQUIRED_CLEAN_REVIEWS = 2` in `src/devops_cli/config/constants.py`
- [x] Require at least `CONST_PR_REQUIRED_CLEAN_REVIEWS` distinct head-SHA approvals and fail closed on empty `head_sha` in `resolve_review_decision`

## 2. Tests and Verification
- [x] Add tests for 1 clean review failing, 2 distinct reviewers passing, stale commit excluded, same reviewer counted once, and empty `head_sha` failing closed
- [x] Archive OpenSpec change and pass all quality checks
