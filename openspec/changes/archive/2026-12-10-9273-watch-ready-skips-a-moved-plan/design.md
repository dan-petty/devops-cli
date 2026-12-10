# Design

## Decisions
- The row skips the plan pull and does not fail the round. The next round reads the pull again and judges its new head, so a skip loses no work.
- The row reads the fresh status before `read_ready_draft` and gives it to `read_ready_draft`, which then reads no status of its own. So the skip costs no new request, and the row reads no draft and no check runs of a pull that closed.
- `_check_head` raises `HeadMovedError` and the row catches only this subclass. Each other error of `gh pr ready` still leaves the row, as the issue scope asks.
- `_draft_bot_pull` catches `HeadMovedError` too, because the same race of the same round reaches `mark_draft` there.
- The skip does not set `ready_head`: that field keeps a head that `draft_readiness` refused, and a moved head was never judged.

## Rejected alternatives
- `_check_head` returns a skip result for each caller when the pull is not an open draft. Rejected: `mark_draft` acts on a ready pull, so an open-draft check is wrong for it (`roadmap/steps/ready.py` `mark_draft`), and `devops roadmap step ready` (`commands/roadmap_step_ready.py:52`) must show the error to a person. Each caller would need a flag.
- `_process_graphql_nodes` catches `DevOpsCLIError` for each pull. Rejected: it changes how the round reports each error of each step (`watch_row.py` `_evaluate_pull` restores the ledger entry and raises again), and it does not stop the extra `gh pr ready` calls on plan pulls that are already ready.
