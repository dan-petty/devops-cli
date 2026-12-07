# Design

## Decisions

### Text only

The behavior of the hook is right and a test proves it, so the change corrects three texts and touches no code.

### A visible title type

The pull request changes a `.py` file under `src/devops_cli/`, so the title uses `refactor`, because the title check refuses `docs` there.

## Rejected alternatives

- A test of the hook name and its comment lines. Rejected: it holds a value of a real config file (owner decision of 2026-11-25, #7234).
- Change `CONTRIBUTING.md` to "either form". Rejected: it says that the hook refuses every branch.
