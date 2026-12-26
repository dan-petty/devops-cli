# Design

## Context

A sweep writes few JSON lines: `job_lines_to_stderr` gives the JSON handler to the loggers of the result lines only. The metrics run does not enter `job_lines_to_stderr`, so it writes no JSON line. The warnings and errors of both commands leave the pod only through `OTelLoggingHandler`.

## Decisions

### `repository-names` controls

ADR 0022 and `docs/TELEMETRY.md` agree with it, so `roadmap-service-spans` changes.

### The exported records name the repository

A `repo_scope` alone changes no record of the metrics run, because no JSON handler takes it. So the OpenTelemetry handler gets the same filter as the JSON handler.

### The scope is around the whole work on a repository

The issue names `_sweep_repository`. `keep_going` and `halt_on_refusal` log outside that function, and their lines name a repository in its GitHub spelling. So `_sweep_targets` and `run_metrics_sweep` enter the scope first.

## Rejected alternatives

- **Keep `_repo_span_attributes`.** It gives no attributes for a text that is no `owner/name`. A round never has such a text: `_resolve_roadmap_repo_path` refuses it before the first span.
- **Give the metrics run the JSON handler.** No logger of that handler writes a line in the metrics run.

## Risks / Trade-offs

- **`current_repo` has more readers than the filter.** A model call of a sweep row now sends the repository to the gateway in its spend metadata, and a search of such a row can read the private points of that repository. The other rows do the same.
