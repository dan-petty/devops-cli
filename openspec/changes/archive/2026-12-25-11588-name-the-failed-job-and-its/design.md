# Design

## Context

See `proposal.md` for the problem. The facts that shape the design:

- `evaluate_required_check_triggers` (`src/devops_cli/roadmap/incident.py`) reads each check of the head commit with `read_check_runs`, but it used only the required ones.
- A `PRCheckItem` holds the link of the check. The link of a check of GitHub Actions ends in `/actions/runs/<run>/job/<job>`.
- `failed_log` (`src/devops_cli/roadmap/implement/implement_pull.py`) reads the log of the failed steps of such a link with `gh run view --log-failed`. That command refuses the log of an ended job while its run is still in progress.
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

### D2: The step and the log come from the REST API

The incident job reads `GET /repos/{repo}/actions/jobs/{job_id}` and takes the steps with the conclusion `failure`. It reads the log with `fetch_job_log`, which calls `gh api` for `GET /repos/{repo}/actions/jobs/{job_id}/logs`. GitHub gives this log when the job ends. A sweep often sees a red check some minutes before its run ends, and the incident reads the log only one time, so the reader must not wait for the run. The log gives no name of a step, so the name comes from the job.

### D3: The last error lines of a failed step name the cause

A step stops at its error, so the job takes the last 10 error lines. The first 10 such lines of a real log were names of files. The log of a job holds each step, so the filter reads only a step in which GitHub wrote `##[error]`, from its last such line back to `##[group]Run`. The script of a step, which GitHub Actions prints in its own style before the output, is no error line.

An error line names an error or a failure. The word can end a longer one, such as `ModuleNotFoundError`, but starts none, such as `fail-on-cache-miss`. The last output line of the step always counts, because a tool can name the cause in other words, such as `✗ 2 image(s) do not resolve`. On 18 logs of failed jobs of this repository, the lines name the cause in each one.

### D4: Limits

- 10 lines for each job, and 500 characters for each line after the masking. A line of the example has its cause after character 300.
- The logs of 5 jobs, with a limit of 30 s for each read, so the reads stay below the deadline of the Job. The incidents of one run share the evidence, so two red required checks cost no second read. The body names each other failed job with `log not read`.
- The checks that no rule requires come first. So the 5 logs are those of the child jobs and not of the gate.

### D5: Untrusted text

Each line and each name goes through `sanitize_public_text`, and `code_fence` gives a fence that no line can close. The body goes through the sanitizer one more time, as before.

## Rejected alternatives

- **A download path in the GitHub session.** The endpoint of a job log redirects to another host, and the session refuses a redirect off the API. A new path needs a change to the transport of each GitHub request. `gh api` follows the redirect.
- **`gh run view --log-failed`.** It gives only the failed steps, but it refuses the log while the run is in progress. In two real cases a job failed 2 and 4 minutes before its run ended, and the incident then says that the log is not available.
- **The job reads in `read_check_runs`.** Watch rounds and ready checks call it and need no log.
- **The full log in a collapsed section.** The body grows without a limit, and more private text can pass.

## Risks / Trade-offs

- **A cause with no word of the filter that is not the last output line.** The body then holds the last output line and the name of the step.
- **A line that names an error by chance,** such as the name of a test, takes one of the 10 places.

## Open Questions

None.
