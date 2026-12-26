# Tasks

## 1. Write the source dependency of a deferred task part

Kind: behavior. Reads: `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/commit_title.py`, `src/devops_cli/roadmap/task_due.py`, `tests/roadmap/refine/test_roadmap_refine_deferred.py`, `tests/roadmap/test_roadmap_task_row.py`. Changes: `tests/roadmap/refine/test_roadmap_refine_deferred.py`, `src/devops_cli/roadmap/refine/refine.py`.

- [x] 1.1 Write the failing tests first in `tests/roadmap/refine/test_roadmap_refine_deferred.py`. For a deferred part with title `task(eval): check the score` on item #1 in the item repository, follow `test_deferred_candidate_body_has_headings_on_own_lines_with_blank_lines` and assert the complete body lines are `Split from #1.`, a blank line, `## Dependencies`, a blank line, `- #1`, a blank line, then `## Problem`, `## Why deferred` and `## Acceptance criteria` with their text. Assert `body_dependencies(body)` equals `[1]`. Add a test that builds an open item with this body and asserts `open_dependency` returns a reason while #1 is open and returns None after #1 closes with no change to the body, using the `open_dependency` call shape of `src/devops_cli/roadmap/dependencies.py:202` and the in-memory store. Add a cross-repository test that follows `test_deferred_part_in_configured_target_repo_files_there_and_reads_back` with a `task` part in a configured target repository from source `example/roadmap`: assert the body starts with `Split from example/roadmap#1.`, holds `## Dependencies` and `- example/roadmap#1`, and `body_dependencies(body, service_repos=("example/roadmap",))` equals `["example/roadmap#1"]`. Add a test that a `fix(roadmap): ...` deferred part keeps the body from `test_deferred_candidate_body_has_headings_on_own_lines_with_blank_lines` with no `## Dependencies` line. On the base, the task and cross-repository assertions fail because `_deferral_body` writes no dependency section.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_deferred.py` (fails before 1.2, passes after)
- [x] 1.2 Implement the body section in `src/devops_cli/roadmap/refine/refine.py`. Import `CONST_ROADMAP_TASK_TYPE` from `devops_cli.config.constants` and add `_deferral_dependencies(item, part, source_repo)` beside `_deferral_body` (`refine.py:6507`): when `commit_type(_joined(part.title)) == CONST_ROADMAP_TASK_TYPE`, return the block `\n\n## Dependencies\n\n- <ref>` that `_deferral_body` appends after the split line, using `ref_text` with `item.number` when `source_repo` is empty and `f"{source_repo}#{item.number}"` otherwise; return an empty string for another title. In `_deferral_body`, insert that block between the split line and `## Problem` when it is non-empty, and keep the body of a non-task part byte-for-byte unchanged. Do not change `task_due.py`, `dependencies.py`, `commit_title.py` or `messages.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_deferred.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/refine/refine.py tests/roadmap/refine/test_roadmap_refine_deferred.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/refine/refine.py`

## 2. Document the source dependency of a deferred task part

Kind: documents. Reads: `docs/roadmap/refine.md`, `src/devops_cli/ai/tasks/roadmap_refine_reply.md`, `openspec/specs/roadmap-refine/deferred-parts/spec.md`. Changes: `docs/roadmap/refine.md`, `src/devops_cli/ai/tasks/roadmap_refine_reply.md`.

- [x] 2.1 In `docs/roadmap/refine.md:135`, state that a deferred part whose title has the type `task` adds a `## Dependencies` section between the split line and `## Problem`, with `- #<issue>` in the item repository or `- <owner>/<name>#<issue>` for a part in another repository, and that a part of another type has no `## Dependencies` section. In `src/devops_cli/ai/tasks/roadmap_refine_reply.md:28`, add that refine also adds the `## Dependencies` section for a `task` title. Write the prose in ASD-STE100. Do not change `docs/roadmap/task.md`, command help or `CHANGELOG.md`.
  - Verification: `$ uv run devops docs check`

## 3. Integration checks

Kind: other. Reads: `openspec/changes/11481-hold-a-deferred-task-until-its/.openspec.yaml`. Changes: none.

- [x] 3.1 Run the targeted tests, the repository lint target and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_deferred.py tests/roadmap/test_roadmap_task_row.py`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 11481-hold-a-deferred-task-until-its --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 11481-hold-a-deferred-task-until-its` after every task is ticked and the checks pass.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_deferred.py tests/roadmap/test_roadmap_task_row.py` on `origin/main` and post in one comment on #11481 that the deferred task body test passes with its `## Dependencies` section and that the task-row wait test passes.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
