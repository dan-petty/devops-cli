# Design

## Decisions

- Document the group-analysis arm comparison protocol as `#### Group-analysis arm comparison (#4831)` inside `### Prompt Benchmarking` in `docs/SELF_IMPROVEMENT.md` in ASD-STE100 prose.
- Specify only the valid CLI commands (`devops ai runs baseline set <A>` and `devops ai runs compare <B>`) and forbid `devops ai runs baseline compare`.
- State the three-part keep-or-delete bar (`G10 accept rate` above the A/A floor for `mypy` and `semgrep`, no producer drops, and at most 10 % more prompt tokens for each accepted group), with the losing arm's section deleted in the pull request.
- Extend `tests/ai/review/test_docs_review_loop.py` so `devops ai runs` commands across `AGENTS.md`, `docs/`, and the knowledge base are resolved against the Typer app, and add positive and negative-control tests verifying the protocol section and thresholds.

## Rejected alternatives

- Adding a new benchmark harness or using the default 20 % regression tolerance from `run_store.py`: duplicates existing CLI tools and weakens the 10 % per-accepted-group token gate.
- Leaving `devops ai runs` examples unchecked by `test_docs_review_loop.py`: allows non-existent commands such as `devops ai runs baseline compare` to enter docs unnoticed.
