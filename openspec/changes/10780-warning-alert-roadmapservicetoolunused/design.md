# Design: #10780

## Context

See `proposal.md` - Why.

The alternatives check builds its tools in `AlternativesTools`
(`src/devops_cli/roadmap/alternatives.py:521-753`). `tools()` returns `search_web`,
`deps_dev_package` and `read_adr`, adds `github_repository` when the run has a store, adds
`read_comment` when the field `comments_indexed` is true, and adds `fetch_page` and the two
research tools when the run has page fetch and research (`:737-753`). The check sets
`comments_indexed` from the fit of the job comments of the item
(`comments_indexed(job_comments_fit(held))`, `:1958-1965`), and the same fit gives the index lines
of `job_comments` and, when older job comments are index lines or some are left out, the `note` key
of the request (`:1148-1151`, `_READ_COMMENT_NOTE` at `:1059-1061`).

The metric side: the investigation calls `start_run` for each tool that the run offers
(`src/devops_cli/roadmap/refine/refine_investigation.py:1090-1095`), and `start_run` sends
`devops_cli_roadmap_tool_calls_total` with the value 0 for each name
(`src/devops_cli/roadmap/tool_metrics.py:474-486`, docstring at `:12-13`). The rule
`RoadmapServiceToolUnused` (`k8s/devops/monitoring/prometheus-rules-values.yaml:549-572`) fires
when the calls of a tool over 7 days are 0, the series has a sample 7 to 14 days ago, and the
toolset had runs in the 7 days. Its comment states that a tool that leaves the toolset keeps its
alert until its series leaves the 7 days (`:556-557`).

A `promtool test rules` probe of the group `roadmap-service-tools`, taken from
`k8s/devops/monitoring/prometheus-rules-values.yaml` at this commit, shows the window of the rule
for the series `devops_cli_roadmap_tool_calls_total{job="roadmap-alternatives",
instance="roadmap-alternatives-alternatives", row="alternatives", toolset="alternatives",
tool="read_comment", outcome="ok"}` with the values `0x150 _x300` (samples each hour for 150 h,
then none), next to the alternatives run histogram
`devops_cli_roadmap_tool_calls_per_run{...}` with the values
`{{schema:0 sum:0 count:1 buckets:[1]}}+{{schema:0 sum:3 count:1 buckets:[1]}}x400`:

- the series ends 151 h before the evaluation (6 days) → the rule fires with the summary `Tool
  read_comment of the toolset alternatives had no call in 7 days`;
- the series ends 169 h or 241 h before the evaluation (7 and 10 days) → the rule stays quiet.

So one alternatives run that offers the tool keeps the alert firing for the next 7 days, and the
rule stops on its own 7 days after the last sample of the series.

The WorkflowTemplate `roadmap-alternatives` runs the check in three phases. `prepare` writes
`AlternativesInput` to `work/input.json`, and `agent` reads it and rebuilds the tools
(`src/devops_cli/roadmap/alternatives_phases.py:490-503`, `:641-677`, `:704-728`). The input holds
the trusted comments twice for two purposes: `comments_indexed` for the tool, and `comments` for
the `comment_urls` of `PageFetch` (`:709-715`) and for the `CommentReader` (`:719-720`).

The alternatives row is the only row of the Service that offers a comment read tool at this commit:
`git grep -n "def read_comment" src/devops_cli/` prints `src/devops_cli/roadmap/alternatives.py:705`
and no other tool. The registry `src/devops_cli/roadmap/tools.py` holds no `read_comment` since the
change #8435 (merged) that removed the legacy toolsets, and `tests/roadmap/test_roadmap_tools.py:104-139`
asserts that it stays out. The request note of the stage row (`_REQUEST_NOTE`,
`src/devops_cli/roadmap/item_comments.py:54-60`) and `docs/roadmap/stage.md:103` still name the tool,
which is a defect of that row and not of this item.

The runbook row of the alert (`docs/CLUSTER.md:202`) gives two actions: change the description of
the tool in the task prompt, or remove the tool from the toolset.

The change #10048 (merged) of 2026-12-16 fixed this rule (its sum over `row` and its Job selector)
and kept the tool. Its design gives two reasons: an older comment that the request indexes would have no
tool to read it, and on live Prometheus no run offered the tool after the release of #9225 (closed) on
2026-12-10T02:41:37Z, so the alert was the rest of the old series. Its risk line says that a tool
that a run offers rarely can alert again, and a person decides. The alert of 2026-12-19 fires on a
sample after 2026-12-10, so a run offered the tool again and no run called it; this item decides,
and the runbook row names removal as an action.

## Goals / Non-Goals

**Goals:**

- Remove one tool from one row: the alternatives toolset no longer holds `read_comment`, its
  request no longer holds the `note` key, and the prepare phase carries no `comments_indexed` key.
