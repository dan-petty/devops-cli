## ADDED Requirements

### Requirement: stream-logs passes the output of its tool through
`devops k8s stream-logs` SHALL run stern or kubectl with `capture_output=False`, so that the lines, the colors and the errors of the tool reach the terminal of the user. `stream_multi_pod_logs` SHALL return the exit code of the tool, and SHALL capture no output.

#### Scenario: A live stream captures no output
- **WHEN** `stream_multi_pod_logs` runs with `follow=False` and the process fake answers the call with exit code 0
- **THEN** the recorded call has `capture_output` false, its timeout is `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS`, and the function returns 0

### Requirement: One builder gives the argv of stream-logs to the run and to the plan
`stream_logs_argv(pod_query, namespace, container, tail, follow)` in `src/devops_cli/k8s/logs.py` SHALL build the argument list of `devops k8s stream-logs` and SHALL print nothing. It SHALL give the argv of stern when `shutil.which` finds stern, else the argv of `kubectl logs` with the label selector. `stream_multi_pod_logs` and `plan_k8s_stream_logs` SHALL both call it, and the method of the plan SHALL be `argv[0]`.

#### Scenario: The plan and the run agree
- **WHEN** `plan_k8s_stream_logs` and `stream_multi_pod_logs` build the argv for the same pod query, namespace, container, tail and follow values, with stern on `PATH` and with no stern on `PATH`
- **THEN** both give the same argument list, and the plan method is `stern` or `kubectl` from `argv[0]`

### Requirement: The fallback message names stern
`stream_multi_pod_logs` SHALL print the message that stern is not on `PATH` when `argv[0]` is not `BIN_STERN`, and it SHALL print nothing when stern gives the argv.

#### Scenario: No stern on PATH
- **WHEN** `stream_multi_pod_logs` runs with no stern on `PATH` and the process fake answers the call, and the test captures the standard output
- **THEN** the recorded argv starts with `kubectl`, the captured output names stern, and the plan of the same values has the same argv and the method `kubectl`

### Requirement: The follow stream stops at 8 hours
`stream_multi_pod_logs` SHALL bound the call with `_FOLLOW_TIMEOUT_SECONDS`, which is `8 * 3600.0`, when `follow` is true, and with `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS` otherwise. The help of `--follow` SHALL state the 8 hour limit.

#### Scenario: The bound of each mode
- **WHEN** `stream_multi_pod_logs` runs with `follow=True` and with `follow=False` and the process fake answers each call
- **THEN** the timeout of the first call is 28800.0 and the timeout of the second call is `DEFAULT_SUBPROCESS_TIMEOUT_SECONDS`

#### Scenario: The help names the limit
- **WHEN** the `cli` fixture runs `k8s stream-logs --help`
- **THEN** the output states that the stream stops after 8 hours

### Requirement: A stop of the stream is a logging error
`stream_multi_pod_logs` SHALL raise `KubernetesLoggingError` from a `subprocess.TimeoutExpired` of its call, and its message SHALL name the limit in seconds. `devops k8s stream-logs` SHALL print that message and SHALL exit 1. A `TimeoutExpired` SHALL NOT leave `stream_multi_pod_logs`.

#### Scenario: The follow limit becomes an error
- **WHEN** `stream_multi_pod_logs` runs with `follow=True` and the process fake raises `subprocess.TimeoutExpired`
- **THEN** `KubernetesLoggingError` is raised, its message holds `28800`, and no `TimeoutExpired` leaves the function

#### Scenario: The command reports the limit
- **WHEN** the `cli` fixture runs `k8s stream-logs test-app --follow` and the process fake raises `subprocess.TimeoutExpired`
- **THEN** the exit code is 1 and the output holds the message of the error
