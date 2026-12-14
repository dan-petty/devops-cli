---
status: accepted
date: 2026-12-12
decision-makers: [owner]
issue: 9355
supersedes: ["0065"]
body-hash: 9d3b7cf6837b7faf39dca2ff55cf80f2e7f382b6e033b49ba1c6dc115daa22fb
---

# Retry a truncated reply after a read-back

## Context and Problem Statement

GitHub sometimes ends its reply to a write before the JSON body is complete. `gh` then writes `unexpected end of JSON input` to stderr and exits 1, and the reply gives no HTTP status. Two of the seven failed `gh api -X PATCH` writes in the week to 2026-12-09 ended this way. [ADR 0065](0065-retry-5xx-on-safe-writes-and-keep-short-last-pages.md) retries a rate limit and an HTTP 5xx status, and its body states that `unexpected end of JSON input` is not retried. So the prepare or publish container fails the Job, and a safe write that GitHub did not apply is lost (#9355).

A blind second send is no repair: GitHub may have applied the write and lost only the answer. A REST POST or a GraphQL mutation applies a change two times in that case.

## Decision Drivers

- Keep a safe write that GitHub did not apply.
- Never apply a write two times.
- Prove that GitHub did not apply a write before a second send.
- Keep the retry layers and the request ledger of `run_gh`.
- Add no HTTP client and no dependency.

## Considered Options

- **Read the object back, then resend a REST PATCH, PUT or DELETE**: chosen.
- **Resend every write after a truncated reply**: rejected, because a second POST or mutation applies a change two times.
- **Never resend and fail the Job**: rejected, because it is the current defect: a safe write that GitHub did not apply is lost.
- **Compare an `updated_at` timestamp with the attempt time**: rejected, because clock skew and another edit move the timestamp.
- **Resend with no read-back and trust the write to be idempotent**: rejected, because a reply that ended early gives no HTTP status.
- **Retry the read-back like any read**: rejected, because it multiplies the attempts of one ambiguous write.
- **Read back every DELETE path with a GET of the same path**: rejected, because many DELETE paths have no GET route of the same object, and a false 404 reports a removal that never happened.
- **Compare only the `-f` and `-F` fields**: rejected, because the roadmap store sends its issue PATCH as a JSON body on stdin, which is the write of the issue.
- **Keep the safe-to-resend set of ADR 0065**: REST GET, HEAD, PUT, DELETE and PATCH, and GraphQL queries, are safe to send again, and REST POST and GraphQL mutations are not. Chosen, because a second send of a safe request sets the same state.
- **Keep the 5xx retry of ADR 0065 in the session and in `run_gh`**: chosen, because it repairs a transient failure with no identity hold.
- **Keep the short-last-page rule and the ETag store size of ADR 0065**: chosen, because a 304 on a full last page carries no `Link` header and hides a new next page.
- **Add PATCH to the shared HTTP retry method set of `src/devops_cli/http/retry.py`**: rejected, because that set controls cluster-service and Cloudflare retries and excludes PATCH.

## Decision Outcome

Chosen option: "Read the object back, then resend a REST PATCH, PUT or DELETE", because one GET of the object proves the state that GitHub holds now, and it is read-only.

- **The failure.** `is_gh_truncated_reply` in `src/devops_cli/github/error_classifier.py` matches `CONST_GH_TRUNCATED_REPLY_TEXT` of `src/devops_cli/config/constants.py` in the stderr of `gh`. A rate limit, an HTTP 5xx and a network error say other words, so they keep their own rules.
- **The read-back.** `src/devops_cli/github/read_back.py` reads the write with `parse_gh_api_args` and sends one `gh api` GET: the same endpoint for a PATCH or a PUT, and the GET path of the same object for a DELETE. It sends no `-X`, no field, no `--input` and no output flag, so `gh` prints the body of the answer.
- **The verdict.** `APPLIED` when every comparable field of the answer equals the field that the write sent, `NOT_APPLIED` when one differs, and `UNPROVEN` when the read-back fails, answers 404 to a PATCH or a PUT, or holds no comparable field. A DELETE is `APPLIED` on 404 and `NOT_APPLIED` on a 200.
- **The second send.** `run_gh` sends the write again only on `NOT_APPLIED`, from `DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS` and with no identity hold, as it does for a 5xx.
- **The applied write.** `run_gh` returns the read-back body with exit 0, or empty stdout for a DELETE, so no Job fails on a write that GitHub applied.
- **The unsafe writes.** A REST POST and a GraphQL mutation get no read-back and no second send.
- **The rules of ADR 0065 that stay.** `is_safe_to_resend` in `src/devops_cli/github/request_classifier.py` keeps REST GET, HEAD, PUT, DELETE, PATCH and GraphQL queries safe, and REST POST and GraphQL mutations unsafe. The GitHub session and `run_gh` keep their 5xx retry from `DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS` with no identity hold, and `src/devops_cli/http/retry.py` keeps its method set without PATCH. `_forget_last_page` keeps a short last page for `If-None-Match`, and `DEFAULT_GH_SESSION_ETAG_CACHE_SIZE` stays at 4,096 with `DEFAULT_GH_SESSION_ETAG_CACHE_BYTES` at 64 MiB.

### Consequences

- Good, because a safe write that GitHub did not apply is sent again and no longer lost.
- Good, because a write that GitHub applied returns the object that it holds, so the Job continues.
- Good, because a POST and a mutation never apply a change two times.
- Bad, because each truncated reply costs one extra core request.
- Bad, because a read-back that proves nothing leaves the write unapplied and the Job failed.

### Confirmation

`tests/github/test_github_read_back.py` verifies the request and the verdict of the read-back. `tests/github/test_github_rate_limiter.py` with `-k truncated_reply` verifies the second send in `run_gh`, and `tests/roadmap/stores/test_roadmap_github_store_issue_writes.py` verifies it on the issue PATCH of the store. `tests/invariants/test_adr_records.py` verifies this record.

## More Information

- [ADR 0065](0065-retry-5xx-on-safe-writes-and-keep-short-last-pages.md)
- [github-run-gh-retry](../../openspec/specs/github-run-gh-retry/spec.md)
- Issue #9355

## Status History

2026-12-12: Supersedes ADR 0065 (#9355).
