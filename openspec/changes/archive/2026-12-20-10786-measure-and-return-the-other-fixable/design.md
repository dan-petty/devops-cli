# Design

## Context

See `proposal.md` - Why for the defect. The state that shapes the change:

- `_refusal_reason` (`src/devops_cli/roadmap/alternatives.py:1187-1206`) gives the reason code of a refused reply: `skip_only`, `job_verdict`, `no_search`, `no_tool`, `no_facts` or `url`. `_OutputChecker.check` (`alternatives.py:1784-1806`) is called through `output_check` (`alternatives.py:1991`). It keeps the `returns > 0` guard, then uses the rule band when `chain.mode is Mode.ON`, and else returns `_retry_message` for the tuple `("job_verdict", "no_search", "no_facts", "skip_only")` (`:1804`).
- The rule `reply_fixable_rule` (`alternatives_reply_fixable.py:36-49`) gives `Band.REVIEW` when the code is in `load_fixable_codes()` and differs from `earlier_code`, else `Band.CONTINUE`. `load_fixable_codes` (`:28-33`) reads `report.fixable_codes` of `alternatives_cuts.json` (`:8-16`).
- A stopped run gets its code from `_stopped_code` (`alternatives.py:1754-1762`): `schema_broken`, `output_limit`, `invalid_arguments`, `timeout` or the lowered reason. `_stopped_failure` (`alternatives.py:1810-1839`) records the rule band and a `CheckFailure`; no return exists on that path.
- `investigate` gives a reply that breaks the output schema `CONST_ROADMAP_REFINE_INVESTIGATION_RETRIES` = 2 retries (`refine_investigation.py:1059-1072`, `src/devops_cli/config/constants.py:4118`), so a broken reply stops the run after 3 requests (`tests/roadmap/refine/test_roadmap_refine_investigation.py:1391`).
- The result line of the alternatives job holds `reason` as a name and `returns` as a count (`job_result.py:575-635`, `:231-236`). The grade queries read it through `RESULT_LINES` (`job_grade_report.py:320-335`).
- The default perimeter egress of the `devops` namespace (`k8s/devops/networkpolicy.yaml:28-116`) admits DNS, the LLM gateway and cache, Qdrant, the OTLP collector and public HTTPS, and no namespace `logging` on TCP 3100. `grep -rn "3100" k8s/devops/networkpolicy*.yaml` names only the usage-errors, project-review, grade-check, funnel and outcome-fit pods. The stage pods get only Alertmanager in addition (`k8s/devops/networkpolicy.yaml:155-180`), and the implement jobs run as runner Job pods (`k8s/devops/cronjob-runner.yaml`), which the default policy selects.

## Goals / Non-Goals

**Goals:**
- One list of codes that a refused reply returns once: the `fixable_codes` table of the cuts file.
- A retry message of its own for `no_tool` and `url`, sent on that one return.
- A run that stopped with `schema_broken` gives the band `continue` and no return.
- A named census command that posts the 7-day counts of `no_tool`, `url` and `schema_broken` in one comment on #10786.

**Non-Goals:**
- Switch the point to the mode `on`, or change the mode of the point.
- Add a second run for a stopped run, or any new retry mechanism.
- Add a command, an option, a setting, a metric, a library or an egress policy.
- Change the rule of the mode `on`.

## Decisions

- **Read the table in `_OutputChecker.check`.** Import `load_fixable_codes` from `alternatives_reply_fixable` in `alternatives.py` beside `REPLY_FIXABLE` (`:169`). In `check`, keep the `self.returns > 0` guard and the `chain.mode is Mode.ON` branch. In the branch for a mode that is not `on` (and for no chain, the mode `off`), return `_retry_message(...)` with `self.returns += 1` when `code in load_fixable_codes()`, else `None`. The rule already reads the same table (`alternatives_reply_fixable.py:46`), so the rule band and the job path agree on one file. Above the read, a comment states why `no_tool` and `url` stay: `_refusal_reason` returns both from a reply (`alternatives.py:1200`, `:1205`), and the checker can return each once, so a 7-day count of 0 is a sample and not proof that the code cannot occur. That comment is the acceptance's "a comment says why it stays".
  - Rejected: keep the tuple and add the two codes to it. The rule and the checker would still hold two lists; the next code of the table would repeat the defect. Evidence: the tuple of `alternatives.py:1804` has four codes while `alternatives_cuts.json:8-16` holds seven, and `schema_broken` in the table while the checker never sees it.