- Keep the comment window: the newest job comments come whole, each older job comment stays one
  index line with its `about`, and the person replies stay whole in `replies`.
- Prove with tests that an alternatives run whose request indexes older job comments has no
  `read_comment` and no `note`, and that the other tools stay.

**Non-Goals:**

- No change to the alert rule, its group, its expression, its description, the promtool fixture or
  the Alerting tables. The rule holds no list of tool names by design (`:549-551`).
- No change to the comment window or the request note of the stage and implement rows
  (`src/devops_cli/roadmap/item_comments.py:54-69`), to `docs/roadmap/stage.md`, or to
  `CommentReader` of `src/devops_cli/roadmap/item_comments.py:404`.
- No change to the fit of the job comments (`job_comments_fit`, the 4096-token budget,
  `AlternativesJobForm`), to the prompt `src/devops_cli/ai/tasks/roadmap_alternatives.md`, or to
  `PageFetch` and its comment URLs.
- No new test of the alert rule: the rule is unchanged.

## Decisions

- **Delete the tool, its two fields and its offer branch.** `uv run python -c "from
  devops_cli.roadmap.alternatives import AlternativesTools; print([t.name for t in
  AlternativesTools(comments_indexed=True).tools()])"` prints `['search_web', 'deps_dev_package',
  'read_adr', 'read_comment']` at this commit, and the probe of the rule shows that one run with
  that offer keeps the alert for 7 days. With no `read_comment` in `tools()`, `start_run` sends no
  sample for it, the series ends, and the rule cannot fire for it again. This follows the second
  action of the runbook row (`docs/CLUSTER.md:202`) and the evidence of the merged pull request
  #9280: 0 calls in 617 alternatives runs and 3,656 requests in the 7 days to 2026-12-09. It reverses
  the decision 3 of the change #10048 (merged), which had no later alert to read: the alert of 2026-12-19
  gives that evidence.
- **Delete the `note` key with the tool.** The note holds one sentence, "Older comments are
  indexed: read a comment whole with `read_comment`." (`_READ_COMMENT_NOTE`,
  `src/devops_cli/roadmap/alternatives.py:1059-1061`) and speaks of the tool only. A note with no
  reading tool instructs nothing, and the entries of `job_comments` name their first line `about`
  next to `text` of the whole entries (`src/devops_cli/roadmap/item_comments.py:310-349`). The
  prompt keeps the sentence that a comment in `job_comments` is a report of another roadmap job
  (`src/devops_cli/ai/tasks/roadmap_alternatives.md:5`).
- **Keep `AlternativesInput.comments`, delete `comments_indexed`.** The agent phase reads the
  trusted comments of the input for the `comment_urls` of `PageFetch`
  (`src/devops_cli/roadmap/alternatives_phases.py:709-715`), so `SerializedComment` and the
  `comments` field stay. The field `comments_indexed` (`:502`) and the reader build (`:719-720`)
  serve the tool only and go.
- **Keep `CommentReader` and its 4 tests.** After the change no module of `src/` uses the class
  (`git grep -c CommentReader src/devops_cli/` prints its 3 lines in
  `src/devops_cli/roadmap/item_comments.py` and nothing else). The change leaves it because the
  tool that it implements is still the text of the stage row: the request note
  `_REQUEST_NOTE` (`src/devops_cli/roadmap/item_comments.py:54-60`) and `docs/roadmap/stage.md:103`
  name `read_comment`. Deleting the reader here would decide the comment window of the stage row
  too, which the issue does not name. Open Question 1 records the defect.
- **Keep the alert rule and the fixture.** The fixture
  `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml` holds no `read_comment` case
  (`git grep -n read_comment tests/fixtures/prometheus_rules/` prints no line), so the rule tests
  pass with no edit. The rule needs no list of tool names, because its series come from `start_run`
  (`k8s/devops/monitoring/prometheus-rules-values.yaml:549-557`).
- **Change the capability `roadmap-alternatives/agent`.** The requirement "Comment window for
  alternatives" (`openspec/specs/roadmap-alternatives/agent/spec.md:68-73`) loses its `read_comment`
  clause, the requirement "Read a job comment in full" (`:75-88`) is removed, and a new
  requirement states that the check offers no comment read tool. The capability holds 11
  requirements, under the limit of 80, so it stays one capability.

## Rejected alternatives

- **Change the description of the tool in the prompt, as the first action of the runbook row
  says.** The prompt `src/devops_cli/ai/tasks/roadmap_alternatives.md` names no `read_comment`
  since #9280 (merged) (`git grep -n read_comment src/devops_cli/ai/tasks/` prints no line), and the request
  note that named it reached 3,656 requests with 0 calls in the 7 days to 2026-12-09. A better
  sentence in the same note would offer a tool that the model has already ignored, and the alert
  would stay active.
