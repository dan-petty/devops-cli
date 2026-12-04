# Proposal: #8501

## Why

No decision record names the open tool that owns each of these concerns: the stop of a child process tree, file locks, retries, sub-task concurrency, file watch and deadlines (#8501). ADR 0007 decides only how tests double these edges. Without one record, the alternatives check does not know the chosen tools and the rejected tools of these concerns, and each delivery pull request argues its tool again.

## What Changes

- Add ADR 0051 in the MADR 4 form, with `status: accepted`, `issue: 8501` and the `body-hash` of its body. The text is the draft of the first comment of #8501. One fact of the draft is out of date: `core/process.py` has 1,397 lines on main, not 1,358. The record says "about 1,400 lines". Three option titles change so that the alternatives check does not read them as refusals of tenacity, anyio and subprocess, which the record chooses or uses (see `design.md`).
- Replace the budget rule of `docs/adr/README.md`. The old rule stated a cap of 8,192 tokens, and the cap is 10,700. The new rule names the constant, the 1,000-token margin, the test that checks the margin, and the order of the remedies. It states no number for the cap.
- With ADR 0051 in force, 34 records hold 10272 tokens, and the cap of 10700 keeps 428 tokens of headroom. The requirement of `roadmap-adr-budget` asks for 1,000. Raise `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` to 11300, the total plus 1,000 rounded up to the next 100, as #7734 did. Write the count and the total in the comment of the constant.
- `devops docs generate` writes the row of ADR 0051 in the index of `docs/adr/README.md`.
- The census replay test of `tests/roadmap/test_roadmap_adr.py` gets four cases for ADR 0051: `rejects` refuses stamina, and it does not refuse tenacity, anyio or subprocess.

The change has no spec delta (`skip_specs: true`). The requirements of `roadmap-adr-budget` already state the margin, the ceiling and the comment, and they do not change. No spec states the value of the cap.

## Capabilities

None. `roadmap-adr-budget` keeps its requirements.

## Impact

- The alternatives check sends the options of ADR 0051 with each item. It reads each rejected option as a tool that the project refused.
- The hash of the decisions changes, so each checked item becomes due again.
- The check sends up to 11300 tokens of decisions with each item, 600 more than before. The cap stays under the ceiling of 16000 tokens, an eighth of the planner window.
- The change fits one pull request.

## Feasibility

- On origin/main 26990555a, `_in_force_repo_adrs` of `tests/roadmap/test_roadmap_adr.py` finds 33 records in force with 9423 tokens under a cap of 10700.
- With ADR 0051 accepted and the cap unchanged, `uv run pytest -n 4 tests/roadmap/test_roadmap_adr.py` fails: `ADRs use 10272 of 10700 tokens (headroom 428 < 1000); fit_to_budget drops: ADR 0051`.
- `_body_words` of `src/devops_cli/docs/adr_records.py` counts 971 words in the body of the record. The limit is 1,000.
- The facts of the record agree with main: `git grep -l tenacity -- src` finds 11 files, `Dockerfile` starts tini as PID 1 of the MCP server and of the Service, and the deptry hook is in `.pre-commit-config.yaml`.

## Existing Tool Considered

The record uses the MADR 4 form that `docs/adr/README.md` sets. `uv run devops docs generate` writes the index row, and the existing tests check the front matter, the body hash, the length limits and the token margin. The change builds no code, and it deletes no internal code.
