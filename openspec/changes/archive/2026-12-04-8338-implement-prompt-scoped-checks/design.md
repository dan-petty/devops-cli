# Design

## Decisions
- Fix the cause in the prompt, not the row. The row of 4 CPUs and 11Gi stays (#8213, #7422).
- Keep the prompt neutral (owner decision of 2026-12-01). It says "narrowest command that covers your change" and names no tool of one repository.
- A test pins the cause: step 4 names no whole-suite target and tells the agent to scope its runs. It pins no number.

## Rejected alternatives
- A row of 16Gi: 6 model Jobs would need 96 GiB of the 107 GiB free request, and the cause stays.
- A command filter in the shell of the agent: more code, and the owner removed the command allowlist on 2026-12-01.
- A change to CONTRIBUTING.md of devops-cli: the prompt of every repository would still send the agent to `make test`.
