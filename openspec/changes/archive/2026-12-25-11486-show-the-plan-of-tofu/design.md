# Design

## Decisions

1. **The child that asks gets the terminal.** `_run_tofu(asks=True)` runs with `capture_output=False`. The person sees each line of a slow plan when `tofu` writes it, in colour, with the warnings that belong to the plan, and then the question of `tofu`.
2. **This replaces a part of the decision of #9327.** That decision rejects the terminal, because a failed child then has no error lines for the error and its span. The reason holds for a run that asks nothing, so `--auto-approve`, `--plan-file` and all other verbs keep the capture. In a run that asks, a person sits at the terminal and reads the error lines there. The error keeps the exit code and says that the output is above. Only the error sample of the span is lost.
3. **With no terminal, the child reads an empty input.** OpenTofu reads the answer with `ReadString`, and an end of input gives "error asking for approval: EOF" and no apply (`internal/command/ui_input.go` and `internal/backend/local/backend_apply.go` of OpenTofu 1.10.6). So the run cannot wait and cannot approve. The command does not read the arguments after `<directory>` to know if `tofu` asks: a run with `-auto-approve` or a saved plan there asks nothing and works as before.
4. **An agent never gets the terminal.** Some agent tools run a command in a pseudo terminal. Their output must stay masked, and nobody answers there, so `is_agent_caller` counts as no terminal.
5. **No time limit ends a run that a person answers.** The limit counts from the start of `tofu`, so the time of the answer uses it up. The stop at the limit cuts off an apply that has begun. The runner needs a number, and the export of spans refuses infinity, so the limit is one week. A run that asks nothing keeps 1800 s.
6. **Ctrl+C is left to `tofu`.** The terminal sends it to `tofu` and to devops-cli. Before, the runner also sent SIGTERM 0.25 s later. OpenTofu takes a second signal as the order to give up (`RunOperation` in `internal/command/meta.go`), so one Ctrl+C in an apply lost the resource in flight. `SigintHold` holds the signal in devops-cli until `tofu` ends. The command then exits with 130. A second Ctrl+C of the person still makes `tofu` give up.
7. **The check reads file descriptor 0.** The child inherits this descriptor, and `sys.stdin` can be another object. A closed descriptor counts as no terminal.
8. **Only stdin decides.** With a terminal on stdin and `| tee log` on stdout, the plan and the question still appear live.

## Rejected alternatives

- **Three steps: `tofu plan -out`, a question of devops-cli, `tofu apply <file>`.** The plan stays invisible until a slow plan ends, and it has no colour, because its output is captured. The spec of the pass-through also passes each argument after `<directory>` to `tofu apply` unchanged. `tofu plan` refuses arguments that only `apply` takes, such as `-state-out` or the file of a saved plan, so the command would have to sort them.
- **Give every verb the terminal.** `plan`, `validate` and `init` in a pod or for an agent need their error lines in the error.
- **Refuse to start with no terminal.** The command would have to know from the arguments after `<directory>` if `tofu` asks.

## Risks

- The secret mask of devops-cli (`mask_secrets`) does not run over what `tofu` writes to the terminal. It finds known forms, such as a GitHub token, also in a value that the configuration does not mark as sensitive. The person at the terminal can run `tofu` and see the same text.
- A SIGINT that another process sends only to devops-cli does not reach `tofu`. SIGTERM to devops-cli gives `tofu` one SIGINT (#11477).
- A run with `--auto-approve` or `--plan-file` keeps the limit of 1800 s. The change for #11477, in the same pull request, lets `tofu` save its state at that limit and at a Ctrl+C.
- `tofu` can also ask for a missing variable, or for a backend migration in `init`. A run that does not ask for an approval still hides such a question, as before.
- `devops tf force-unlock` asks too and is out of the scope of the issue.
