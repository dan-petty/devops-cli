# Design

## Decisions
- Option A of the issue, with the G1 route. The judge reads `tasks.md` at `origin/<branch>` in the clone, where `_plan_reason` already reads the proposal, so the gate costs no GitHub request.
- The gate applies only when no active change of the item is on the default branch. After the merge, `_route` gives the Planned route or keeps a pushed branch, and `publish` reads the merged plan as before.
- The watch row reads `tasks.md` at the head of the plan pull request with `plan_workflows` only when `due_jobs` names `implement` for the item, so it reads GitHub only for a green plan draft that implement would own.
- The class comes from a rule of `classify_failure` on the refusal text, so a stop comment, a Job report and a stop of an earlier Job all give `plan_defect`. The stop line of #9275 keeps the error class for a query.

## Rejected alternatives
- B: read the workflow paths at the plan commit that the stage Job published. Rejected: it gives `workflows: write` before a person merges the plan, and `docs/adr/0030-roadmap-steps-run-their-agent-apart-from-the-app-key.md:46` and `docs/adr/0059-github-app-token-sets-and-write-guards.md:25` do not allow it.
- A gate in the judge with no `due_jobs` fact. Rejected: inside the effort pass, `_staged_jobs` (`roadmap/due.py`) names `implement`, so `_plan_owned_by_implement` (`roadmap/watch_row.py`) sends no ready request, and the item waits with no run and no ready request. Today only the stop starts the merge path: #9181 was marked ready 10 min after the stop of #7654.
- Set the class in `_error_stop` for `PublishRefusedError`. Rejected: `PublishRefusedError` also covers a link, a gitlink and `.gitmodules` (`exceptions/roadmap.py` `PublishRefusedError`), and the comment of an earlier stop holds only the text.
