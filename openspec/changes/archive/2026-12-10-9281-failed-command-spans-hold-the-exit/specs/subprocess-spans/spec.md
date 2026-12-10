## ADDED Requirements

### Requirement: An unchecked child that fails leaves a sample of its stderr
When a child that `run_subprocess` runs with `check=False` exits with a code that is not 0, its span SHALL hold the first 400 characters of its stderr, through the secret mask, in `subprocess.error_sample`, and the event `subprocess_failed` with the exit code only. The span SHALL keep its status, SHALL hold no `error` attribute, and SHALL hold no text of the stdout of the child.

#### Scenario: gh exits 1 with a token on stderr
- **WHEN** `run_subprocess` runs `gh` with `check=False`, and the child writes a plan to stdout, writes a GitHub token to stderr and exits 1
- **THEN** the span `subprocess.gh` holds `subprocess.error_sample` with the masked token, the event `subprocess_failed` with the `exit_code` 1 and no other attribute, the status `STATUS_CODE_OK` and no `error` attribute
