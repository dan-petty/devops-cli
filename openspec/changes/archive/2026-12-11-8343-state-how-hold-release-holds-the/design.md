# Design: State how hold-release holds the release PR (#8343)

## Decisions

- **Document the exact two-step hold behavior**: Because the workflow checks `hold-release` on pushes to `main` that update the release PR, an operator holding a release right away adds `hold-release` and disables auto-merge once (**Disable auto-merge**). Subsequent pushes to `main` keep auto-merge disabled while `hold-release` stays applied.
- **Pair with #8548**: Deliver alongside #8548 in one pull request with separate `Closes #8548` and `Closes #8343` lines (ADR 0058) because both issues rewrite the same sections of `RELEASE_CYCLE.md`.
