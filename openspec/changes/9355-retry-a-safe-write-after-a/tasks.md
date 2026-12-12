# Tasks

## 1. The classifier of a truncated reply

Kind: behavior. Reads: `src/devops_cli/config/constants.py`, `src/devops_cli/github/error_classifier.py`, `tests/github/test_github_errors.py`. Changes: the same three files.

- [ ] 1.1 Write the failing test of `is_gh_truncated_reply` in `tests/github/test_github_errors.py`. Name it `test_is_gh_truncated_reply_matches_only_the_decode_text`, so that `-k truncated_reply` selects it. It asserts true for `unexpected end of JSON input` and for the same text with a `gh: ` prefix and other case, and false for `gh: Server Error (HTTP 502)`, for `gh: API rate limit exceeded for user ID 1` and for empty stderr.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_errors.py -k truncated_reply`
- [ ] 1.2 Add `CONST_GH_TRUNCATED_REPLY_TEXT` to the gh-output table of `src/devops_cli/config/constants.py`, with the comment that names gh's decode of a reply that ended early, and add `is_gh_truncated_reply(output: str) -> bool` to `src/devops_cli/github/error_classifier.py` over the existing `_says`. Name the new predicate in the module docstring of the classifier, beside `classify_gh_failure`.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_errors.py -k truncated_reply`

## 2. The read-back of a safe write

Kind: behavior. Reads: `src/devops_cli/github/request_classifier.py`, `src/devops_cli/github/read_back.py`, `tests/github/test_github_read_back.py`. Changes: the same three files, of which the last two are new.

- [ ] 2.1 Write the failing tests of `read_back` and `verdict` in `tests/github/test_github_read_back.py`. The cases of `read_back` are: the GET argv `["api", "repos/octo/repo/issues/7"]` for `-X PATCH repos/octo/repo/issues/7 -f title=x`, with `--hostname <host>` added when the write names a host; None for `-X POST`, for a read with no method, for `gh api graphql -f query=mutation { ... }` and for `-X DELETE repos/octo/repo/issues/7/labels/bug`, which has no GET route; the GET argv `["api", "repos/octo/repo/git/ref/heads/topic"]` for `-X DELETE repos/octo/repo/git/refs/heads/topic`; the fields `{"title": "x"}` for `-f title=x`; the fields `{"title": "x", "labels": ["bug"]}` for `--input -` with that JSON body given as `input`; and no comparable field for `-F key=@file`. The cases of `verdict` are: `APPLIED` for a PATCH whose answer holds `{"title": "x"}`, `NOT_APPLIED` for `{"title": "y"}`, `UNPROVEN` for an answer that holds no field of the write, `UNPROVEN` for a read-back that exits 1 with `gh: Server Error (HTTP 502)`, `APPLIED` for a DELETE of `repos/octo/repo/issues/comments/5` whose read-back exits 1 with `gh: Not Found (HTTP 404)`, `NOT_APPLIED` for that DELETE whose read-back exits 0, and `UNPROVEN` for a PATCH whose read-back exits 1 with HTTP 404.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_read_back.py`
- [ ] 2.2 Add `src/devops_cli/github/read_back.py` with `ReadBackVerdict`, `ReadBack`, `read_back`, `verdict` and the table of DELETE shapes, as decisions 2 to 6 of `design.md` give them. Its module docstring states the rule: a safe write is sent again only when the read-back proves that GitHub did not apply it.
  - Verification: `$ uv run pytest -n 4 tests/github/test_github_read_back.py`

## 3. The resend in run_gh

Kind: behavior. Reads: `src/devops_cli/github/rate_limiter.py`, `src/devops_cli/github/error_classifier.py`, `src/devops_cli/github/read_back.py`, `tests/github/test_github_rate_limiter.py`, `tests/roadmap/stores/test_roadmap_github_store_issue_writes.py`. Changes: the same five files.

- [ ] 3.1 Write the failing tests of `run_gh` in `tests/github/test_github_rate_limiter.py`, with `truncated_reply` in each name so that `-k truncated_reply` selects them. Script the write and the read-back as two answers of the `process_fake` fixture: the fake answers with the last matching answer, so register the read-back answer, whose argv is `["gh", "api", "repos/octo/repo/issues/7"]`, after the write's answer. The cases are: `test_run_gh_sends_a_safe_write_again_after_a_truncated_reply` (a PATCH with `-f title=x`, the read-back answers `{"title": "y"}`, the second write answers `{"title": "x"}`, so two writes, one read-back, the second answer returned and `max(clock.waits) >= 1.0`); `test_run_gh_returns_the_read_back_after_a_truncated_reply` (the read-back answers `{"title": "x"}`, so one write, one read-back and `(returncode, stdout) == (0, '{"title": "x"}')`); `test_run_gh_keeps_the_failure_after_a_truncated_reply_whose_read_back_fails` (the read-back exits 1 with `gh: Server Error (HTTP 502)`, so one write and the failure); `test_run_gh_keeps_the_failure_after_a_truncated_reply_whose_read_back_answers_404` (a PATCH, the read-back exits 1 with `gh: Not Found (HTTP 404)`, so one write and the failure); `test_run_gh_returns_success_after_a_truncated_reply_to_a_delete_whose_object_is_gone` (a DELETE of `repos/octo/repo/issues/comments/5`, the read-back exits 1 with HTTP 404, so one write and `(returncode, stdout) == (0, "")`); `test_run_gh_sends_a_delete_again_after_a_truncated_reply_whose_object_is_there` (a DELETE of `repos/octo/repo/issues/comments/5`, the read-back exits 0 with `{"id": 5}`, so two writes); `test_run_gh_sends_a_label_delete_once_after_a_truncated_reply` (a DELETE of `repos/octo/repo/issues/7/labels/bug`, so one call of the fake, no read-back, and the failure with exit 1); and `test_run_gh_sends_an_unsafe_request_once_after_a_truncated_reply`, parametrized over `-X POST repos/octo/repo/issues -f title=x`, over the same endpoint with fields and no method, and over `graphql -f query=mutation { addStar(input: {}) { clientMutationId } }`, which asserts one call of the fake and the failure.
  - Verification: `$ uv run pytest tests/github -k "truncated_reply"`
- [ ] 3.2 Write the failing test of the store's issue PATCH in `tests/roadmap/stores/test_roadmap_github_store_issue_writes.py`, named `test_a_store_issue_patch_is_sent_again_after_a_truncated_reply`. It gives the store a truncated reply to its `gh api -X PATCH repos/<repo>/issues/<n> --input -` write, a read-back that answers the issue with the old title, and a second write that succeeds, and it asserts two writes of the PATCH and the title of the second answer.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/stores/test_roadmap_github_store_issue_writes.py -k truncated_reply`
- [ ] 3.3 Change `src/devops_cli/github/rate_limiter.py` as decision 8 of `design.md` gives it: add `truncated_reply` to `_GhAttempt`, build the read-back in `_run_gh_retry_loop` and pass it to the predicate, add the read-back helper that calls `run_gh` with `max_retries=0`, add the branch of `_should_retry_attempt` for a truncated reply, and add the helper that gives the log word of an attempt to `_before_rate_limit_sleep` and `_on_rate_limit_exhausted`. Extend the docstring of `_should_retry_attempt` with the read-back rule.
  - Verification: `$ uv run pytest tests/github -k "truncated_reply"`
