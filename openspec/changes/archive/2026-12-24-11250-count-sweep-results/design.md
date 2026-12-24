# Design

## Decisions
- **`job_lines_to_stderr` goes around the work of each of the three commands.** It is the function that the other step commands use. It writes the JSON line on stderr, which the container log and Loki take.
- **The sweep wraps the loop over the repositories.** The rows run in this process, so one wrap has all of them. No code of `src/devops_cli/roadmap/` opens the function, so no line appears two times.
- **`infra-apply` wraps each phase, as `infra-plan` does.** Only `publish` writes a line. The run with no `--phase` stays as it is: it runs on a workstation, and no container log holds it.
- **The OpenTelemetry copy causes no double count.** Its stream has the label `service_name` and no `namespace` or `container`, so the selector does not match it. The test puts both copies in Loki and gets 1 attempt.
- **`RESULT_LINE_SELECTOR` and `RESULT_LINES` are in `roadmap/job_result.py`.** The module that writes the line now also says where the line is. The plan funnel can then read the constant with no import cycle.
- **The plan read has a line filter for the jobs `stage` and `implement`.** The container `main` holds the lines of many jobs, and the read stops at 5,000 lines.
- **The `cli` fixture holds the general check.** A run with `--job-item`, `--phase` or `--skip-if-paused` is a run in a pod. The fixture compares the logged result lines with the lines on stderr. The check finds a missing line and a double line, and it needs no list of commands.

## Rejected alternatives
- **Read the OpenTelemetry stream in the queries.** Rejected: that stream also holds a copy of the line of each other pod, so each of those jobs counts two times.
- **Wrap only the `publish` phase.** Rejected: #11212 asks for the form of `infra-plan`, which wraps each phase. The result is the same, because the other phases write no line.
- **Open the wrap in the code of `--skip-if-paused`.** Rejected: it ties the log to an option about a pause. The commands that have a wrap now would write each line two times.
- **Set the repository scope for each row of the sweep.** Rejected: the scope also selects the App token. The queries group the lines with and without the stream label `repo` the same.
- **A static check of each command.** Rejected: many commands write no result line, so the check needs a list of exceptions that a person keeps.
