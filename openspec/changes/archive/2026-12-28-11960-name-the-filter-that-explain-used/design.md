# Design

## Context

`explain_cmd` (`src/devops_cli/commands/roadmap_items.py:81-95`) builds the stage filter with `parse_filters(filters or ())` and the implement filter with `parse_implement_filters(filters or ())`. Both parsers fall back to a setting when the option list is empty and keep no mark of where the entries came from (`src/devops_cli/roadmap/stage/stage.py:254-270`, `src/devops_cli/roadmap/implement/implement.py:139-143`). `explain_item` receives only the two `StageFilter` objects (`src/devops_cli/roadmap/explain.py:325-336`), and `render_explanation` prints the title, the header block of phase, due jobs and the alternatives retry, then the three job lines, the hold, the onboarding issue, the stop lines, the open sub-issue lines, the effort line and the follow line (`src/devops_cli/roadmap/explain.py:532-586`).

A probe of the command on a Ready item with `type/chore` printed no filter line. The line `Stage job: no. The filter takes type bug. The item has type chore.` with `--filter status=ready --filter type=bug` shows that `StageFilter.mismatch` already names the family, the values the filter takes and the value that the item has (`src/devops_cli/roadmap/stage/stage.py:238-251`), so the verdict needs no change.

## Goals / Non-Goals

**Goals:**

- Print one line with the entries of both filters and their origin.
- Name the origin `process settings` or `--filter`, and nothing else.
- State the origin of the filter in the help of the command and in `docs/ROADMAP_WORKFLOW.md`.

**Non-Goals:**

- Change a filter, a parser, a limit or a verdict of a job.
- Read the ConfigMap or the settings of the Service. The command reads GitHub and git only, and the Service runs in another process with its own settings.
- Change the effort line, the `--limit` option or the help of `--limit`.

## Decisions

### D1: One `Filters` line in the header block

Add the message `explain_filters_line: str = "Filters ({origin}): stage {stage}; implement {implement}."` to `MESSAGES.roadmap` in `src/devops_cli/lang/en/messages.py`, with `explain_filter_origin_process: str = "process settings"` and `explain_filter_origin_option: str = "--filter"`. `render_explanation` appends the line right after the `Due jobs` line and before the alternatives-retry line, inside the header block, so the blank line and the three job lines stay where they are.

The line is not added to the tail of the report: `tests/roadmap/test_roadmap_explain.py:136-137` asserts `lines[-2] == line` for the effort line.

The entries of a filter join with `", "`. An empty entry list renders as `none`, as the `Due jobs` line does (`src/devops_cli/roadmap/explain.py:555`): an empty filter names every item. The line is printed for an item that exists, as the other job lines are; an item that is closed or no item returns early from `explain_item` with an `Explanation` whose default fields give the empty filters, and that report keeps the line with `none` for both filters, which is true of it.

The example line for a workstation is:

`Filters (process settings): stage status=ready; implement status=planned, status=ready.`

### D2: `StageFilter.entries()` names the entries

Add to `StageFilter` in `src/devops_cli/roadmap/stage/stage.py`:

```python
def entries(self) -> tuple[str, ...]:
    """The `family=value` entries of the filter: in the order of its families, with the values of
    one family sorted."""
    return tuple(
        f"{family}={value}"
        for family, labels in self.families.items()
        for value in sorted(label.removeprefix(f"{family}/") for label in labels)
    )
```

The mapping keeps the order in which the entries came, so `--filter status=ready --filter type=bug` gives `("status=ready", "type=bug")` (`src/devops_cli/roadmap/stage/stage.py:263-270`). A family holds a `frozenset`, whose order is not the order of the option, so the values of one family are sorted; for the default implement filter this gives `status=planned, status=ready`.

### D3: The origin is a flag of the command, not a comparison

`explain_item` gains the keyword parameter `filters_from_option: bool = False`, and `Explanation` gains `stage_filter: tuple[str, ...] = ()`, `implement_filter: tuple[str, ...] = ()` and `filters_from_option: bool = False`. `explain_item` fills the entries with `stage_filters.entries()` and `implement_filters.entries()`, and `explain_cmd` passes `filters_from_option=bool(filters)`. `render_explanation` picks `explain_filter_origin_option` when the flag is set and `explain_filter_origin_process` when it is not.

