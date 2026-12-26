# Design

## Context

`increment_counter`, `record_gauge` and `record_histogram` of `src/devops_cli/telemetry/tracer.py` prepare the labels with `_sdk_metric_attributes`. No other code gives a label to the OpenTelemetry SDK.

## Decisions

### Casefold the label in `_sdk_metric_attributes`

The issue suggests `metric_repo_value` in the senders of `run.py`. That leaves the raw text in the other senders of the same process, so the acceptance criterion does not hold for each metric. One rule in the one function covers all of them.

The function uses `casefold` and not `metric_repo_value`. The latter gives `other` for a text that is not `owner/name`, for example for a name that `bounded_label` cut. `casefold` changes only the case, so it cannot join two repositories in one series.

### The reader takes the key, not the sender's spelling

A PromQL query of a project review gets the casefolded name: the facts of the catalog, the SLO rows, the stage row and the golden signals. A fact of GitHub or Loki keeps the spelling, because a result line in Loki holds the text of the setting.

### The label `repository` has the same rule

One fact of the catalog reads `devops_cli_dependency_update_oldest_pending_seconds{repository="{repo}"}`. Its sender gives the spelling of GitHub. With one rule for the two labels, the query of the fact also finds that series.

## Risks

- A label `repo` that is not a repository and has capitals loses them. No sender has such a value.
