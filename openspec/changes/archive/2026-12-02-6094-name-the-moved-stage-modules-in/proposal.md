# Proposal

## Why

The readiness check compares the changed files of a pull request with `STAGE_CHANGE_TRIGGER_PATHS` by equal name. That set names the six stage modules at their old paths, so a pull request that changes only a stage check gets no `stage_eval` blocker. The change names each module at its path in the stage package, and a test holds the set to the files of the checkout (#6094).

## What Changes

- Replace the six old stage module paths in `STAGE_CHANGE_TRIGGER_PATHS` of `src/devops_cli/github/merge_readiness.py` with their paths in the stage subpackage, and keep the stage prompt path.
- Point the three stage eval tests of `tests/github/test_merge_readiness.py` at the new paths.
- Add `test_stage_eval_blocker_for_a_change_of_only_stage_paths` and `test_each_stage_change_trigger_path_names_a_file` to `tests/github/test_merge_readiness.py`, and build each path of the census test from the repository root that the support package gives.
- Change the `pr-merge-readiness` requirement `A stage change states its eval evidence` so its text and its scenarios name the new paths, and add the requirement `Every stage change trigger path exists`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `pr-merge-readiness`: Every stage change trigger path exists, A stage change states its eval evidence

## Impact

- Code: `src/devops_cli/github/merge_readiness.py`
- Tests: `tests/github/test_merge_readiness.py`

## Feasibility

- `probes` says, word for word: The path `src/devops_cli/roadmap/stage_change.py` is no file at the root of the staging commit. These files of the commit are candidates: `src/devops_cli/roadmap/stage/stage_change.py`. Commit bff2f14fd 2026-11-06 refactor(roadmap): group the job modules in subpackages (#3897) deleted or renamed it. That module now begins `The change that the stage job writes (#2654): the reply of the model, the files of the OpenSpec`.
- `probes` says, word for word: The path `stage_form.py` is no file at the root of the staging commit. These files of the commit are candidates: `src/devops_cli/roadmap/stage/stage_form.py`. No commit in the history deleted or renamed it. That module now begins `The form of the tasks, the commands and the new test files of a plan (#3015, #3255).`
- `probes` says, word for word: The path `stage_paths.py` is no file at the root of the staging commit. These files of the commit are candidates: `src/devops_cli/roadmap/stage/stage_paths.py`. No commit in the history deleted or renamed it. That module now begins `The paths of a plan against the files of the staged commit (#3010).`
- The other three moved modules live in the stage package too: `src/devops_cli/roadmap/stage/stage_criteria.py:1:The requirement lines and acceptance criteria of an issue against the lists of a plan`, `src/devops_cli/roadmap/stage/stage_eval_gates.py:1:The deterministic gates of the stage job, and the replay of a recorded plan through them` and `src/devops_cli/roadmap/stage/stage_move.py:1:A move of a set of modules by name prefix, and the check that it covers the set`.
- `read_file` of the readiness module shows the stale set: `src/devops_cli/github/merge_readiness.py:548:STAGE_CHANGE_TRIGGER_PATHS: frozenset[str] = frozenset(` holds the prompt path and the six old module paths, from `src/devops_cli/github/merge_readiness.py:550:"src/devops_cli/ai/tasks/roadmap_stage_change.md",` to `src/devops_cli/github/merge_readiness.py:556:"src/devops_cli/roadmap/stage_move.py",`.
- The set has 7 members: the prompt path and the six old module paths. I restrict each of the six module paths to its path in the stage package, and I allowlist the prompt path because a change of the prompt moves the live score. No member is removed, so the count stays 7.
- The comparison is by equal name, so an old path matches no changed file: `src/devops_cli/github/merge_readiness.py:605:(entry.filename for entry in changed.files if entry.filename in STAGE_CHANGE_TRIGGER_PATHS),`.
- Three tests of `tests/github/test_merge_readiness.py` name an old path, for example `tests/github/test_merge_readiness.py:216:github.files({"filename": "src/devops_cli/roadmap/stage_change.py", "status": "modified"})`, so the group moves each of them to the new path.
- The census test builds each path from `tests/support/paths.py:21:REPO_ROOT: Final[Path] = TESTS_ROOT.parent`, because the tree check allows a read of `__file__` only under the support package: `tests/gate/tree_checks/module_independence.py:20:_SUPPORT = _TESTS / "support"`.
- The census test asserts that a file sits at each path of `STAGE_CHANGE_TRIGGER_PATHS` under `REPO_ROOT`, so a test reaches that result offline with no network.
- `assess_merge_readiness` needs a client of GitHub in production; the group test gives `GitHubApiFake` and `ProcessFake`, so the verdict reaches no network, no cluster and no real pull request.
- The census test reads `Path.is_file` under `REPO_ROOT`, which needs a checkout of the repository, and no client and no network.
- The verify command `uv run devops ci test tests/github/test_merge_readiness.py` runs `uv`, `devops` and `pytest` from the image, needs no `NOT_IN_RUNNER` program and no network, and the pod runs with `readOnlyRootFilesystem: true`, `capabilities.drop: ALL` and `allowPrivilegeEscalation: false`.
- The first checks are `uv run devops ci test tests/github/test_merge_readiness.py` for the group and `uv run devops openspec check` for the delta.
- The context lists no `overlaps`, no `metric_senders` and no `issue_dependencies`, so the plan gives no dependency entry.
- `find_issues` for the trigger set name lists only this item, and `read_issue` shows #6521 closed, so no open dependency holds this item.

## Existing Tool Considered

No open, maintained tool covers a stale in-repo trigger set. The alternatives check of the issue found only path-pattern matchers and CI path filters, and each runs outside the readiness check. The change edits one project constant and its tests. Written cost to build, keep and fix this code: about 4000 tokens and about 15 minutes elapsed.

## Dependencies

None.
