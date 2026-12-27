# Design

## Context

`keep_going` writes one record for each failed part of a run. The text has three forms that the alert can mean:

| Case | Text | Stream |
| :--- | :--- | :--- |
| A row failed | `The row <row> of <repo> failed, and the run goes on: <error>` | `roadmap-sweep` |
| A refused identity or a dead `valkey-roadmap` ended the run | `The row <row> of <repo> ended the run early: <error>` | `roadmap-sweep` |
| The metrics run failed (row `metrics`) | `The metrics of <repo> failed, and …` or `… ended the run early: <error>` | `roadmap-metrics` |

## Decisions

### One query for the three forms

The issue suggests `{service_name="roadmap-sweep"} | repo="<repo>" |= "The row <row> of"`. This finds no record for the row `metrics`, which has its own pod and its own text. The line `The row <row> of <repo> has <n> items in its queue` starts with the same words. The sweep does not export it today, because its level is `INFO`, but a lower log level would. The new query reads the two streams, and its text ends with `(failed|ended)`.

### The repository comes from the attribute

The filter `repo="<repo>"` reads the attribute of the record and not the text. The attribute is the casefolded name (#11757), and so is the label of the alert (#11826). The text keeps the spelling of the setting.

### The alert tables name Loki for these records

The pod log of a sweep holds only the loggers of `_LINE_LOGGERS` (`src/devops_cli/roadmap/job_result.py`) and the last error of the command. Each other `WARNING` or `ERROR` record leaves only through the OpenTelemetry handler. So a table row that needs such a record names a Loki query. The last error of a sweep names the failed rows, but it can leave out their errors.

## Live proof

Read-only queries against the Loki of the cluster, from 2026-12-14 00:00 to 2026-12-27 00:00 UTC. `<row query>` is `{service_name=~"roadmap-sweep|roadmap-metrics"} |~ "^The (row )?<row> of [^ ]+ (failed|ended)" | repo="<repo>"`.

| Query | Row and repository | Records | With the error |
| :--- | :--- | ---: | ---: |
| `{namespace="devops"} \| json \| repo="<repo>" \| row="<row>"` (old) | `implement`, first repository | 0 | 0 |
| `<row query>` | `implement`, first repository | 2 | 2 |
| Old query | `implement`, second repository | 0 | 0 |
| `<row query>` | `implement`, second repository | 2 | 2 |
| Old query | `metrics`, third repository | 0 | 0 |
| `<row query>` | `metrics`, third repository | 1 | 1 |
| `{namespace="devops", container!="service"} \|= "the run goes on"` (pod log) | all | 0 | 0 |
| `{namespace="devops", container!="service"} \|= "rounds in a row"` (pod log) | all | 0 | - |
| `{service_name="roadmap-sweep"} \|= "rounds in a row" \| repo="<repo>"` | `implement`, fourth repository | 1 | 1 |

The records have the two texts of a failed row and the text of a metrics run. The filter `repo` already finds them, because `keep_going` gives the attribute itself.

## Risks

- An error in the code before `keep_going` has no such record, and then the query finds nothing. No row is counted in this case, so the alert does not fire.