- **Decide each member of the set that the issue names.** The set has 3 members of the 7 codes in the table (count at the plan run: `alternatives_cuts.json:8-16` lists 7; `_refusal_reason` can give 6 of them).
  - `no_tool`: allowlisted (kept in the table). Reason: `_refusal_reason` gives it (`alternatives.py:1200`), the rule gives it `review` (`alternatives_reply_fixable.py:46`), and the checker can return it once with a message of its own.
  - `url`: allowlisted (kept in the table). Reason: `_refusal_reason` gives it (`alternatives.py:1205`) for a reply that cites a URL no tool returned, and the checker can return it once with the URL in its message.
  - `schema_broken`: removed from the table. Reason: no reply path yields it. `_stopped_code` gives it to an `InvestigationStopped` run (`alternatives.py:1754-1757`), `_stopped_failure` has no return path (`:1810-1839`), and the run already spent the 2 output retries of `investigate` (`refine_investigation.py:1059-1072`, `constants.py:4118`).
- **A message of its own for each code of the table that a reply can give.** In `_retry_message` (`alternatives.py:1175-1184`), return `texts.alternatives_retry_no_tool.format(verdict=reply.verdict.value)` for `no_tool`, and for `url` the message `texts.alternatives_retry_url.format(url=unknown[0])` with the first URL of `_unknown_urls(reply, tools)` (`alternatives.py:1209-1213`), or `text` when that list is empty. In `src/devops_cli/lang/en/messages.py`, add the two strings beside `alternatives_retry_facts` (`:3561-3565`) in the same form: what the next reply must hold, and which rule refuses. The `url` refusal message holds `{url}` (`messages.py:3546`), and the retry message holds the same first URL. The `return text` fallback stays for a code of the table without a message of its own.
- **The census is a post-merge check.** Both the plan run and the implement job hold no route to Loki: `uv run devops k8s logs --metrics` from the plan container exits `ConnectError: [Errno 111] Connection refused` after 4 attempts, and the default perimeter (`k8s/devops/networkpolicy.yaml:28-116`) admits no namespace `logging` on TCP 3100 for the stage pods or the runner Job pods. So the 7-day counts of `no_tool`, `url` and `schema_broken` are unverified in this change. The census is a `Pending an agent` bullet with this command, which the inbox agent runs on the host that holds the cluster token (`docs/roadmap/inbox.md:3,31,76`):

  ```sh
  uv run devops k8s logs --metrics -q 'sum by (reason) (count_over_time({namespace="devops", container=~"service|stage|prepare|publish|main"} |= "roadmap job result:" | json message | drop __error__, __error_details__ | line_format "{{ or .message __line__ }}" |~ "^roadmap job result: job=alternatives .* result=refused " | regexp " reason=(?P<reason>\\S+)" [7d]))'
  ```

  The pipeline is the one of `RESULT_LINES` (`job_grade_report.py:320-335`); the filter keeps the refused alternatives lines, and `regexp` extracts the `reason` field of the result line (`job_result.py:620-624`) as a label. `--metrics` sends one instant query at now (`logql.py:604-640`), so `[7d]` is the last 7 days. The bullet names the result: the review agent posts the count of each of the three codes in one comment on #10786.
  - Rejected: make the census the `verify` of the first task group. The implement pod cannot run the command, so the group fails on its environment and the implement job stalls; a task verification must pass in the job. Evidence: `k8s/devops/networkpolicy.yaml:28-116` and the connection error above.
  - Rejected: use `devops roadmap eval grades --by-model`. It groups result lines by `failure_class` and not by `reason` (`job_grade_report.py:337-341`), so it gives no count of a refused reason code.

## Risks / Trade-offs

- The default mode of the tests is `off`, and the off path now returns once for `no_tool` and `url`. Tests of `tests/roadmap/test_roadmap_alternatives.py` that refuse a reply for `no_tool` or `url` and assert a fixed request count or `returns=0` will see one more request (the last scripted reply repeats) and `returns=1` on the failure. → The tasks run the file and update the affected assertions: the failure keeps its reason code and gains `returns=1`.
- `test_mode_shadow_records_band_without_retry` (`tests/roadmap/test_roadmap_alternatives_reply_fixable.py:252`) asserts no return in shadow for `no_tool`, which contradicts the off-path return of the mode `off`; the modified requirement of `roadmap-alternatives/search` states the new behavior, and the tasks replace the test.
- A code with a 7-day count of 0 stays in the table. → The source comment in `alternatives.py` and this design give the reason, which is the acceptance's alternative to removing the code; the census comment on #10786 gives the counts.

## Open Questions

- Whether `no_tool` or `url` ended a refused `alternatives` run in the last 7 days. The census after the merge gives the counts in one comment on #10786. The code change does not depend on the answer: a count of 0 keeps the code in the table, with the source comment that states why.
