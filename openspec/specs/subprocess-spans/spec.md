# subprocess-spans Specification

## Purpose
The attributes of the OpenTelemetry span of each program that devops-cli runs, and the setting that adds the arguments of the program to the span.

## Requirements

### Requirement: A subprocess span holds no argument value by default
The span of each program that `run_subprocess` runs SHALL hold the name of the program in `process.executable.name` and the number of its arguments, the program included, in `process.args_count`. While `telemetry.capture_command_args` is off, which is the default, the span SHALL hold no `process.command_args`, no `process.command_line` and no `subprocess.cmd`, and no payload that the tracer exports SHALL hold an argument value.

#### Scenario: A credential that a person passes on to uv
- **WHEN** devops-cli runs `uv run devops config set cloudflare.tunnel_token <credential>` with telemetry export on and the default settings
- **THEN** the span `subprocess.uv` holds `process.executable.name` `uv` and `process.args_count` 7
- **AND** the span holds no `process.command_args`, no `process.command_line` and no `subprocess.cmd`
- **AND** no exported payload holds the credential

### Requirement: A person can turn on the arguments
While `telemetry.capture_command_args` is on, the span SHALL hold each argument of the program, the program first, in `process.command_args`, each argument through the secret mask. The span SHALL hold no `process.command_line`.

#### Scenario: The setting is on
- **WHEN** `telemetry.capture_command_args` is true and devops-cli runs uv with a GitHub token as its last argument
- **THEN** `process.command_args` holds each argument, and the secret mask replaces the token
- **AND** the span holds no `process.command_line` and no `subprocess.cmd`

### Requirement: A subprocess span holds each value under its process name
The span of each program that `run_subprocess` runs SHALL hold the name of the program in `process.executable.name`, the number of its arguments in `process.args_count`, the working directory in `process.working_directory` and the exit code in `process.exit.code`. The span SHALL hold no `subprocess.bin`, `subprocess.args_count`, `subprocess.cwd` or `subprocess.exit_code`.

#### Scenario: A child process runs under a span
- **WHEN** `run_subprocess` runs `git status --short` in a working directory, the child exits 0, and the span goes to the `FakeCollector`
- **THEN** the span `subprocess.git` holds `process.executable.name` `git`, `process.args_count` 3, `process.working_directory` with that directory and `process.exit.code` 0
- **AND** the span holds no `subprocess.bin`, `subprocess.args_count`, `subprocess.cwd` or `subprocess.exit_code`

### Requirement: An unchecked child that fails leaves a sample of its stderr
When a child that `run_subprocess` runs with `check=False` exits with a code that is not 0, its span SHALL hold the first 400 characters of its stderr, through the secret mask, in `subprocess.error_sample`, and the event `subprocess_failed` with the exit code only. The span SHALL keep its status, SHALL hold no `error` attribute, and SHALL hold no text of the stdout of the child.

#### Scenario: gh exits 1 with a token on stderr
- **WHEN** `run_subprocess` runs `gh` with `check=False`, and the child writes a plan to stdout, writes a GitHub token to stderr and exits 1
- **THEN** the span `subprocess.gh` holds `subprocess.error_sample` with the masked token, the event `subprocess_failed` with the `exit_code` 1 and no other attribute, the status `STATUS_CODE_OK` and no `error` attribute

### Requirement: Git and gh subprocesses record a bounded operation label
`subprocess_operation(cmd)` in `src/devops_cli/core/process.py` SHALL classify `git` and `gh` commands into `CONST_SUBPROCESS_GIT_OPERATIONS`, `CONST_SUBPROCESS_GH_OPERATIONS`, or `other`, returning `None` for other programs. `_subprocess_span_attributes` SHALL set `subprocess.subcommand` and `_record_outcome` SHALL set `op` on `devops_cli_subprocess_duration_seconds` only when `subprocess_operation` is not `None`, never exposing arbitrary arguments.

#### Scenario: Git and gh subcommands are labelled and other programs omit op
- **WHEN** `uv run pytest tests/core/test_process.py -k "subcommand or operation"` runs
- **THEN** `git -C repo fetch origin` gives `fetch`, `git -c core.pager=cat log` gives `log`, `gh -R owner/repo pr view 1` gives `pr`, unlisted git/gh subcommands give `other`, `ls -la` omits both `subprocess.subcommand` and `op`, and no argument value such as a branch name appears in any label or attribute
