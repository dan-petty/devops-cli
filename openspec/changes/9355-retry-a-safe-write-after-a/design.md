# Design

## Context

See `proposal.md` for the defect and its evidence. Three places decide this change:

- `_execute_gh_single_attempt` (`src/devops_cli/github/rate_limiter.py:1617`) runs one `gh` attempt and `_should_retry_attempt` (`:1665`) decides whether tenacity sends it again. `_GhAttempt` (`:1607`) holds the attempt's `CompletedProcess`, its backoff and its `server_error` flag, and `_before_rate_limit_sleep` (`:1718`) and `_on_rate_limit_exhausted` (`:1738`) read that flag for their log line.
- `gh_http_status` (`src/devops_cli/github/error_classifier.py:367`) and the gh-output table of `src/devops_cli/config/constants.py` classify what gh wrote to stderr. `_GH_CLASSES` (`error_classifier.py:451`) maps it onto the project's errors.
- `parse_gh_api_args` (`src/devops_cli/github/request_classifier.py:136`) gives the endpoint, the method, the `-f`/`-F` fields and the `--input` path of a `gh api` argv. `describe_gh_api_request` (`:159`) gives the `GitHubRequest` that `is_safe_to_resend` (`:90`) classifies.

The write that the issue counts sends its fields as a JSON object body, not as flags: `issue_edit_args` (`src/devops_cli/roadmap/stores/github_store.py:828-830`) builds `gh api -X PATCH repos/<repo>/issues/<n> --input -`, and `issue_edit` (`:833-845`) puts `title`, `labels` and `body` in the body on stdin.

## Goals / Non-Goals

**Goals:**

- A REST PATCH, PUT or DELETE that got a truncated reply is sent again only when a read-back proves that GitHub did not apply it. A DELETE has a read-back only when its path has a GET route of the same object.
- A write that GitHub applied returns the object that GitHub holds, with exit 0, so no Job fails on it.
- A REST POST and a GraphQL mutation keep their behavior: one send, no read-back.
- One read-back request for each failed attempt, through the existing `run_gh` seam, with no second HTTP client and no new dependency.

**Non-Goals:**

- No change to the GitHub session. `_is_retried` (`src/devops_cli/github/session_transport.py:256-262`) reads an `HTTPException`, and the session decodes its body in Python, so the gh stderr text of this issue never reaches it. The issue counts no such failure.
- No change to the 5xx retry, to the rate-limit retry or to the method set of `is_safe_to_resend`.
- No resend of a read that got a truncated reply. The issue counts failed writes, and a read that ends early applies nothing; no caller reports one.
- No read-back for a high-level `gh` command. It sends no `gh api` request, so it has no endpoint to read.
- No new metric and no new exception class. The read-back runs through `run_gh`, so `GITHUB_REQUESTS_TOTAL` counts it as a GET, and the INFO record names its outcome.

## Decisions

1. **The truncated-reply text is one entry of the gh-output table.** `CONST_GH_TRUNCATED_REPLY_TEXT` in `src/devops_cli/config/constants.py` holds the fixed phrase `unexpected end of JSON input`, beside the rate-limit and scope patterns, with a comment that names gh's decode of a reply that ended early. `is_gh_truncated_reply(output)` in `src/devops_cli/github/error_classifier.py` compares it with the existing `_says`, so the case of the text does not matter. The table stays the one place that classifies gh's text, as its module docstring states.

2. **A new module `src/devops_cli/github/read_back.py` holds the read-back of a safe write and its verdict.** Three steps must be testable with no process: the request, the fields that the write sends, and the comparison. The module holds:
   - `ReadBackVerdict`, a `StrEnum` of `APPLIED`, `NOT_APPLIED` and `UNPROVEN`.
   - `read_back(api_args, *, input=None, cwd=None) -> ReadBack | None`, which reads the argv with `parse_gh_api_args` and gives None unless the endpoint is a REST path and the method is PATCH, PUT or DELETE, and gives None for a DELETE whose path matches no shape of decision 6. Otherwise a frozen `ReadBack` holds `method`, `endpoint`, `fields` (each name that the write sends, with the value that it sends) and `argv` (the read-back argv).
   - `verdict(write: ReadBack, answer: subprocess.CompletedProcess[str]) -> ReadBackVerdict`.
   The caller matches the verdict with `match` and `assert_never`, so a new verdict is a type error and not a silent branch.

