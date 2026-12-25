# Design

## Context

See `proposal.md` for the problem. The facts that shape the design:

- `evaluate_required_check_triggers` (`src/devops_cli/roadmap/incident.py`) reads each check of the head commit with `read_check_runs`, but it used only the required ones.
- A `PRCheckItem` holds the link of the check. The link of a check of GitHub Actions ends in `/actions/runs/<run>/job/<job>`.
- `failed_log` (`src/devops_cli/roadmap/implement/implement_pull.py`) reads the log of the failed steps of such a link through `fetch_workflow_run_view` (`src/devops_cli/github/run_view.py`).
- The sweep evaluates the trigger in each round, every 5 minutes. The text `details` of a signal goes only into the body of a new issue.

## Goals / Non-Goals

**Goals:**

- The body of a new incident names each failed check of the head commit, its failed steps and the error lines of its log.
- A log that GitHub does not give keeps the incident.
- A round that finds the incident open costs no more requests than before.

**Non-Goals:**

- No change to `read_check_runs`, to the selection of the required checks, or to the episode, the labels and the timeline of an incident.
- No full log, no new setting and no new command.
- No change to the request of refine. It already carries the issue body.

## Decisions

### D1: The evidence is a function that the writer of the body calls

`IncidentSignal.evidence` holds a function, and `raise_incident_alarm` takes the body as a function. The alarm calls it only when it opens an issue. So the job reads the failed jobs and their logs one time for each incident, and not in each round while `main` is red.

### D2: The step comes from the REST API and the log from the existing reader

The incident job reads `GET /repos/{repo}/actions/jobs/{job_id}` and takes the steps with the conclusion `failure`. It reads the log with `view_failed_job`, the part of `failed_log` that reads a link. The log gives no reliable step. For some jobs the reader gives the full log of the job with the step `UNKNOWN STEP`.

### D3: The last error lines name the cause

A step stops at its error, so the job takes the last 10 lines that name an error or a failure. The first 10 such lines of a real log were names of files. The script of a step, which GitHub Actions prints in its own style before the output, is no error line. The reader gives the escape character as the text `^[`, so the filter reads this text as the character and removes the styles.

### D4: Limits

- 10 lines for each job, and 500 characters for each line after the masking. A line of the example has its cause after character 300.
- The logs of 5 jobs, with a limit of 30 s for each read, so the reads stay below the deadline of the Job. The body names each other failed job with `log not read`.
- The checks that no rule requires come first. So the 5 logs are those of the child jobs and not of the gate.

### D5: Untrusted text

Each line and each name goes through `sanitize_public_text`, and `code_fence` gives a fence that no line can close. The body goes through the sanitizer one more time, as before.

## Rejected alternatives

- **A download path in the GitHub session.** The endpoint of a job log redirects to another host, and the session refuses a redirect off the API. A new path needs a change to the transport of each GitHub request and a second public read. The repository already has a reader of failed logs.
- **The job reads in `read_check_runs`.** Watch rounds and ready checks call it and need no log.
- **The full log in a collapsed section.** The body grows without a limit, and more private text can pass.

## Risks / Trade-offs

- **An error with no word of the filter.** The entry of the job then says that the log has no error line. The name of the step stays.
- **A line that names an error by chance,** such as `fail-on-cache-miss: false`, takes one of the 10 places.

## Open Questions

None.
