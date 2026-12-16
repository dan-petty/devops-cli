# Design

## Decisions

- **Deliver the fix through the change of #10054.** The failed pod is the effect of the failed run, and the change of #10054 removes the failed run. The proof: `uv run pytest -n 2 tests/roadmap/project_review/test_review_sre.py -k does_not_answer` passes, and it fails on `origin/main` with the raw `httpx2.ConnectError`.
- **Close the issue with the live check.** The alert ends only after a deploy, so the live result is a step after the merge (see the Workflow follow-up of the tasks).

## Rejected alternatives

- **Delete the failed pod.** The runbook of the alert allows it when the cause is known. The pod comes back each hour: the CronWorkflow has 0 succeeded and 119 failed runs, so a deletion clears the alert for less than one hour.
- **Change the alert rule or its `for` time.** The alert reports a real failed pod. The rule is in dan-petty/homelab, and a longer `for` time hides the fault and does not remove it.