3. **The read-back request is one GET of the object that the write changes.** For a PATCH or a PUT this is the same endpoint. For a DELETE it is the GET path that decision 6 gives. Its argv is `["api", <read path>]`, with `--hostname <host>` when the write names a host. It sets no `-X`, no field, no `--input` and no output flag, so `gh` prints the JSON body of the answer. The write's own flags are not copied: a `--jq` or `--include` flag of the write would hide the body, and a header of the write is no part of the read.

4. **The comparison reads the fields that the write sends.** A `-f` or `-F` field gives its name and its text, and a JSON object body of `--input` gives each of its top-level keys (`-` reads the `input` of `run_gh`, and a path reads the file under `cwd`). A `-F` value that starts with `@` reads a file, so it gives no comparable field. A key that ends in `[]` compares with every value that the write sends under that key, as a list. One field of the answer compares as:
   - a JSON string, with the text that the write sent;
   - a number, a boolean or null, with the JSON text that the write sent;
   - a list of strings, with the sent list, as a set;
   - a list of objects that each hold `name`, such as the `labels` of an issue, with the sent list, as a set of names.

   Any other shape is not comparable, and a nested object is read no further.

5. **A PATCH or a PUT is `APPLIED` when every comparable field equals, `NOT_APPLIED` when one differs, and `UNPROVEN` when no field is comparable.** A field that GitHub normalizes, such as a body with other trailing whitespace, differs, so the write goes again with the same values. That costs one send of a request that sets the same state, and it never applies a write twice. A concurrent edit by another writer can make a field differ too, and the same rule wins over a lost write.

6. **A DELETE has a read-back only for a path with a GET route of the same object, and then it is `APPLIED` on HTTP 404, `NOT_APPLIED` on a 200, and `UNPROVEN` otherwise.** A 404 proves a removal only when the same path answers 200 while the object exists. Many DELETE paths have no GET route: the label removal of the roadmap store (`src/devops_cli/roadmap/stores/github_store.py:970`, `DELETE repos/<repo>/issues/<n>/labels/<name>`) answers 404 at all times, so `devops gh api repos/dan-petty/devops-cli/issues/9355/labels/scope%2Fgithub` prints `gh: Not Found (HTTP 404)` while the issue carries that label. A read-back of such a path would turn every truncated reply into a false success. `read_back.py` therefore holds a short table of DELETE shapes that map the write path to the GET path of the same object, and `read_back(...)` gives None for a DELETE that matches no shape. The table holds three shapes, each proved with `devops gh api`:
   - `repos/<owner>/<repo>/git/refs/<ref>` reads `repos/<owner>/<repo>/git/ref/<ref>`. The plural path answers a list of prefix matches with 200 for a ref that is gone when another ref starts with its name, so the read-back uses the singular path, which answers one exact ref or 404.
   - `repos/<owner>/<repo>/issues/comments/<id>` reads the same path.
   - `repos/<owner>/<repo>/pulls/comments/<id>` reads the same path.

   For a matched shape, `gh api` exits 1 with `gh: Not Found (HTTP 404)` for an object that is gone, so the verdict reads `gh_http_status` of the read-back stderr. A DELETE with no shape has no read-back and no verdict, so the predicate keeps the failure and the write is sent once. A new caller adds its shape with a test, only after it proves the GET route. A PATCH or a PUT whose read-back answers 404 is `UNPROVEN`: GitHub answered no object, so no field can be compared.

7. **A read-back that fails proves nothing, and the write is not sent again.** The read-back runs through `run_gh` with `max_retries=0`, the write's `cwd`, `timeout`, `quiet` and `capture_output`, and no `input`. A rate limit, a 5xx, a timeout or any other non-zero exit of the read-back gives `UNPROVEN`, and the write keeps its failure. This is the rule of the issue: a state that cannot be read cannot prove that a write is absent.