A comparison of the entries with the settings cannot give the origin: with `--filter status=ready` on a workstation the entries equal `roadmap.stage.filter`, and the option that the person typed is then reported as a setting. The other callers of `explain_item` (tests of other roadmap modules) keep the default and report `process settings`, which is what they do.

### D4: The implement line names the entries that the job received

`effort_filter` adds the family `effort` of the effort set to the filter of the implement job (`src/devops_cli/roadmap/implement/implement.py:152-157`). The `Filters` line names the entries before that step, because the effort line of the report already names the effort set and whether the fallback pass applies (`src/devops_cli/roadmap/explain.py:174-189`). A filter that names `effort` shows its entry in the line as given.

### D5: The help of the command states the true origin

`HELP.roadmap.explain` in `src/devops_cli/lang/en/help.py:2462-2478` ends one sentence with `It uses the filter and the limit that the Service uses for each job.` The filter that the command uses is the filter of the settings of this process (or the `--filter` entries), which is the fault that #11960 reports. Replace that sentence with `It uses the filter of the settings of the process that runs it, unless --filter names other entries, and the line Filters names the entries of both jobs and their origin. It uses the limit that the Service uses for each job.` Change the last sentence of `explain_filter` (`src/devops_cli/lang/en/help.py:2483-2487`) from `Without it, each job uses its own default filter.` to `Without it, the stage job uses roadmap.stage.filter and the implement job uses roadmap.implement.filter.` Run `uv run devops docs generate` to write `docs/CLI_REFERENCE.md`. Write the sentences in ASD-STE100 and keep each sentence short.

### D6: The workflow document names the origin

`docs/ROADMAP_WORKFLOW.md:57` describes `devops roadmap explain`. Add to that bullet: `It uses the filter of the settings of the process that runs it, so a workstation and the Service can use different entries. The line Filters names the entries of the stage filter and of the implement filter, and their origin: process settings or --filter. To check an item against the entries of the filter of the Service (k8s/devops/configmap.yaml), pass them with --filter, for example --filter status=ready --filter type=bug.` Name the entries in a code span where the sentence names a command. The command `devops docs check` resolves `devops` command lines and path tokens in hand-written documents, so the sentences name a real command and a real file.

## Rejected alternatives

- **Print the filter of the Service ConfigMap next to the one used.** `explain` reads the clone of the repository and GitHub; the Service reads the settings of its own pod, and a repository's ConfigMap changes the filter (`k8s/devops/configmap.yaml:222-225`). A command that read `k8s/devops/configmap.yaml` would report the entries of one manifest, not the filter of the Service that runs, and would add a read of a file that the verdict does not use. The origin plus `--filter` lets the reader check the filter of the Service, which acceptance criterion 3 of #11960 names.
- **Compare the entries with the settings to infer the origin.** `--filter status=ready` gives the same entries as `roadmap.stage.filter` on a workstation (`src/devops_cli/config/defaults.py:1113`), so the comparison reports `process settings` for entries that a person typed, and the command would need the option list of `explain_cmd` anyway.
- **Two lines, one for each job.** The issue asks for one line with both filters and their origin, and the report already has one line for each job, one for the effort set and one for the hold; a second and third line add noise for two values that share one origin.
- **Name the origin `config` and `command line`.** A workstation and the Service both read a config, so `config` does not say which one; `--filter` is the literal option of the command (`src/devops_cli/commands/roadmap_items.py:61-63`).
- **Change the stage verdict to say `no` when the Service filter excludes the item.** The verdict of the job is the verdict of `read_stage_selection` for the filter that the command holds (`src/devops_cli/roadmap/explain.py:147-171`). A verdict over another filter would mix two filters in one report and would need the ConfigMap, which is no input of the command.

## Risks / Trade-offs

- The line adds one line to every report. It sits in the header block, so an assertion on the last lines of the report stays true (`tests/roadmap/test_roadmap_explain.py:136-137`).
- The origin `process settings` is true of the process that runs the report; a person on a workstation and a pod of the Service can read different entries for the same item. The line states this and the document tells the reader to use `--filter`, which is the point of #11960.
- `docs/CLI_REFERENCE.md` is generated: the commit holds the output of `uv run devops docs generate`, and `uv run devops docs check` fails when the two disagree (`CONTRIBUTING.md`).

## Open Questions

None.
