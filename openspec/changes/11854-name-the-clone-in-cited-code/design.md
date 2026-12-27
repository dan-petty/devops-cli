# Design

## Context

See proposal.md - Why. `generate_consolidated_report` calls `record_cited_code` with `find_repo_root(self.target_dir)` (`src/devops_cli/ai/review/pipeline.py:3280-3284`). `cited_code` uses that one path as both the boundary and the root: it rejects a file outside it, then sets `project=main_checkout_of(root).name` and `file=resolved.relative_to(root).as_posix()` (`src/devops_cli/ai/review/cited_code.py:25-51`). For a workspace target that path is the workspace, so every finding, including one in `repos/owner/name/runner.py`, records the workspace name and the path from the workspace. `_resolve_file_path` already returns the resolved path of the cited file (`src/devops_cli/ai/review/pipeline.py:2221-2240`), and `nearest_checkout` gives the nearest directory holding `.git` (`src/devops_cli/core/repo.py:444-446`).

## Goals / Non-Goals

**Goals:**

- Resolve the repository checkout root of each cited file separately.
- Name the clone of each finding in a workspace review and give the file path relative to that clone.
- Keep the reviewed checkout root as the boundary of files a review can cite, and keep the single-repository result.

**Non-Goals:**

- Change `find_repo_root`, `nearest_checkout`, `main_checkout_of` or the review target selection.
- Change finding locations, the `CitedCode` schema, report rendering or secret masking.
- Change which files a review reads or scans.

## Decisions

### D1: Resolve the cited file's checkout root inside `cited_code`

`cited_code` keeps `checkout` as the reviewed checkout root and checks `resolved.is_relative_to(checkout.resolve())` first (`src/devops_cli/ai/review/cited_code.py:33-35`). After reading the excerpt, it chooses the file root as the nearest checkout of `resolved.parent` when that checkout lies inside the reviewed checkout, and the reviewed checkout root otherwise. It sets `project=main_checkout_of(file_root).name` and `file=resolved.relative_to(file_root).as_posix()`.

- For a workspace target, `checkout` is the workspace. `nearest_checkout` on `workspace/repos/owner/name/runner.py` returns the clone, so the finding names `name` and `runner.py`. A second clone gives its own root, so the two findings do not share one root.
- For a review of one clone, `checkout` is the clone and the nearest checkout is the same clone. For a linked worktree, `checkout` and the nearest checkout are the worktree root; `main_checkout_of` still gives the main clone name and `file` stays relative to the worktree (`src/devops_cli/core/repo.py:324-333`).
- For a plain test folder or project with `pyproject.toml` and no `.git`, `nearest_checkout` gives no checkout inside the reviewed checkout, so the root stays the reviewed checkout and existing behavior holds.

The pipeline does not change: `record_cited_code` already receives the resolved path from `_resolve_file_path` (`src/devops_cli/ai/review/pipeline.py:2221-2240,3280-3284`), and `cited_code` is the one place that derives project and file from it.

### D2: Keep the reviewed checkout as the boundary

The boundary check stays on the `checkout` argument. A file outside the reviewed checkout records no cited code, as `tests/ai/review/test_cited_code.py:54-62,69-96` asserts for a file outside the tree. The per-file root is only chosen for a file already inside that boundary.

## Rejected alternatives

- **Use `find_repo_root` on each cited file.** `find_repo_root` treats `pyproject.toml` as a root marker (`src/devops_cli/core/repo.py:43-59`), and 4 of the 5 `pyproject.toml` files in the checkout are under `tests/fixtures/` (`git ls-files '*pyproject.toml'`). A finding in a fixture or nested package would name that folder, not the repository that holds it. `nearest_checkout` uses `.git`, so a nested `pyproject.toml` in one repository keeps the repository root.
- **Resolve the root in `generate_consolidated_report` and pass it to `record_cited_code`.** `record_cited_code` is also called directly by `tests/ai/review/test_cited_code.py:67` and `tests/review/test_review_syntax_masking.py:81`, and it already receives each resolved file path. A second root argument spreads the rule across the pipeline and the helper.
- **Use the per-file root as the boundary too.** Then a file outside the reviewed checkout would be accepted because `nearest_checkout` returns a directory that contains the file. The existing outside-file assertion (`tests/ai/review/test_cited_code.py:54-62,69-96`) would fail.
- **Keep one root from `target_dir` and special-case `repos/` in the pipeline.** One root cannot name two clones in one report. The probe in the proposal shows the current workspace target records `project='workspace'` and `file='repos/owner/name/runner.py'`.

## Risks / Trade-offs

- A workspace review of a file directly in the workspace folder, not in a clone, keeps the workspace name and workspace-relative path. The workspace is the git checkout that holds that file.
- A clone with no `.git` directory (only `pyproject.toml`) inside a workspace resolves to the workspace under this rule, because no nested checkout exists. Real clones and the issue's reproduction have `.git`.
- `nearest_checkout` walks parent directories and reads their file system entries; it starts no subprocess and reads no file contents.

## Open Questions

None.
