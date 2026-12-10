# Design

## Decisions
- One rule, `is_safe_to_resend(GitHubRequest)`, in `request_classifier.py`. The session and `run_gh` both call it. The shared RFC 9110 set in `src/devops_cli/http/retry.py` stays as it is, because `tests/http/test_retry.py` pins it for the cluster-service and Cloudflare retries (comment of 2026-12-10 on #9193).
- `run_gh` reads the HTTP status from stderr with `gh_http_status` and retries only a `gh api` request. A high-level `gh` command chooses its own requests, so it is not retried.
- A 5xx retry records a throttle and does not call `hold_requests`: GitHub did not limit the identity.
- `_forget_last_page` counts the items of the stored body (an array, or the longest array of an object) and compares them with the `per_page` of the URL, or 30 when the URL sets none.

## Rejected alternatives
- A new HTTP cache library (hishel): ADR 0023 rejects it, and the store works.
- Add PATCH to the shared retry method set: it changes the retries of other callers.
- Retry `unexpected end of JSON input`: the issue leaves it out.
