## REMOVED Requirements

### Requirement: In-process tool errors return masked first line and log warning by tool
**Reason**: The dispatcher runs no command in process, so no `In-process execution error:` text and no masking of an exception message in the dispatcher exist. A command that raises now reports its own message in its output and exit code, and `_run_mcp_cmd` masks that output as it masks every answer.
**Migration**: A caller that matched `In-process execution error: <Class>: <text>` reads the child's own message with its exit code. The record of a failed or a timed-out dispatch is the requirement "A failed dispatch writes no argument to a log record" of `mcp-dispatch`.
