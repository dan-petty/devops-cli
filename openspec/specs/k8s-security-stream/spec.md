# k8s-security-stream Specification

## Purpose

Reads the window of the Falco runtime security log that `devops k8s security-stream` and the MCP tool `k8s_security_stream` report, and the bounds that each read and each call takes.

## Requirements

### Requirement: One builder gives the argv of security-stream to the read and to the plan
`security_stream_argv(namespace, label, tail, follow, duration)` in `src/devops_cli/k8s/security_stream.py` SHALL build the argument list of `devops k8s security-stream`. `stream_security_events` and `plan_k8s_security_stream` SHALL both call it, and `plan_k8s_security_stream` SHALL take the `duration` of the window and SHALL receive it from the command.

#### Scenario: The plan and the read agree
- **WHEN** `plan_k8s_security_stream` and `stream_security_events` build the argv for the same namespace, label, tail, follow and duration values
- **THEN** both give the same argument list

### Requirement: A follow read takes its window from the log file
`security_stream_argv` with `follow` SHALL send `--since=<duration + 20>s` and an explicit `--tail=-1`, and SHALL send no `-f`. The margin SHALL equal `_READ_TIMEOUT_SECONDS`, and each value SHALL be an integer, so that `--since` takes whole seconds. A follow read SHALL be a plain read that ends when kubectl exits.

#### Scenario: The follow window argv
- **WHEN** `security_stream_argv` runs with `follow=True` and `duration=30`
- **THEN** the argv holds `--since=50s` and `--tail=-1`, holds no `-f`, and the plan for the same values gives the same argv

### Requirement: A read without follow keeps the tail lines
`security_stream_argv` without `follow` SHALL send `--tail` with the number of lines of the user, SHALL send no `--since` and SHALL send no `-f`.

#### Scenario: The tail argv without follow
- **WHEN** `security_stream_argv` runs with `follow=False` and `tail=50`
- **THEN** the argv holds `--tail` and `50`, holds no `--since`, and holds no `-f`

### Requirement: A follow read waits the window and then reads once
`stream_security_events` with `follow` SHALL wait `duration_seconds` with `devops_cli.core.clock.sleep`, and then SHALL read the window one time. It SHALL take its clock readings from `devops_cli.core.clock`.

#### Scenario: The follow wait and the one read
- **WHEN** `stream_security_events` runs with `follow=True`, `duration_seconds=10` and the `clock` fixture
- **THEN** `ClockFake.waits` is `[10]`, the process fake gets one call, and the timeout of that call is `_READ_TIMEOUT_SECONDS`

#### Scenario: The read without follow
- **WHEN** `stream_security_events` runs with `follow=False` and the `clock` fixture
- **THEN** `ClockFake.waits` is empty, the process fake gets one call, and the timeout of that call is `_READ_TIMEOUT_SECONDS`

### Requirement: The help of security-stream names the condition of each option
The help of `--duration` SHALL state that the option applies only with `--follow`, and the help of `--tail` SHALL state that it applies only without `--follow`.

#### Scenario: The help names the condition of each option
- **WHEN** the `cli` fixture runs `k8s security-stream --help`
- **THEN** the output states that `--duration` applies only with `--follow` and that `--tail` applies only without it

### Requirement: A security read that passes its bound is an error
`stream_security_events` SHALL bound each read with `_READ_TIMEOUT_SECONDS`, with and without `follow`, and SHALL raise `KubernetesLoggingError` from a `subprocess.TimeoutExpired` of the read. It SHALL return no `SecurityStreamResult` from a `TimeoutExpired`. `devops k8s security-stream` SHALL print that message and SHALL exit 1.

#### Scenario: The read timeout raises
- **WHEN** the process fake raises `subprocess.TimeoutExpired` with partial output, once with `follow` true and once with `follow` false
- **THEN** `KubernetesLoggingError` is raised and no `SecurityStreamResult` comes back

#### Scenario: The command reports the read bound
- **WHEN** the `cli` fixture runs `k8s security-stream` and the read raises `KubernetesLoggingError`
- **THEN** the exit code is 1 and the output holds the message of the error

### Requirement: The MCP tool bounds the duration of security-stream
The MCP tool `k8s_security_stream` SHALL refuse a `duration` above 30 before the command runs, and its published schema SHALL give `duration` the bounds 1 to 30. The CLI bound SHALL stay 1 to 3600.

#### Scenario: A duration of 31 is refused
- **WHEN** the MCP client calls `k8s_security_stream` with `{"duration": 31}`
- **THEN** the first entry of the refusal names the parameter `duration` and the kind `OUT_OF_RANGE`, and no command runs

#### Scenario: The CLI keeps its own bound
- **WHEN** the `cli` fixture runs `k8s security-stream --duration 31 --simulate`
- **THEN** the exit code is 0, because the bound of the tool is not the bound of the command
