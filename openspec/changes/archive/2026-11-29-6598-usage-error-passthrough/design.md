# Design

## Decisions

- Insert `PASSTHROUGH_CANDIDATE` after `HINTED` and before `ALIAS_CANDIDATE` in `ProposalClass` and `_classify_group`.
- Read `REGISTRY` and `NEVER_WRAPPED` from `devops_cli.core.passthrough` inside `build_usage_error_report` at call time, while letting callers pass `passthrough_paths` for tests of unregistered groups.
- Match `command_path` words against each registry devops path (stripping `devops `) by longest word-prefix match, and restrict `passthrough_candidate` to `UsageErrorKind.UNKNOWN_COMMAND` excluding `NEVER_WRAPPED` gh verbs.
- Reuse `usage_errors_min_count` and `usage_errors_min_days` for `is_proposal` on `passthrough_candidate` rows.

## Rejected alternatives

- Placing `passthrough_candidate` before `hinted`: violates requirement precedence where usage hints come first.
- Caching `NEVER_WRAPPED` or `REGISTRY` at import time: violates call-time reading and breaks runtime updates.
- Matching `unknown_option` to `passthrough_candidate`: conflates option errors with missing pass-through commands.
