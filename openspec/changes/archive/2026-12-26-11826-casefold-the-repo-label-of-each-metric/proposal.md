# Proposal

## Why

`repository-names` and ADR 0022 ask for the casefolded `owner/name` as the `repo` label of a metric. The webhook router sends it, but the rows run in `devops roadmap sweep`, and that process sends the text of `service.repos` as it is (#11826). With `Example-Org/App` in the setting, the router and the sweep make two series for one repository, and an alert that joins the two on `repo` finds no pair.

No repository of the setting has a capital letter today, so no series is wrong now.

The senders in `src/devops_cli/roadmap/run.py` are 3 of more than 20: the stage, intake, implement, cleanup, retitle, premise, brain and watch rows, and the counter of the GitHub requests, also send the text of the setting.

## What Changes

- The one function that prepares the labels of each OTLP metric casefolds `repo` and `repository`. Thus each sender, also a later one, gives the correct label.
- The project review and the error budget read `Example-Org/App` with `repo="example-org/app"`. Without this, a review of a repository with capitals finds no series after the change.
- `docs/TELEMETRY.md` names each exported metric, and not only a Service metric.

## Capabilities

### Modified Capabilities

- `repository-names`: the requirement of the `repo` label is for each metric that a process exports, and for the PromQL query of a review.

## Impact

- Code: `src/devops_cli/telemetry/tracer.py`, `src/devops_cli/roadmap/project_review/`.
- A repository that the setting spells with capitals changes its metric series one time, as ADR 0022 says. No alert and no panel pins a `repo` value.
- Only the label changes. The keys in Valkey, the failure ledger, the result lines and the log texts keep the spelling that they have.

## Feasibility

A test of the sweep with one good and one failing row read `Example-Org/App` on five metrics before the change.

## Existing Tool Considered

The alternatives check of the issue found none. The project has `RepoRef.key`, and the change uses the same rule.
