# Proposal: the review of refine reads the input that refine read

## Why

#8182: the review of a refine proposal for an item that a bot opened gets the issue body and the
proposal only. Refine writes the proposal from the trusted replies, the cited files and the pull
requests that it read. So the review calls a true fact unsupported and refuses the item.

The result lines of the 7 days to 2026-12-03 06:55Z hold 31 reviews and 21 refusals. 10 of the 21
hold only findings that come from the missing input or from the rule of a task group, and 2 more
are unsure. 4 items used their 3 tries and hold `refine.next_step` `failed`. The cause is older than
this week: #4843 measured 14 of 31 refusals with the same cause on 2026-11-11.

## What Changes

- `judge` of `src/devops_cli/roadmap/refine/refine_judge.py` adds the text of each trusted reply
  that refine read to the body of the verification input, as it adds the code-scanning alert
  summary now.
- `judge` fills the `files` of the input with the start of each repository file that `block_paths`
  and the sources of `key_questions` name, stripping any trailing line range and reading them with
  `cited_files`.
- `judge` fills `pull_requests` with the changed files of each pull request that the body, the
  replies or the proposal name, read with `named_pull_requests` and `pull_request_files`.
- `JUDGE_OPEN_TYPES` holds the 3 types `false_premise`, `ignores_existing_code` and
  `spec_delta_wrong`, so a `missing_path` finding is advice: a proposal of refine holds no task
  group.
- The round in `src/devops_cli/roadmap/refine/refine.py` gives `judge` the trusted replies of the
  item and the pull request read.
- `docs/roadmap/refine.md` says what the review reads.

The review still writes its verdict, its result line and its job record as it does now, and the
stage verifier and its prompt stay as they are: the input field `pull_requests` and the rule of a
named pull request are in both. The behavior of the Service changes, so the change carries a spec
delta of the capability `roadmap-refine/review`.

The change fits one pull request.

## Capabilities

`roadmap-refine/review`: the review reads the trusted replies, the cited files and the named pull
requests, and a `missing_path` finding refuses no item.

## Impact

- The review reads more input: the body holds the trusted replies, `files` holds the cited files,
  and `pull_requests` holds the files of each named pull request.
- A `missing_path` finding is advice and refuses no item, so a bot item with no real finding
  reaches Ready in the round that the review approves it.
- The `body_hash` of a `refine_judge` result line covers the input that the review read.
- The round reads a pull request on GitHub only when the item or the proposal names one, and reads
  no comment that refine did not read.

## Feasibility

The premise holds on the base commit `c303919b7`, which is `origin/main`, and the lines of the
issue hold at that commit. The probe of the item read the staging commit and gave these lines:

- The path `src/devops_cli/roadmap/refine/refine_judge.py` is a file of the staging commit.
- `VerificationInput` defines no field `of` in `src/devops_cli/roadmap/stage/stage_verify.py`.
- The path `src/devops_cli/roadmap/stage/stage_verify.py` is a file of the staging commit.
- The path `src/devops_cli/roadmap/refine/refine.py` is a file of the staging commit.
- The path `src/devops_cli/ai/tasks/roadmap_stage_verify.md` is a file of the staging commit.
- The path `refine_judge.py` is no file at the root of the staging commit. These files of the
  commit are candidates: `src/devops_cli/roadmap/refine/refine_judge.py`. No commit in the history
  deleted or renamed it.

- `git grep -n "JUDGE_OPEN_TYPES\|MISSING_PATH\|pull_requests\|replies" -- src/devops_cli/roadmap/refine/refine_judge.py` printed 4 lines of that file: `JUDGE_OPEN_TYPES` at lines 7, 44 and 122, and `DefectType.MISSING_PATH` at line 46. No line of the file holds `pull_requests` or `replies`, so the call of `VerificationInput.of` at line 114 passes neither, and `open_findings` at line 122 holds `MISSING_PATH` open.

`of` is the classmethod at `src/devops_cli/roadmap/stage/stage_verify.py:442` and not a field, and
it reads the files with `cited_files(source, plan)` at line 468. `cited_paths` at line 366 reads
`plan["groups"]`, and `RefinementProposal` at `src/devops_cli/roadmap/refine/refine.py:384` holds no
`groups` key: `git grep -n "block_paths\|key_questions" -- src/devops_cli/roadmap/refine/refine.py`
gives `key_questions` at line 389 and `block_paths` at line 396, and no `groups`. So the `files` of
the review is empty for every refine proposal.

`src/devops_cli/ai/tasks/roadmap_stage_verify.md` line 9 calls a file that no earlier group creates
a `missing_path`, and line 5 already reads each `pull_requests` entry of the input. The prompt
needs no change: the fix is to fill the input that it already reads.

The first checks of the implementation against the real system, each with its command:

- `uv run devops ci test tests/roadmap/refine/test_roadmap_refine_judge_input.py` runs the new
  cases on the base and fails: the body holds no reply, `files` is empty and `pull_requests` is
  empty.
- `uv run devops ci test tests/roadmap/refine` runs the whole refine suite and passes.
- `git diff --stat origin/main -- src/devops_cli/roadmap/stage/stage_verify.py src/devops_cli/ai/tasks/roadmap_stage_verify.md`
  prints no line.

## Existing Tool Considered

The alternatives check of the issue body records the verdict `none` with no tool, and the search
lines of the check hold no library. No open, maintained tool or library covers this need: the need
is the input of one internal verification call, and a check that grounds a model claim in its
sources lives inside this repository, beside the prompt that reads it.

The change builds no tool and deletes no internal code. It reuses `cited_files` of
`src/devops_cli/roadmap/stage/stage_verify.py`, `named_pull_requests` and `pull_request_files` of
`src/devops_cli/roadmap/stage/stage_pull_files.py`, and `session_pull_reads` of
`src/devops_cli/roadmap/stage/stage_overlap.py`, so its own cost is 2 files of about 60 lines and
no new test fixture of the GitHub client.
