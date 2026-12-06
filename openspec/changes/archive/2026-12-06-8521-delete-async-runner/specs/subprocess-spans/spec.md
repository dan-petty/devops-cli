# subprocess-spans Delta Specification

## MODIFIED Requirements

### Requirement: A subprocess span holds no argument value by default
The span of each program that `run_subprocess` runs SHALL hold the name of the program in `process.executable.name` and the number of its arguments, the program included, in `process.args_count`. While `telemetry.capture_command_args` is off, which is the default, the span SHALL hold no `process.command_args`, no `process.command_line` and no `subprocess.cmd`, and no payload that the tracer exports SHALL hold an argument value.

#### Scenario: A credential that a person passes on to uv
- **WHEN** devops-cli runs `uv run devops config set cloudflare.tunnel_token <credential>` with telemetry export on and the default settings
- **THEN** the span `subprocess.uv` holds `process.executable.name` `uv` and `process.args_count` 7
- **AND** the span holds no `process.command_args`, no `process.command_line` and no `subprocess.cmd`
- **AND** no exported payload holds the credential
