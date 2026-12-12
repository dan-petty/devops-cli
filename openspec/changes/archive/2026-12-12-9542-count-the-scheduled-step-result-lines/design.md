# Design

## Decisions

1. Widen the selector with the container name `main`, in the one constant of the report, in the recording rules and in the panels. The scheduled steps write their line with `devops roadmap step`, and Argo gives their container the fixed name `main`, so a new container name or a new step does not need a second change.
2. Keep `agent` and `runner` out. Test output in those logs can copy a result line, and a copy would count twice.
3. A test ties the rules and the panels to the constant, so a later change of the selector fails in one place.
4. A failed `agent` phase of a docs-audit Job writes no counted line. The issue allows a note in the documentation in place of a new writer, because a writer in a counted container would need a new phase of the Job.

## Rejected alternatives

- Select every container (`container=~".+"`). The agent logs would copy result lines.
- A new writer for the `failed` line of the `agent` phase. It needs a change of the phases of the runner Job, which is outside this issue.