8. **The read-back runs in `_should_retry_attempt`, and it replaces the attempt's result when GitHub applied the write.** `_run_gh_retry_loop` (`src/devops_cli/github/rate_limiter.py:1772`) builds `read_back(clean_args[1:], input=input, cwd=valid_cwd)` once beside `request`, and it passes the read-back and the options that it needs (`cwd`, `timeout`, `quiet`, `capture_output`) to the predicate through `functools.partial`. The predicate already records `backoff` and `server_error` on the attempt. It gains one branch, in a helper, for an attempt whose stderr `is_gh_truncated_reply` and whose read-back is not None. The helper sends the read-back with `run_gh(back.argv, cwd=..., timeout=..., quiet=..., capture_output=..., max_retries=0)` and reads its `verdict`:
   - `APPLIED` gives the attempt a new `CompletedProcess` with return code 0 and, for a PATCH or PUT, the body of the read-back as stdout, and for a DELETE an empty stdout. A DELETE reaches this verdict only through a shape of decision 6. The predicate returns False, so tenacity keeps that attempt and `run_gh` returns it.
   - `NOT_APPLIED` sets `attempt.backoff` from `limiter.retry_delay(None, attempt=retry_state.attempt_number, floor=DEFAULT_GH_SERVER_ERROR_RETRY_FLOOR_SECONDS)` and returns `backoff > 0.0`, as the 5xx branch does. GitHub did not limit the identity, so the wait puts no hold on it, and the read-back already spent its own request on the ledger.
   - `UNPROVEN` returns False and keeps the failure.

   `_GhAttempt` gains `truncated_reply: bool = False`, and one helper gives the log word of an attempt (`Rate limit`, `Server error` or `Truncated reply`) to `_before_rate_limit_sleep` and `_on_rate_limit_exhausted`. One INFO record names the endpoint and the verdict of each read-back. The read-back work sits in its own function, so the predicate stays under the complexity cap of `pyproject.toml`.

9. **A REST POST and a GraphQL mutation never reach the read-back.** `read_back(...)` gives None for a method that is not PATCH, PUT or DELETE and for the `graphql` endpoint, so the predicate falls to its existing rules and the write is sent once. A `gh api` request that carries fields and no method is a POST, so it is covered too.

10. **ADR 0070 supersedes ADR 0065, and the change restates the rules that stay in force.** The new record `docs/adr/0070-retry-a-truncated-reply-after-a-read-back.md` has `status: proposed`, `issue: 9355` and `supersedes: ["0065"]`, and its `Considered Options` restates each rule and each rejected option of ADR 0065 that stays in force: the safe-to-resend set and the 5xx retry of the session and of `run_gh`, the short-last-page rule and the ETag store size, the refusal of a POST or mutation resend, the refusal of PATCH in `src/devops_cli/http/retry.py`, and the refusal of a full last page in the ETag store. It adds this rule and its own rejected options. The same pull request sets `status: superseded` and `superseded-by: ["0070"]` on ADR 0065 and adds the line `2026-12-12: Superseded by ADR 0070.` to its `Status History`; its body keeps its `body-hash`. `uv run devops docs generate` writes the index of `docs/adr/README.md`. No citation of ADR 0065 lives outside `docs/adr/` (`rg -n 'ADR 0065|retry-5xx-on-safe-writes' src tests .github k8s/devops k8s/README.md docs .agents/skills` names only `docs/adr/`), so no citation moves. The record takes `status: accepted` and its `body-hash` when the checks pass, before the archive moves the change folder, because the ADR test refuses a proposed record whose issue has no active change folder.

## Rejected alternatives

