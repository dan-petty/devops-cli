# Design

## Decisions
- **`infra-apply` wraps each phase, as `infra-plan` does.** Only `publish` writes a line. The run with no `--phase` stays as it is: it runs on a workstation, and no container log holds it.

## Rejected alternatives
- **Wrap only the `publish` phase.** Rejected: #11212 asks for the form of `infra-plan`, which wraps each phase. The result is the same, because the other phases write no line.