- **Keep the tool, as the decision 3 of the change #10048 (merged) says, because an older job comment
  that the request indexes would have no tool to read it.** That change read live Prometheus on
  2026-12-16 and found the last sample of the series at 2026-12-10T02:41:37Z, so it had no call
  count for the value of the tool
  (`openspec/changes/archive/2026-12-16-10048-warning-alert-roadmapservicetoolunused/proposal.md`).
  The alert of 2026-12-19 shows a later sample: a run offers the tool again and no run calls it. The
  tool then keeps the alert active with no call to show for it, and the index line with `about`
  stays the text that the check reads.
- **Allowlist the name in the rule, such as `tool!="read_comment"` with the label `toolset`.**
  The rule comment states that the rule needs no list of tool names
  (`k8s/devops/monitoring/prometheus-rules-values.yaml:549-551`), and a name in the selector keeps
  the tool in the toolset: the model still receives its schema on the runs whose request indexes
  older job comments, and the alert can find no other conditionally offered tool.
- **Delete `CommentReader` and its 4 tests with the tool.** The alternatives row is the only row
  that offers the tool at this commit (`git grep -n "def read_comment" src/devops_cli/` prints
  `src/devops_cli/roadmap/alternatives.py:705` only), so the class would have no user. The issue
  names one tool of one toolset, and the request note of the stage row
  (`src/devops_cli/roadmap/item_comments.py:54-60`) and `docs/roadmap/stage.md:103` still name the
  tool: a change that deletes the reader must first decide what the stage row does with a comment
  that the budget left out. That is another item.
- **Raise the budget of the job comments so that none is indexed, and keep the tool.** The
  request would grow past its room: `fit_comments` cuts by tokens
  (`src/devops_cli/roadmap/item_comments.py:194-243`), the test of
  `tests/roadmap/test_roadmap_item_comments.py:262-275` exceeds a budget of 300 tokens with 2
  comments of 50 words, and the check request is bounded by the context window of the task
  (`alternatives_request`, `max_comment_tokens`). A tool that stays in the toolset still costs its
  schema on each run that offers it.
- **Keep the tool and wait for the alert to stop.** The probe of the rule shows that the alert
  fires 7 days after the last run that offered the tool, and such a run happens as often as an
  item holds job comments past the budget of 4096 tokens. The owner of the alert sees the same
  warning again.

## Risks / Trade-offs

- **[The model can read only the first line of an older job comment in the alternatives
  request.]** → The newest job comments come whole in `job_comments`, the person replies come whole
  in `replies`, and the prompt frames `job_comments` as context for the check
  (`src/devops_cli/ai/tasks/roadmap_alternatives.md:5`). The 7 days to 2026-12-09 show 0 reads of
  the tool that read a comment whole, so no check lost text that it read.
- **[The alert `RoadmapServiceToolUnused` can stay active up to 7 days after the release that
  carries this change.]** → The rule keeps a tool that left the toolset until its series leaves the
  7 days (`k8s/devops/monitoring/prometheus-rules-values.yaml:556-557`), which the probe of the
  rule shows: a series that ends 6 days before the evaluation fires, and one that ends 7 days
  before stays quiet. The agent check of `tasks.md` reads the series and the alert after that.
- **[The calls of the row `alternatives` in the 7 days to 2026-12-19 were not read in the planning
  checkout.]** → The alert text of #10780 gives 0 calls in 7 days and the merged pull request #9280
  gives 0 calls in 617 alternatives runs in the 7 days to 2026-12-09. The change removes a tool
  that both reports show unused, and the agent check reads the live series after the merge.

## Open Questions

- **The request note of the stage row still names the tool `read_comment`.** `_REQUEST_NOTE`
  (`src/devops_cli/roadmap/item_comments.py:54-60`) tells the model to read a comment whole with
  `read_comment`, and `docs/roadmap/stage.md:103` says the same of the stage job, but
  `src/devops_cli/roadmap/tools.py` holds no such tool since #8435 (merged)
  (`tests/roadmap/test_roadmap_tools.py:104-139`). This change is about the alternatives row, and it
  makes no row of the Service hold the tool: a later item decides whether the stage row gets a
  comment read tool again or the note and the document stop naming one.
- **Does the alert `RoadmapServiceToolUnused` fire in the same way for another tool that a row
  offers only in some runs?** `fetch_page` and the two research tools are offered only when
  `page_fetch` and the research settings are on (`src/devops_cli/roadmap/alternatives.py:748-752`),
  and `read_adr` in the alternatives row sits on the ADRs in force. This change does not touch the
  rule: the issue names one tool of one toolset. A later item can decide whether the rule should
  count one series for the tools of a row or a series for each tool of each run.
- **How many alternatives runs in the 7 days to 2026-12-19 held older job comments as index
  lines?** This checkout has no Prometheus credential, so the planning run read no series. The
  answer changes no task: the tool goes in either count.
