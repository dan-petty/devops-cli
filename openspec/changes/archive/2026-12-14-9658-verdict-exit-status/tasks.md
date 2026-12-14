## Tasks

- [x] 1. Add `is_passthrough_checks_verdict` and raise `VerdictExit` on verdict exits of `devops pr checks` pass-through.
- [x] 2. Add `BlockerKind.READINESS_UNREAD`, `READ_FAILURE_KINDS`, and raise `VerdictExit(1)` for non-read-failure blockers in `devops pr check-readiness`.
- [x] 3. Add unit tests verifying `devops_cli_command_total` `status="verdict"` vs `status="error"` across all scenarios.
