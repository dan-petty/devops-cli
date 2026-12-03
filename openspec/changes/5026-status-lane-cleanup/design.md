# Design

## Decisions

- **One read, two callers.** `read_cleanup_round` (stage module) wraps the three existing reads
  (`_reconcile`, `_orphans`, `_rejections`) and filters the orphans of items that a stage Job holds
  (`stage.job`). `steps/cleanup.py` adds the App-only scan, writes with `StageWriter.begin`, and
  re-reads the heads to say whether each delete happened or the lease refused it.
- **Lease on every delete.** `Removal` carries the tip that the read judged, and the delete of a
  removal uses `_delete_rejected_branch`, the lease of the rejected plan. A moved tip keeps the branch
  and clears the record, so the branch is no orphan any more.
- **A Ready orphan stays.** `_remove_staged` keeps the App-only branch of a Ready orphan for the adopt
  of #5499 and #6668. The step does not change this rule.
- **App-only rules.** A branch of the form `type/number-slug` with only commits of the clone identity
  and no open pull request goes when its item is closed, or when its item is open, not Ready, and the
  branch has no commit past the default branch.
- **Gauge and alert.** `devops_cli_roadmap_issue_branches{repo,issue}` counts the branches of each
  issue. A series that leaves gets 0 once. The alert reads `last_over_time` over 30 minutes and fires
  after 1 hour above 1.
- **Interval.** The row is due every 11 minutes. It reads the status of each open staged plan pull
  request, so a run on each tick costs more requests than the 37 minute stage row did.
- **Stage keeps its own item.** A stage Job judges its own item at any age and stages it in the same
  run (#5483). The default of `cleanup` in `read_stage_round` is true for it and for
  `devops roadmap stage`. Only the stage row of the Service passes false.

## Rejected alternatives

- **Delete in the stage row.** The stage row submits Jobs; `stage_submit.py` held the cleanup before
  the change. A cleanup of its own row runs when the stage row is not due.
- **Delete with `git push origin --delete`.** The old `_remove_staged` did, and a commit that landed
  after the read was lost. The lease refuses it (`_delete_rejected_branch`, `stage.py:4293`).
- **A ledger of judged plans.** The rejection record that `_reject_plan` writes already removes the
  plan from `staged_plans`, so a second tick reads no pull request (test
  `test_a_closed_plan_is_judged_one_time`).
- **Judge a recovered orphan at any age in the cleanup row.** The row has no Job list. An orphan whose
  item holds no check-out waits 1 hour. The `freed` read gave the stage row an at-once delete only for
  a branch of an item that is not Ready, because `_remove_staged` keeps a Ready orphan.
