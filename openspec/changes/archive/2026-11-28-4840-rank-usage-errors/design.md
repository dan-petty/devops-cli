# Design

## Decisions
- **Report module split**: Put aggregation, window/caller filtering, streaming ledger/Loki adapters, and proposal classification in `src/devops_cli/telemetry/usage_error_report.py`, keeping `usage_errors.py` focused on write-path recording and keeping CLI formatting in `src/devops_cli/commands/telemetry.py`.
- **Classification precedence**: Evaluate group proposal class in strict order:
  1. `resolved`: when `kind` is `unknown_command` or `unknown_option`, `name` is present and not `<value>`, and `resolve_devops_argv([*command_path.split(), name])` returns `None`.
  2. `hinted`: when `hinted` was recorded on any record in the group or `(command_path, name)` exists in `usage_hints.yaml`.
  3. `alias_candidate`: when the group has a non-empty most-frequent `suggestion`.
  4. `flag_candidate`: when `kind == "unknown_option"` with no suggestion.
  5. `feature_candidate`: when `kind == "unknown_command"` with no suggestion.
  6. `help_candidate`: for `missing_argument`, `missing_option`, `extra_argument`, `bad_value`, `option_usage`, and `other`.
- **Proposal threshold settings**: Add `usage_errors_min_count: int = 5` and `usage_errors_min_days: int = 3` on `TelemetryConfig` beside `usage_ledger`. Set `is_proposal = count >= min_count and distinct_days >= min_days`; rows below threshold remain in output.
- **Ledger streaming and rotated backups**: Stream `usage-errors.jsonl` and rotated backups (`usage-errors.jsonl.1`, etc.) line by line using `json.loads`, filtering timestamps (`since <= at <= until`) and `--caller` before updating per-group accumulators so memory stays proportional to unique groups and 4 MiB completes in well under 2 seconds.
- **Loki source and dry run**: Execute one `execute_loki_query` range log query (`{service_name="devops-cli"} |= "cli_usage_error"`) for `--since` with a high source limit (`5000`), parse returned `LogEntry` payloads, and apply `--until` and `--caller` locally. Under `--dry-run`, `render_request_plan` prints 1 `GET .../loki/api/v1/query_range` request containing the LogQL query when `--source loki`, or 0 requests when `--source ledger`.
- **No pass-through scope here**: Keep the six proposal classes in scope and leave `passthrough_candidate` and API-route enrichment to `#6598`.

## Rejected alternatives
- **LogQL `topk` instant metric query**: Rejected because metric vectors return counts only and cannot populate `distinct_days`, `callers`, `first_date`, `last_date`, or `suggestion`.
- **Full-file loading**: Rejected because loading a 4 MiB ledger at once adds avoidable memory and allocation overhead.
- **Single-file read without rotated backups**: Rejected because a 7-day window frequently spans rotations of 1 MiB ledger files.
- **Dropping rows below threshold**: Rejected because callers inspect low-frequency candidates alongside qualifying proposals.
