# Design

## Decisions

- Move `resolved_loki = loki_url or resolve_loki_url()` and `gh_client = (session or get_github_session()).client` (along with planning/apply work before `log_job_result(..., CHECKED)`) inside the `try:` block of `run_grade_check` so any `DevOpsCLIError` (including `KubernetesLoggingError`, which subclasses `KubernetesError(DevOpsCLIError)`) emits `result=failed` once and re-raises.
- In `dry_run_grade_check`, resolve base URL from `loki_url or load_settings().loki.url or "http://loki.example.invalid:3100"`, strip trailing slashes, and append `PlannedRequest(method="GET", target=f"{base_loki}/loki/api/v1/query?{urlencode({'query': 'counts_7d'})}")`.

## Rejected alternatives

- Keeping `planned_session_read`: rejected because `planned_session_read` always prepends the GitHub REST API host to relative paths.
