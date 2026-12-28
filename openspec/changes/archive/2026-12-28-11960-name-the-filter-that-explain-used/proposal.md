# Proposal: #11960

## Why

`devops roadmap explain` judges an item with the filter settings of the process that runs it, and the report names no filter. A workstation has the default `roadmap.stage.filter` of `status=ready`, and the Service ConfigMap adds `type=bug` (`k8s/devops/configmap.yaml:250-252`, the owner decision of #11153, closed as completed). For a Ready item of another type the report says `Stage job: yes.`, and the Service never takes the item. The reader then looks for a fault of the Service that does not exist.

A probe of the command on an item with `type/chore` and `status/ready` in this checkout prints `Stage job: yes.` with no filter on any line. With `--filter status=ready --filter type=bug` the same probe prints `Stage job: no. The filter takes type bug. The item has type chore.` So the verdict already names the item value that fails the filter, and only the filter entries and their origin are missing from the report (#11960).

## What Changes

- `devops roadmap explain <issue>` prints one new line that names the entries of the stage filter, the entries of the implement filter, and the origin of the filter: `process settings` when the command took no `--filter`, or `--filter` when it took at least one `--filter` option. The line is in the header block of the report, before the verdicts, so the last lines of the report do not move. The change adds a message, so it has a spec delta.
- `StageFilter.entries()` in `src/devops_cli/roadmap/stage/stage.py` gives the `family=value` entries of a filter, in the order of its families with the values of one family sorted.
- `explain_item` takes `filters_from_option: bool = False`, and `Explanation` holds the entries of both filters and that flag. `explain_cmd` passes `filters_from_option=bool(filters)`.
- The help of `devops roadmap explain` and of its `--filter` option (`src/devops_cli/lang/en/help.py`) says that the command uses the filter of the settings of the process that runs it, and `devops docs generate` writes the matching `docs/CLI_REFERENCE.md` text. The sentence `It uses the filter and the limit that the Service uses for each job.` states the false premise of the issue, so this change corrects it in the same pull request.
- `docs/ROADMAP_WORKFLOW.md` states that `explain` uses the filter of the settings of the process that runs it, and names `--filter` to check an item against the filter of the Service.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-explain`: `devops roadmap explain` prints the entries of the stage filter and of the implement filter with their origin, and the workflow document states the origin of the filter of the command.

## Impact

- Changed source: `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/explain.py`, `src/devops_cli/commands/roadmap_items.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/lang/en/help.py`.
- Generated document: `docs/CLI_REFERENCE.md` (with `uv run devops docs generate`).
- Hand-written document: `docs/ROADMAP_WORKFLOW.md`.
- Tests: `tests/roadmap/test_roadmap_explain.py`, `tests/roadmap/test_roadmap_explain_command.py`.
- No change to the filter of a job, to `parse_filters`, to the verdict of a job, to the ConfigMap or to the Service. No new dependency, setting or network read: the command still reads GitHub and git only. The report gains one line (design D1).

## Feasibility

**Premise verdict:** holds

- The probe of `devops roadmap explain` in this checkout (devops-cli 0.450.0, `uv run pytest -n 4 tests/roadmap/test_roadmap_explain_command.py`, 5 passed, and a throwaway probe test deleted after the run) on a Ready item with `type/chore` and `P2-Medium` printed `Stage job: yes.` and no filter on any line. With `--filter status=ready --filter type=bug` it printed `Stage job: no. The filter takes type bug. The item has type chore.` and `Implement job: no. The filter takes type bug. The item has type chore.`
- `parse_filters` (`src/devops_cli/roadmap/stage/stage.py:254-270`) uses `roadmap.stage.filter` when no option is given, whose default is `("status=ready",)` (`DEFAULT_ROADMAP_STAGE_FILTER`, `src/devops_cli/config/defaults.py:1113`); `parse_implement_filters` (`src/devops_cli/roadmap/implement/implement.py:139-143`) uses `roadmap.implement.filter`, whose default is `("status=ready", "status=planned")` (`src/devops_cli/config/defaults.py:1084`). Neither keeps the origin of the entries, so the report cannot name it now.
- The Service sets both filters in `k8s/devops/configmap.yaml`: `roadmap.stage.filter` holds `status=ready` and `type=bug` (`:250-252`) and `roadmap.implement.filter` holds `status=ready`, `status=planned` and `type=bug` (`:377-380`), from the owner decision of #11153, which the snapshot holds as closed with reason `completed`.
- One pull request; no dependency. The intake comment of the issue records #2911, which asks for other reasons of the same report, as related work; this change leaves those reasons as they are.

## Existing Tool Considered

No external tool covers this. The alternatives check recorded in the issue body gives the verdict `none` with its two searches, and the change adds one line to a report of this repository's own CLI, which no library produces. This change builds the line in existing code. Cost: about 2,000 tokens to build, 500 tokens to keep and fix, and 30 minutes elapsed. Internal code deleted: none.
