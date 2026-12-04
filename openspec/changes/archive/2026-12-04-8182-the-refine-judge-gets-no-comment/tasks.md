# Tasks

## 1. The review reads the replies, the proposal files and the named pull requests

Kind: behavior. Reads: `src/devops_cli/roadmap/stage/stage_verify.py`, `src/devops_cli/roadmap/stage/stage_pull_files.py`, `src/devops_cli/roadmap/refine/refine.py`, `tests/roadmap/refine/test_roadmap_refine_alert.py`, `tests/roadmap/stage/test_roadmap_stage_pull_files.py`. Changes: `src/devops_cli/roadmap/refine/refine_judge.py`, `tests/roadmap/refine/test_roadmap_refine_judge_input.py` (new).

New lines: `tests/roadmap/refine/test_roadmap_refine_judge_input.py` 240

- [x] 1.1 Write `tests/roadmap/refine/test_roadmap_refine_judge_input.py` with one case for each input of the review of `src/devops_cli/roadmap/refine/refine_judge.py`. The cases are: an item with one trusted reply, whose verification body holds the text of that reply; a proposal whose `block_paths` and whose `key_questions` `sources` (both bare paths and `path:line` citations) name a file of the source tree, whose `files` holds the text of that file; a body that names `PR #123` with a client that returns its files, whose `pull_requests` holds the entry of 123; a `refine_judge` result line whose `body_hash` changes when `files` or `pull_requests` changes; one `missing_path` finding and one `task_order` finding, each with no other finding, whose verdict is `approved`; and one `false_premise` finding, whose verdict is `refused`. The module builds the pull request clone as `tests/roadmap/stage/test_roadmap_stage_pull_files.py` does, and the cases of the reply, of the files, of the pull requests, of `body_hash` and of the `missing_path` finding fail on the base.
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_judge_input.py` fails on the base
- [x] 1.2 In `src/devops_cli/roadmap/refine/refine_judge.py`, take `replies` and `pull_reads` as keyword arguments of `judge`, append a `### Trusted reply` section with the text of each reply after the alert summary of the body, and pass `pull_requests` to `VerificationInput.of` from the numbers that the body, the replies and the proposal name. Strip any trailing `:line` range from non-URL paths in `block_paths` and `key_questions` `sources`, set `files` on the input that `of` returns with `cited_files`, serialize `given.payload()` for `reviewed_body`, and hold `false_premise`, `ignores_existing_code` and `spec_delta_wrong` in `JUDGE_OPEN_TYPES`.
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_judge_input.py` passes

## 2. The round gives the review the replies and the pull request read

Kind: behavior. Reads: `src/devops_cli/roadmap/refine/refine_judge.py`, `src/devops_cli/roadmap/stage/stage_pull_files.py`, `tests/roadmap/refine/test_roadmap_refine_trust.py`, `tests/roadmap/refine/test_roadmap_refine_alert.py`. Changes: `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/stage/stage_pull_files.py`, `tests/roadmap/refine/test_roadmap_refine_trust.py`.

- [x] 2.1 Write two cases in `tests/roadmap/refine/test_roadmap_refine_trust.py`. The first is a round of an item of the bot that holds one trusted reply, whose request to the review holds the text of that reply. The second is a round whose review refuses, whose job record holds `refine.next_step` `retry` and `refine.tries` `1`, so the reply of the review changes no refusal. The case of the reply fails on the base, where the round gives the review no reply.
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_trust.py` fails on the base
- [x] 2.2 In `src/devops_cli/roadmap/refine/refine.py`, give `judge` the trusted replies of the item as `replies=comments` and the pull request read as `pull_reads=None if not repo else session_pull_reads` at the call of `review` in `_refine_item`, and import `session_pull_reads` from `devops_cli.roadmap.stage.stage_pull_files` beside the local import of `judge` of that block.
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_trust.py` passes

## 3. The refine page says what the review reads

Kind: other. Reads: `src/devops_cli/roadmap/refine/refine_judge.py`, `docs/roadmap/refine.md`. Changes: `docs/roadmap/refine.md`.

- [x] 3.1 Say in `docs/roadmap/refine.md` that the review reads the issue, the proposal, the trusted replies of the item, the repository files that the proposal cites and the files of each pull request that they name, and that a `missing_path` finding refuses no item.
  - Verification: `$ uv run devops ci docs`

## Criteria

- Group 1: A test gives `judge` an item with one trusted reply. The body of the verification input holds the text of the reply.
- Group 1: A test gives `judge` a proposal whose `block_paths` names a file of the source tree. The input `files` holds the text of that file.
- Group 1: A test gives `judge` a body that names a pull request and a client that returns its files. The input `pull_requests` holds the entry of that pull request.
- Group 1: A test gives the judge a reply of the model with one `missing_path` finding and no other finding. The verdict is `approved`.
- Group 1: A test gives the judge a reply with one `false_premise` finding. The verdict is `refused`, as before.
- Group 2: `git diff --stat origin/main -- src/devops_cli/roadmap/stage/stage_verify.py src/devops_cli/ai/tasks/roadmap_stage_verify.md` prints no line.
- Group 2: `uv run pytest tests/roadmap/refine` passes.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r c303919b74a2df8352d52f6f8d140e0c2b95bb85..HEAD).
