# Proposal: #9794

## Why

#9794: the pull request #9464 (pydantic-ai 2.81.0 and pydantic-ai-harness 0.81.0) kept a branch for `WarnNearLimits` in `windowed`. `Coder` of harness 0.81.0 holds no `WarnNearLimits` leaf, so the branch never runs. The pull request also added a test of the branch with a made-up leaf, and a sentence in the knowledge base page `pydantic_ai_harness.md` that says that the project swaps `WarnNearLimits`. That sentence is false.

The same pull request is a Renovate pull request that an agent pushed product code to. It had no draft stage and no review, and Renovate merged it 6 minutes after the last push. The squash commit kept the old `chore(deps)` title and the Renovate body, so the changelog of 0.342.3 has no line for the code, and the lines `Closes #9757` and `Closes #9762` were lost. No document says what to do when a Renovate pull request needs product code.

## What Changes

- `src/devops_cli/roadmap/phases/agent.py`: `windowed` handles only `FallbackWindowThreshold`. The branch and the import of `WarnNearLimits` go.
- `tests/roadmap/phases/test_roadmap_phase_agent.py`: the test `test_the_window_of_the_task_reaches_the_warning_of_the_limits` and the import of `WarnNearLimits` go.
- `src/devops_cli/ai/knowledge_base/devops_cli/libraries/pydantic_ai_harness.md`: item 3 of section 4 drops the clause about `WarnNearLimits`.
- `docs/SDLC.md`: one rule in "Automated Dependency Updates" for a Renovate pull request that needs product code: do not push to `renovate/*`, and open your own draft pull request with the pin changes, the code change, a `fix(deps)` title and one `Closes` line.
- No behavior changes, so the change carries no spec delta and the pull request has a `refactor` title.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- No run of a roadmap agent changes: the removed branch never ran with harness 0.81.0.
- A reader of the knowledge base page no longer reads that the project swaps `WarnNearLimits`.
- An agent that meets a red Renovate pull request reads what to do.

## Feasibility

Read on 2026-12-13 (pydantic-ai-harness 0.81.0, pydantic-ai 2.81.0):

- `Coder().visit_and_replace(...)` visits these leaves: `DetectLoops`, `RequireWorkspace`, `_CoderGuidance`, `FileSystem`, `Shell`, `RepoContext`, `SubAgents`, `FallbackWindowThreshold`, `ClearToolResults`, `_BoundToolOutputs`, `RepairToolArguments`, `_ReportExhaustedRetries`, `WrapUpAtLimits`, `_DefaultCaching` and `_SetToolStrict`. None is a `WarnNearLimits`.
- The source of `Coder` does not name `WarnNearLimits`. Only `compaction/_warn_near_limits.py` and the two `__init__.py` files of the package do.
- `grep -rn WarnNearLimits src tests` finds only the import, the branch, the made-up test and the knowledge base sentence.
- The repository squashes with the title of the pull request (`squash_merge_commit_title` is `PR_TITLE`), but the squash commit of #9464 is `chore(deps): update pydantic-ai (#9464)` while its title was `fix(deps): update pydantic-ai (minor)` for the last 6 minutes. So the title that Renovate set when it turned on auto-merge reached the commit.
- The job `Check that a Hidden Type Ships No Runtime Code` of `.github/workflows/pr-checks.yml` tests a title against the changed paths, and it passed on the new title. A check of the final commit cannot run before the merge.

## Existing Tool Considered

- The check of the title against the changed paths exists (#5224), so no check is built.
- GitHub auto-merge and Renovate already open and merge pull requests. The rule asks agents to use the ordinary draft pull request, which holds `devops pr` and the review, in place of a new tool.
