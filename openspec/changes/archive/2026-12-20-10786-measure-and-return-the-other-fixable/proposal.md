# Proposal

## Why

`src/devops_cli/roadmap/alternatives_cuts.json:8-16` lists seven fixable reply codes: `skip_only`, `job_verdict`, `no_search`, `no_tool`, `no_facts`, `url` and `schema_broken`. In the mode `rule`, `_OutputChecker.check` (`src/devops_cli/roadmap/alternatives.py:1784-1806`) returns a refused reply once only for a tuple of its own: `job_verdict`, `no_search`, `no_facts` (`#10762`, closed as completed, is in the tree) and `skip_only` (`alternatives.py:1804`). The rule `reply_fixable_rule` (`alternatives_reply_fixable.py:36-49`) gives the band `review` to `no_tool`, `url` and `schema_broken` when the earlier code differs, and `docs/roadmap/decision-points.md:13` says that `review` returns a fixable refused reply once. `_refusal_reason` (`alternatives.py:1187-1206`) gives `no_tool` (`:1200`) and `url` (`:1205`) to a refused reply, and that reply reaches `_OutputChecker.check` through `output_check` (`alternatives.py:1991`). So the rule and the table call those two codes fixable, and the job ends the run at once with no second turn (#10786).

The third code of the issue, `schema_broken`, is not a refused reply: `_stopped_code` (`alternatives.py:1754-1762`) gives that code to an `InvestigationStopped` run, `_stopped_failure` (`alternatives.py:1810-1839`) has no return path, and a reply that breaks the output schema already gets `CONST_ROADMAP_REFINE_INVESTIGATION_RETRIES` = 2 output retries inside `investigate` (`src/devops_cli/roadmap/refine/refine_investigation.py:1059-1072`, `src/devops_cli/config/constants.py:4118`). No path returns such a run.

Issue: #10786.

## What Changes

- `_OutputChecker.check` returns a refused reply once when its reason code is in the `fixable_codes` table that `load_fixable_codes` reads from `alternatives_cuts.json` (`alternatives_reply_fixable.py:28-33`), and no longer from a tuple of its own. The table is the only list of codes that return once; a code the table does not list gets no second turn.
- A retry message of its own for `no_tool` and `url` (`alternatives_retry_no_tool` and `alternatives_retry_url` in `src/devops_cli/lang/en/messages.py`), sent on that one return. The `no_tool` message names the verdict of the reply; the `url` message names a URL of the reply that no tool returned. Each code gets a test that asserts the return.
- `no_tool` and `url` stay in the `fixable_codes` table, with a source comment above the table read that gives the reason: `_refusal_reason` yields both from a reply and the checker returns each once, so the code stays also when a 7-day count of refused runs is 0.
- `schema_broken` leaves the `fixable_codes` table: a stopped run is no refused reply, no path returns it, and the table would still give it the band `review`. The rule then gives a `schema_broken` run the band `continue`, and the failure keeps the 3-day wait.
- The 7-day count of refused `no_tool`, `url` and `schema_broken` runs is not measurable in the plan run or the implement job: no pod of the stage, implement or runner unit has egress to Loki (`k8s/devops/networkpolicy.yaml:28-116` gives the default perimeter of every pod and admits no namespace `logging`; only the usage-errors, project-review, grade-check, funnel and outcome-fit pods have a policy to TCP 3100). `uv run devops k8s logs --metrics` from the plan container exits `ConnectError: [Errno 111] Connection refused`. The census command is a `Pending an agent` check that posts the three counts in one comment on #10786 after the merge.
- The point stays in the mode `rule`; no setting, command or option changes.
- The change carries a spec delta: 3 added requirements in `roadmap-alternatives/refusals` and 1 modified requirement in `roadmap-alternatives/search`. The one return, the retry messages and the band of a stopped run are observable behavior of the job and its messages. The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-alternatives/refusals`: 3 added requirements state that a refusal whose code the `fixable_codes` table lists returns once in the modes that are not `on`, that its retry message is a message of its own, and that a run that stopped with `schema_broken` gets the band `continue` and no return.
- `roadmap-alternatives/search`: 1 modified requirement states that the mode `shadow` keeps the off-path return of the mode `off` for each code of the `fixable_codes` table and records its band.

## Impact

- Source: `src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/roadmap/alternatives_reply_fixable.py` (docstring only), `src/devops_cli/roadmap/alternatives_cuts.json`, `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/roadmap/test_roadmap_alternatives.py`, `tests/roadmap/test_roadmap_alternatives_reply_fixable.py`.
- Documents: `docs/roadmap/alternatives.md`, `docs/roadmap/decision-points.md`.
- No new dependency, setting, command, option or manifest. Two new message strings.
- The change deletes the code tuple at `alternatives.py:1804` and the `schema_broken` entry of the cuts table.

## Feasibility

**Premise verdict:** holds

- The premise is in source. The cuts table lists seven codes (`alternatives_cuts.json:8-16`) and `_OutputChecker.check` returns once for four of them (`alternatives.py:1804`). `_refusal_reason` returns `no_tool` (`alternatives.py:1200`) and `url` (`alternatives.py:1205`) for a reply and both codes reach the checker through `output_check=checker.check` (`alternatives.py:1991`). `reply_fixable_rule` gives `review` to `no_tool`, `url` and `schema_broken` when the earlier code differs (`alternatives_reply_fixable.py:46-48`). `docs/roadmap/decision-points.md:13` says that `review` returns a fixable refused reply once.
- One detail of the issue does not match the tree: `schema_broken` is no code of a refused reply. `_stopped_code` (`alternatives.py:1754-1762`) returns it for an `InvestigationStopped` run, `_stopped_failure` (`alternatives.py:1810-1839`) records the rule band and makes no return, and `investigate` retries a reply that breaks the schema 2 times (`refine_investigation.py:1059-1072`, `constants.py:4118`); `test_a_stopped_run_keeps_its_trace` (`tests/roadmap/refine/test_roadmap_refine_investigation.py:1391`) shows 3 requests. The change therefore removes `schema_broken` from the table and adds no second run, which is the acceptance's "the cuts table stops listing it as fixable".
- The 7-day counts of the three codes are unverified. The default perimeter egress of the namespace (`k8s/devops/networkpolicy.yaml:28-116`) admits no namespace `logging` on TCP 3100, and `grep -rn "3100" k8s/devops/networkpolicy*.yaml` names only the usage-errors, project-review, grade-check, funnel and outcome-fit pods. The stage and implement pods are selected by the default policy (`k8s/devops/networkpolicy.yaml:155-180` adds only Alertmanager to the stage pods), and `uv run devops k8s logs --metrics` from the plan container exits `ConnectError: [Errno 111] Connection refused`. The census command is therefore a `Pending an agent` check that runs on the host of the inbox agent, which clears an inbox line with the command the line names (`docs/roadmap/inbox.md:3,31`) and holds the cluster token of the workstation (`docs/roadmap/inbox.md:76`), and posts the counts in one comment on #10786.
- Issue #10786 is in the read-only snapshot of the run with the label `status/ready`, and the plan is written against the default branch of the run. The change fits one pull request.

## Existing Tool Considered

The alternatives check of 2026-12-19 in the body of #10786 records verdict `none` and found no open tool. The change adds no library. The census uses the repository's own `devops k8s logs --metrics` (`src/devops_cli/commands/k8s/cluster_context.py:449-545`), which sends one Loki instant query at `/loki/api/v1/query` (`src/devops_cli/k8s/logql.py:604-640`), and it reads the result lines with the pipeline that the grade queries already use (`src/devops_cli/roadmap/job_grade_report.py:320-335`). `devops roadmap eval grades --by-model` does not answer the count: it groups lines by `failure_class` and not by `reason` (`job_grade_report.py:337-341`). Written cost to build, keep and fix: about 12,000 tokens and 2 hours. The change deletes one line of internal code (`alternatives.py:1804`) and one cuts-table entry (`alternatives_cuts.json:15`).
