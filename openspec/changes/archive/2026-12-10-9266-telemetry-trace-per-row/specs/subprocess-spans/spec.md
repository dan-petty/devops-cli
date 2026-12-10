## ADDED Requirements

### Requirement: A subprocess span holds each value under its process name
The span of each program that `run_subprocess` runs SHALL hold the name of the program in `process.executable.name`, the number of its arguments in `process.args_count`, the working directory in `process.working_directory` and the exit code in `process.exit.code`. The span SHALL hold no `subprocess.bin`, `subprocess.args_count`, `subprocess.cwd` or `subprocess.exit_code`.

#### Scenario: A child process runs under a span
- **WHEN** `run_subprocess` runs `git status --short` in a working directory, the child exits 0, and the span goes to the `FakeCollector`
- **THEN** the span `subprocess.git` holds `process.executable.name` `git`, `process.args_count` 3, `process.working_directory` with that directory and `process.exit.code` 0
- **AND** the span holds no `subprocess.bin`, `subprocess.args_count`, `subprocess.cwd` or `subprocess.exit_code`
