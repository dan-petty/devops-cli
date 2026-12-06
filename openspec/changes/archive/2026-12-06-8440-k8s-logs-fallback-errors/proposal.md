# Proposal: #8440

## Why
When no Loki URL is set or Loki is unreachable, `devops k8s logs --query` and the `k8s_logs` MCP tool fall back to `kubectl logs` via `execute_kubectl_logql` (`src/devops_cli/k8s/logql.py`). Four defects cause failed or incomplete fallback reads to silently report `No log entries matched query (source: k8s_fallback)`:
1. Non-zero exit codes from `kubectl logs` are ignored and return `entries=[]`.
2. Exit code 0 with empty stdout and non-empty stderr (such as `No resources found`) returns `entries=[]`.
3. Namespace-only selectors run `kubectl logs -n <ns> --tail=<limit>` with no pod or `-l`, which `kubectl` rejects.
4. Queries with `|=` filters pass `--tail=<limit>` before filtering in Python, dropping earlier matches inside `--since` and keeping the oldest matches rather than the newest `<limit>` matches.

## What Changes
- Validate fallback selectors in `execute_kubectl_logql`: raise `KubernetesLoggingError` before invoking `kubectl` when the selector has no `pod` and no label other than `namespace`, naming pod/label selectors, `loki.url`, and `--loki-url`.
- Pass `--tail=-1` when `|=` substring filters are present and retain the newest `limit` matching entries; keep `--tail=<limit>` when no filter is given.
- Raise `KubernetesLoggingError` (with raw stderr in `details` so `DevOpsCLIError.__init__` masks secrets and bounds strings to `CONST_MAX_ERROR_DETAIL_LENGTH`) whenever `kubectl logs` exits non-zero or returns empty stdout with non-empty stderr.
- Update fallback tests in `tests/ai/mcp/test_k8s_logql.py` and `tests/k8s/test_loki_url_setting.py`.

## Capabilities
- `k8s-logs`: Surface kubectl fallback failures as `KubernetesLoggingError`, refuse namespace-only selectors before running kubectl, and read full filtered windows returning newest matches.

## Impact
- `src/devops_cli/k8s/logql.py` (`_build_kubectl_logs_cmd`, `execute_kubectl_logql`).
- `tests/ai/mcp/test_k8s_logql.py` and `tests/k8s/test_loki_url_setting.py`.

## Feasibility
Confirmed against `src/devops_cli/k8s/logql.py` (lines 254-320), `src/devops_cli/exceptions/base.py` (secret masking and detail length bounding in `DevOpsCLIError.__init__`), `src/devops_cli/main.py` (`_failure_of` printing `err.message`), and `tests/ai/mcp/test_k8s_logql.py`.

## Existing Tool Considered
Alternatives check recorded `in-use` (`stern`), which tails pods and filters regexes client-side, but `stern` supports neither LogQL `|=` filters nor Loki queries, returns no structured Python entries, and is optional (`src/devops_cli/k8s/logs.py:50`). Fixing `execute_kubectl_logql` reuses `kubectl` already required on hosts (~40 changed lines, <1k tokens) rather than building a replacement wrapper (~6k tokens).