- [ ] 3.4 Run the two suites that hold the retry rule and the writes of the store.
  - Verification: `$ uv run pytest -n 4 tests/github tests/roadmap/stores/test_roadmap_github_store_issue_writes.py`

## 4. The decision records

Kind: documents. Reads: `docs/adr/0065-retry-5xx-on-safe-writes-and-keep-short-last-pages.md`, `docs/adr/README.md`, `tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`. Changes: `docs/adr/0070-retry-a-truncated-reply-after-a-read-back.md` (new), `docs/adr/0065-retry-5xx-on-safe-writes-and-keep-short-last-pages.md`, `docs/adr/README.md`.

- [ ] 4.1 Add `docs/adr/0070-retry-a-truncated-reply-after-a-read-back.md` in the MADR 4 form of `docs/adr/README.md`, with `status: proposed`, `date: 2026-12-12`, `decision-makers: [owner]`, `issue: 9355` and `supersedes: ["0065"]`, a title of at most 10 words, a slug of at most 60 characters, a body of at most 1,000 words and the headings that the `rumdl-adr-template` hook reads from `.rumdl-adr.toml`. Its `Considered Options` restates each rule and each rejected option of ADR 0065 that stays in force, as decision 10 of `design.md` names them, and adds the read-back rule and its own rejected options.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_records.py`
- [ ] 4.2 Set `status: superseded` and `superseded-by: ["0070"]` in `docs/adr/0065-retry-5xx-on-safe-writes-and-keep-short-last-pages.md` and add the line `2026-12-12: Superseded by ADR 0070.` at the end of its `Status History`. Change no other line, so its `body-hash` stays.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_records.py`
- [ ] 4.3 Check that no citation of ADR 0065 lives outside `docs/adr/`. This checkout holds none (`rg -n 'ADR 0065|retry-5xx-on-safe-writes' src tests .github k8s/devops k8s/README.md docs .agents/skills` names only `docs/adr/`), so no file outside `docs/adr/` changes.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_superseded_citations.py`
- [ ] 4.4 Set `status: accepted` and the `body-hash` that `tests/invariants/test_adr_records.py` prints for ADR 0070, when every other task passes, before the change folder is archived.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_records.py`
- [ ] 4.5 Regenerate the ADR index of `docs/adr/README.md` and check the documents that name the retry rule. No other generated document changes.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with `uv run devops openspec archive 9355-retry-a-safe-write-after-a`.
- Pending an agent: run `uv run pytest tests/github -k "truncated_reply"` on the merged `main`, and post in one comment on #9355 the exit status and the number of tests that the filter selects.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`), because the change alters paths under `src/`.