- **Send every write again after a truncated reply.** `is_safe_to_resend` (`src/devops_cli/github/request_classifier.py:90-101`) marks a REST POST unsafe, because GitHub may have created what it failed to answer, and a second POST or mutation applies a change twice.
- **Never send a write again and fail the Job.** This is the current defect: `_should_retry_attempt` (`src/devops_cli/github/rate_limiter.py:1686-1698`) resends only a rate limit or a 5xx status, so a safe write that GitHub did not apply is lost.
- **Compare an `updated_at` timestamp with the attempt time.** Clock skew and another edit move the timestamp, so it proves no writer. One GET of the object gives the state that GitHub holds now, and it is read-only.
- **Put the rule in the GitHub session.** `_is_retried` (`src/devops_cli/github/session_transport.py:256-262`) reads an `HTTPException`, and the session decodes JSON in Python, so it never writes the Go text of `gh` that the issue counts.
- **Put the rule in the roadmap store.** The store covers only its own writes (`src/devops_cli/roadmap/stores/github_store.py:828-830`), and the rule must hold for every `gh api` writer. `run_gh` is the one seam of all 51 call sites (`rg -n 'run_gh\(' src/devops_cli --glob '*.py' | grep -v 'def run_gh' | wc -l`).
- **Read back every DELETE path with a GET of the same path.** Some DELETE paths have no GET route. The label removal of the store answers 404 at all times, so the read-back would report a removal that never happened, and a lost write would become a silent success. The shape table of decision 6 limits the read-back to paths with a proved GET route.
- **Read the label list of the issue for a label removal.** `GET repos/<repo>/issues/<n>/labels` and a name check would cover the store's DELETE, but it adds a second comparison rule and one more path for one caller. The label removal keeps its failure, as it does today, and a later issue can add it with a test.
- **Compare only the `-f` and `-F` fields.** The store's issue PATCH sends `--input -` with a JSON body, so the two failures of the issue would stay lost. The comparison reads that body too.
- **Retry the read-back like any read.** A retried read-back multiplies the attempts of one ambiguous write, and a rate-limited read-back means that GitHub is not answering reads now, so the state is unread.
- **Resend with no read-back and trust the write to be idempotent.** A reply that ends early gives no HTTP status, so no caller knows whether the first write was applied.
- **Add a metric or a new exception class for the truncated reply.** The read-back is a request of `run_gh`, so the request counter already counts it, and the INFO record names the outcome. A new error class would change the handling of a caller that must keep the write's failure.
- **Edit the body of ADR 0065 in place.** Its `body-hash` must stay, and `tests/invariants/test_adr_records.py` fails on an edit of an accepted body. The status keys and the `Status History` line are the only allowed change.
- **Change the code only and leave ADR 0065.** Its body states that `unexpected end of JSON input` is not retried (`docs/adr/0065-retry-5xx-on-safe-writes-and-keep-short-last-pages.md:37`), and AGENTS.md rule 8 fixes a document that the change makes wrong in the same pull request.

## Risks / Trade-offs

- **A field that GitHub normalizes differs from the sent text.** → The write goes again with the same values, which sets the same state, and a write is never lost. A PATCH, a PUT and a DELETE have no second effect.
- **Each truncated reply costs one extra core request.** → The read-back is one GET, and only a failed write pays it. The request counter shows it, and no identity hold follows it.
- **A read-back that fails leaves the write unapplied and the Job failed.** → This is the rule of the issue: an unread state proves nothing, and a resend could apply a write twice. The record names the failure, so the operator sees the cause.
- **A DELETE with no shape is not sent again after a truncated reply.** → It keeps its failure, as it does today. The label removal of the store is in this group. A lost removal is better than a reported removal that GitHub never made.
- **The comparison reads the top-level keys only.** → No caller of `run_gh` sends a nested object in a PATCH, a PUT or a DELETE. A new caller that does gets `UNPROVEN` and no resend, and it adds its shape with a test.
- **The read-back of a secret `PUT` (`src/devops_cli/github/secrets.py:255`) gives `UNPROVEN`.** → GitHub answers the metadata of a secret and no value, so no field compares. The write keeps its failure, as it does today.

## Open Questions

- The scaffolded folder is `openspec/changes/9355-retry-a-safe-write-after-a/`, and the design block of the issue names a target path `openspec/changes/9355-truncated-reply-safe-write-retry/specs/...`. The change keeps the scaffolded folder, which the `openspec-validate` hook accepts, and ADR 0070 names the change by `issue: 9355`, so no document names the folder.
- The count of 2 truncated replies of 7 failed writes in the week to 2026-12-09 is the Loki query of the issue body, and this checkout reads no Loki, so it is unverified here. The check after the merge is `uv run pytest tests/github -k "truncated_reply"` on `main`.
