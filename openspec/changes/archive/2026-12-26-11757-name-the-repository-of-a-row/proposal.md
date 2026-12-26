# Proposal

## Why

One pod of the Workflow `roadmap-sweep` or `roadmap-metrics` serves all repositories of `service.repos`, so only a span or a log record can name the repository of its work. The worker that did this is gone (#4575), and the two commands do not do it (#11757):

- The spans `service.row`, `service.step` and `service.item` have `service.repo`. `repository-names`, ADR 0022 and `docs/TELEMETRY.md` ask for the three `vcs.*` attributes and forbid `service.repo`. `roadmap-service-spans` asks for `service.repo`.
- The sweep and the metrics run enter no `repo_scope`, so `RepoContextFilter` finds no repository.
- `RepoRef.span_attributes` has one caller, `_repo_span_attributes`, and nothing calls it.
- Three scenarios name the class `RepoWorker`, which does not exist.

## What Changes

- The three spans have `RepoRef.span_attributes` in place of `service.repo`, and `_repo_span_attributes` is deleted.
- The sweep and the metrics run enter `repo_scope` around the work on each repository. The lines that name a failed or halted repository are in the scope too.
- `OTelLoggingHandler` has the `RepoContextFilter` that the JSON handler has.
- The scenarios name `devops roadmap sweep`, `devops roadmap metrics` and the webhook router.

## Capabilities

### Modified Capabilities

- `roadmap-service-spans`: a row span and an item span have the VCS attributes.
- `repository-names`: the requirement names the three kinds of span, and the scenarios name code that exists.
- `roadmap-service-logs`: an exported log record names its repository, as a JSON line does.

## Impact

- Code: `src/devops_cli/roadmap/`, `src/devops_cli/commands/roadmap_jobs.py`, `src/devops_cli/telemetry/logging_bridge.py`, `src/devops_cli/server/service.py`.
- No dashboard, alert or trace query of this repository or of the homelab repository reads `service.repo`. A saved query of a person that does so finds no new span after the release.
- Each other command that enters `repo_scope` also gets the attribute `repo` on its exported records.

## Feasibility

The three tests of `tests/commands/test_roadmap_repository_names.py` failed before the change.

## Existing Tool Considered

The alternatives check of the issue found none. The project has `RepoRef.span_attributes`, `repo_scope` and `RepoContextFilter`, and the change uses them.
