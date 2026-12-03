# Design

## Decisions

- **The trusted replies reach the review as a keyword argument**: The round already reads them at
  `src/devops_cli/roadmap/refine/refine.py:4289` as `trusted_replies(store.comments_on(...))` and
  gives them to the proposal request, so the same list reaches the review and the review reads no
  comment of its own. `replies` defaults to an empty tuple, so the calls of `judge` in
  `tests/roadmap/refine/test_roadmap_refine_alert.py` stay as they are.
- **The reply text follows the alert summary in the body**: `judge` builds one body from
  `outside_body` plus the alert summary at
  `src/devops_cli/roadmap/refine/refine_judge.py:102`, and appends a `### Trusted reply` section
  for each reply after it, so one body holds every text that the review reads outside the
  proposal and the alert keeps its place.
- **The proposal paths reach the files of the input through `cited_files`**: `cited_files`
  masks a secret and truncates each path as the stage job does
  (`src/devops_cli/roadmap/stage/stage_verify.py:407`), and `_read` at line 378 stays private. A
  `key_questions` source can carry a `:line` or `:line-line` suffix (as
  `src/devops_cli/ai/tasks/roadmap_refine_reply.md:15` allows and
  `src/devops_cli/roadmap/refine/refine.py:1750` validates), and `_read` checks `is_file()` on the
  raw string, so `judge` strips any trailing `:line` range from non-URL entries of `block_paths`
  and `key_questions` sources before calling `cited_files(source, {"groups": [{"reads": names}]})`.
  The input is the frozen dataclass at line 423, so `replace(given, files=files)` sets the field
  and `of` at line 442 stays as it is. A source that is a URL or no file of the checkout gives no
  entry, which is what `cited_files` does for every plan.
- **The named pull requests are read with the functions of the stage job**: The calls of
  `named_pull_requests` at `src/devops_cli/roadmap/stage/stage_pull_files.py:61` read the numbers
  from the body, each reply body and the JSON text of the proposal, and `pull_request_files` at
  line 71 reads each at its merge commit, so a quote from a pull request file is evidence for the
  review as it is for the stage job. `judge` reads them only when it gets a `pull_reads` callable
  and a number is named, so a test or a run with no named pull request opens no GitHub session.
- **The open types of the review hold 3 types**: A `missing_path` finding names a group that
  creates a file, and a proposal of refine holds no group, so the type cannot hold and it leaves
  `JUDGE_OPEN_TYPES` at `src/devops_cli/roadmap/refine/refine_judge.py:44`. The finding is advice,
  as a `task_order` finding already is.
- **The round passes the pull request read behind the repository name**:
  `pull_reads=None if not repo else session_pull_reads` is the form of the stage planner at
  `src/devops_cli/roadmap/stage/stage.py:3655`, so a run with no repository reads no pull request,
  and `session_pull_reads` at `src/devops_cli/roadmap/stage/stage_overlap.py:124` opens the session
  only on the first read.
- **The result hash covers the full verification payload**: `reviewed_body` at
  `src/devops_cli/roadmap/refine/refine_judge.py:126` serializes `given.payload()` (from
  `src/devops_cli/roadmap/stage/stage_verify.py:504`) with `sort_keys=True`, so `body_hash`
  reflects changes to trusted replies, `files` and `pull_requests` as well as the body and
  proposal.

## Rejected alternatives

- **Let `judge` read the comments of the item itself**: It adds a second GitHub read of the item
  and a second trust rule beside `trusted_replies` at
  `src/devops_cli/roadmap/refine/refine.py:4289`, and the review would read a reply that refine
  did not read and the proposal does not cite.
- **Add a `files` parameter to `VerificationInput.of`**: It changes
  `src/devops_cli/roadmap/stage/stage_verify.py`, which the item keeps unchanged, and
  `dataclasses.replace` sets the field of the frozen dataclass at line 423 with no change there.
- **Add a `groups` field to `RefinementProposal`**: `extra="forbid"` at
  `src/devops_cli/roadmap/refine/refine.py:385` makes the field one more key of the reply schema
  for the model to fill, and a proposal has no task group, so `cited_paths` at
  `src/devops_cli/roadmap/stage/stage_verify.py:366` would read a group that no proposal writes.
- **Read every `key_questions` source as a file**: A source is a path or a URL, and `cited_files`
  at `src/devops_cli/roadmap/stage/stage_verify.py:407` leaves a URL out through `_read`, which
  needs a file inside the checkout.
- **Change the verification prompt so an unsupported fact refuses no item**: The rule of
  `missing_path` at `src/devops_cli/ai/tasks/roadmap_stage_verify.md:9` is right for a stage plan,
  the prompt already reads `pull_requests` at line 5, and the item keeps the prompt unchanged.
