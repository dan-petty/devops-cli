# Design

## Decisions
- Raise `KubernetesLoggingError` on any non-zero `kubectl logs` exit code or empty stdout with non-empty stderr, passing raw stderr inside `details` so `DevOpsCLIError.__init__` masks secrets and bounds detail strings to `CONST_MAX_ERROR_DETAIL_LENGTH` in one place (`src/devops_cli/exceptions/base.py`), and set `err.message` from the bounded/masked detail so `devops k8s logs` prints it on exit 1.
- Refuse namespace-only selectors in Python before calling `run_subprocess` so invalid `kubectl logs -n <ns>` calls never execute.
- Keep `namespace` -> `-n` and other selector keys -> `-l k=v` so unknown pod labels still hit `kubectl` and surface `No resources found` stderr clearly rather than hardcoding an incomplete stream-label blocklist.
- Pass `--tail=-1` when `substring_filters` is non-empty and slice `all_entries[-limit:]` after scanning all lines so `--since` matches are not truncated prior to filtering and the newest `limit` matches are returned.

## Rejected alternatives
- Returning empty entries with a log warning: callers inspecting only `entries` would still misinterpret a failed read as zero matching logs.
- Dropping `kubectl` in favor of `stern`: `stern` is optional and cannot handle LogQL filters or Loki routing.
- Manually slicing stderr at the call site: forbidden by `openspec/specs/command-error-exit/spec.md` and risks splitting masked secret markers.
