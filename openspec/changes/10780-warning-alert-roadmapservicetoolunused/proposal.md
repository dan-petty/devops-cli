# Proposal

## Why

The warning alert `RoadmapServiceToolUnused` fired on 2026-12-19 for the tool `read_comment` of the toolset `alternatives`: no row called that tool in 7 days, and the Service made runs with that toolset in that time (#10780). The alternatives check holds the tool at this commit. It offers `read_comment` only when its request gives older job comments as index lines (`src/devops_cli/roadmap/alternatives.py:746-747`), and the merged pull request #9280 that made the offer conditional recorded 0 calls of the tool in 617 alternatives runs and 3,656 requests in the 7 days to 2026-12-09. A run that offers the tool sends a sample of `devops_cli_roadmap_tool_calls_total` with the value 0 for it (`start_run`, `src/devops_cli/roadmap/tool_metrics.py:474-486`, called at `src/devops_cli/roadmap/refine/refine_investigation.py:1095`). The series of the tool then sits at 0 calls and the rule fires, while the alternatives row makes runs.

Cause: the alternatives toolset holds the tool `read_comment`, which no alternatives run calls. Each alternatives run whose request indexes older job comments writes the series of that tool with 0 calls, so `RoadmapServiceToolUnused` fires for it. The change removes the tool from the alternatives toolset.

The change #10048 (merged) of 2026-12-16 left the tool in place: on live Prometheus the last sample of its series was 2026-12-10T02:41:37Z, so the alert was the rest of the old series and would end on 2026-12-17 (`openspec/changes/archive/2026-12-16-10048-warning-alert-roadmapservicetoolunused/proposal.md`). The alert of 2026-12-19 fires on a sample after that date: an alternatives run offered the tool again, and no run called it. Its risk line says that a tool that a run offers rarely can alert again, and a person decides.

## What Changes

- Remove the tool `read_comment` from the alternatives check: delete `AlternativesTools.read_comment` and the two fields that it reads (`comments`, `comments_indexed`) in `src/devops_cli/roadmap/alternatives.py`, the branch of `AlternativesTools.tools()` that adds the tool, the `note` key of the alternatives request and the `_READ_COMMENT_NOTE` text that it holds, and the `comments_indexed` input key of the prepare phase in `src/devops_cli/roadmap/alternatives_phases.py`.
- Keep the window of the job comments as it is: the newest job comments come whole in `job_comments`, and each older one is one index line that holds its `about`, its first line. Without the tool, no run reads a job comment whole in this row. The person replies in `replies` stay whole.
- Add the test that the alternatives check offers no `read_comment` and has no `note` key when older job comments are index lines, and that the other tools of the row stay. Change the request test that names `read_comment` and delete the 3 tests of the conditional tool. Keep `CommentReader` of `src/devops_cli/roadmap/item_comments.py:404` and its 4 tests: the alternatives row is the only row that offers a comment read tool at this commit (`git grep -n "def read_comment" src/devops_cli/` prints `src/devops_cli/roadmap/alternatives.py:705` only), but the request note of the stage row and `docs/roadmap/stage.md:103` still name the tool `read_comment`, which is a defect of another row (#8435 (merged) removed the tool from the registry, `tests/roadmap/test_roadmap_tools.py:104-139`).
- Update the capability `roadmap-alternatives/agent` with a delta: change the requirement "Comment window for alternatives", remove the requirement "Read a job comment in full", and add the requirement "The alternatives check offers no comment read tool". The tools of a run and the request of the check are what the Service does, so the change carries a delta.
- No change to `k8s/devops/monitoring/prometheus-rules-values.yaml`, to `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml` or to `docs/CLUSTER.md`. The fixture holds no `read_comment` case: `git grep -n read_comment tests/fixtures/prometheus_rules/` prints no line, so the rule tests pass with no edit. The rule and its runbook text stay, because the alert name, its thresholds and its action do not change.

Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-alternatives/agent`: the requirement "Comment window for alternatives" no longer names `read_comment`; the requirement "Read a job comment in full" is removed; a new requirement states that the alternatives check offers no tool that reads a comment of the item.

## Impact

- `src/devops_cli/roadmap/alternatives.py`: `AlternativesTools` (`read_comment`, `comments`, `comments_indexed`, `tools()`), the `note` key of `alternatives_request`, `comments_indexed` and `_READ_COMMENT_NOTE`, and the wiring of the check.
- `src/devops_cli/roadmap/alternatives_phases.py`: `SerializedComment` stays for the comment URLs of `PageFetch`, and `AlternativesInput.comments` stays for the same reason; the `comments_indexed` field and the `CommentReader` build go.
- `tests/roadmap/test_roadmap_alternatives.py` and `tests/roadmap/test_roadmap_item_comments.py`.
- `openspec/specs/roadmap-alternatives/agent/spec.md` through this change delta.
- `src/devops_cli/roadmap/item_comments.py` keeps its code: `CommentReader`, `HeldComment`,
  `fit_comments` and the forms of the requests stay.
- No dependency, no setting, no command, no message in `src/devops_cli/lang/`, no prompt text: `src/devops_cli/ai/tasks/roadmap_alternatives.md` names no `read_comment` since #9280.

## Feasibility

**Premise verdict:** holds

Confirmed against the source of this checkout at `origin/main` (`5beca8453`) and `promtool, version 3.17.0` (`promtool --version`).

- The tool is in the alternatives toolset at this commit. `uv run python -c "from devops_cli.roadmap.alternatives import AlternativesTools; print([t.name for t in AlternativesTools().tools()], [t.name for t in AlternativesTools(comments_indexed=True).tools()])"` prints `['search_web', 'deps_dev_package', 'read_adr'] ['search_web', 'deps_dev_package', 'read_adr', 'read_comment']`. `AlternativesTools.tools()` inserts the tool only when `comments_indexed` is true (`src/devops_cli/roadmap/alternatives.py:746-747`), and the check sets that flag from `comments_indexed(job_comments_fit(held))` (`:1965`).
- The 0 sample that keeps the alert alive comes from the offered tool. The check calls `investigate(..., row="alternatives", toolset=TOOLSET_ALTERNATIVES, record_metrics=True)` (`src/devops_cli/roadmap/alternatives.py:1985-1998`), which calls `start_run` for each tool the run offers (`src/devops_cli/roadmap/refine/refine_investigation.py:1090-1095`), and `start_run` sends `devops_cli_roadmap_tool_calls_total` with the value 0 for each name (`src/devops_cli/roadmap/tool_metrics.py:474-486`, docstring at `:12-13`).
- A probe of the rule with `promtool test rules` on the group `roadmap-service-tools` shows the firing window: with the alternatives run histogram at 3 calls a run, the rule fires for `tool="read_comment"` when the last sample of the series is 151 h before the evaluation (6 days), and stays quiet when the last sample is 169 h or 241 h before the evaluation (7 and 10 days). So the alert fires while 2 samples or more of the series lie in the last 7 days, and it stops on its own 7 days after the last alternatives run that offered the tool. The merged pull request #9280 (2026-12-09, commit `16362d8c5`) made the offer conditional and did not remove the tool, so the alert of 2026-12-19 is the same cause.
- The existing tests of the tool pass at this commit: `uv run pytest -n 4 tests/roadmap/test_roadmap_alternatives.py -k "read_comment or tool"` ends with 43 passed. `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml` names no `read_comment` (`git grep -n read_comment tests/fixtures/prometheus_rules/` prints no line), so no fixture case changes.
- No other change folder in `openspec/changes/` (6 folders beside this one) has a delta file in the capability `roadmap-alternatives/agent`: `find openspec/changes -path "*/specs/*" -not -path "*/archive/*" -type f` prints no other file under `specs/roadmap-alternatives/agent/`, and the folder `10714-warning-alert-kubepodphasefailed` touches `roadmap-alternatives/verdicts` and `roadmap-alternatives/run` only. The merged change #10048 of 2026-12-16 fixed the expression of the rule and kept the tool, as the decision 3 of its `design.md` says: on live Prometheus no run offered the tool after 2026-12-10T02:41:37Z, and the alert was the rest of the old series. The alert of 2026-12-19 rests on a later sample, so the cause is live and no merged change removed it. Alertmanager reported `RoadmapServiceToolUnused` as firing when this run started.
- This planning checkout has no Prometheus or homelab credential, so the calls of the row `alternatives` in the 7 days to 2026-12-19 were not read here. The alert text of #10780 gives 0 calls in 7 days, and the merged pull request #9280 gives 0 calls in 617 alternatives runs in the 7 days to 2026-12-09.

## Existing Tool Considered

The alternatives check of 2026-12-19 in the issue body gives verdict `none` and names no open, maintained tool or library that covers this need: the change edits the project's own toolset, its request and one spec. `promtool` 3.17.0 runs the rule tests and `pytest` runs the tests of the alternatives check; both are already in the checks of the repository. The change adds no dependency. Written cost to build, keep and fix this change: under 40 minutes and under 3,000 tokens. Internal code the change deletes: `AlternativesTools.read_comment`, `AlternativesTools.comments`, `AlternativesTools.comments_indexed`, the helper `comments_indexed`, `_READ_COMMENT_NOTE`, the `note` key of `alternatives_request`, `AlternativesInput.comments_indexed`, the `CommentReader` build of the agent phase of the WorkflowTemplate `roadmap-alternatives`, and 3 tests. The `CommentReader` class stays: its 3 lines in `src/devops_cli/roadmap/item_comments.py` are the tool that the request note of the stage row names, and this issue names the alternatives row only.
