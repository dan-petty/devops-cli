# Tasks

## 1. The alternatives toolset offers no comment read tool

Kind: behavior. Reads: `src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/roadmap/alternatives_phases.py`, `tests/roadmap/test_roadmap_alternatives.py`, `tests/roadmap/test_roadmap_item_comments.py`. Changes: `src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/roadmap/alternatives_phases.py`, `tests/roadmap/test_roadmap_alternatives.py`, `tests/roadmap/test_roadmap_item_comments.py`.

- [ ] 1.1 Write the failing tests. In `tests/roadmap/test_roadmap_alternatives.py`, replace the 3 tests of the conditional tool (`test_the_check_offers_read_comment_exactly_when_the_request_names_it`, `test_the_check_offers_read_comment_when_older_job_comments_are_index_lines`, `test_the_tools_of_a_run_hold_read_comment_only_when_the_request_lists_comments`, lines 4387-4420) with `test_the_check_offers_no_read_comment_when_older_job_comments_are_index_lines`, over the helper `_tools_and_note` (lines 4381-4385): the item has 2 job comments of 2,500 words, so the older one is an index line, and the test asserts that the tool names of the run hold no `read_comment`, hold `search_web` and `read_adr`, and that the request holds no `note` key. Keep the tool list assertions at lines 644-657. In `tests/roadmap/test_roadmap_item_comments.py`, change `test_the_alternatives_request_shows_newest_whole_indexes_older_and_names_read_comment` (lines 262-275) to `test_the_alternatives_request_shows_newest_whole_and_indexes_older`: it asserts that the request holds no `note` key and no `read_comment` text, that the newest job comment is whole, and that the older one is an index line with `about`. Keep `CommentReader` and its 4 tests in that file, among them `test_read_comment_returns_the_whole_text_of_an_indexed_job_comment` (line 278). Watch the two changed tests fail before the code change.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_alternatives.py -k "no_read_comment or tool"`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_item_comments.py`
- [ ] 1.2 In `src/devops_cli/roadmap/alternatives.py`, delete `AlternativesTools.read_comment` (lines 705-716), the fields `comments` and `comments_indexed` (lines 539-545), the `if self.comments_indexed:` branch of `tools()` (lines 746-747), `_READ_COMMENT_NOTE` (lines 1059-1061), the helper `comments_indexed` (lines 1080-1083), the `document["note"]` assignment (lines 1150-1151), and in the check the `CommentReader` build, the `comments=` argument and the `comments_indexed=` argument (lines 1957, 1962, 1965). Drop the imports that the deletion leaves unused (`CommentReader`, `CONST_ROADMAP_REFINE_TOOL_MAX_CHARS`), and in the docstring of `job_comments_fit` name only the fit of the request. Keep `job_comments_fit`, `_JOB_FORM` and the index lines of the older job comments.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_alternatives.py -k "no_read_comment or tool"`
  - Verification: `$ ! git grep -n -E "read_comment|comments_indexed|_READ_COMMENT_NOTE" src/devops_cli/roadmap/alternatives.py`
- [ ] 1.3 In `src/devops_cli/roadmap/alternatives_phases.py`, delete the field `comments_indexed` of `AlternativesInput` (line 502), the `comments_indexed=` argument of the prepare phase (line 675) and of the agent phase (line 727), the `held` and `reader` lines (lines 719-720) and the `comments=` argument (line 724). Keep `SerializedComment` and the field `comments` of `AlternativesInput`, which give the `comment_urls` of `PageFetch` (lines 709-715). Drop the imports that the deletion leaves unused (`comments_indexed`, `CommentReader`, `HeldComment`, `CONST_ROADMAP_REFINE_TOOL_MAX_CHARS`).
  - Verification: `$ uv run pytest -n 4 tests/roadmap/phases/test_roadmap_phase_prepare.py tests/roadmap/phases/test_roadmap_phase_agent.py`
  - Verification: `$ ! git grep -n -E "read_comment|comments_indexed|CommentReader" src/devops_cli/roadmap/alternatives_phases.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/alternatives.py src/devops_cli/roadmap/alternatives_phases.py`

## 2. Checks of the repository

Kind: other. Reads: `k8s/devops/monitoring/prometheus-rules-values.yaml`, `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml`. Changes: none.

- [ ] 2.1 Run the rule tests of the group `roadmap-service-tools` with no change to its fixture, the targeted tests of the alternatives check and the lint target of the repository. The alert rule, `tests/fixtures/prometheus_rules/roadmap_service_tools_tests.yaml` and `docs/CLUSTER.md` keep no `read_comment` case to change: `git grep -n read_comment tests/fixtures/prometheus_rules/ k8s/devops/monitoring/` prints no line.
  - Verification: `$ uv run pytest -n 0 tests/prometheus/test_k8s_monitoring_alerting.py -k "test_promtool_accepts_every_alert_rule or test_every_active_product_alert_has_a_row_in_the_alerting_table"`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_alternatives.py -k "no_read_comment or tool"`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_item_comments.py tests/roadmap/phases/test_roadmap_phase_prepare.py tests/roadmap/phases/test_roadmap_phase_agent.py`
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change as the last commit of the pull request, after every task is ticked and the checks pass: `uv run devops openspec archive 10780-warning-alert-roadmapservicetoolunused`.
- Pending an agent: after the release that carries this change is deployed to homelab, run `uv run devops prometheus query 'devops_cli_roadmap_tool_calls_total{tool="read_comment", toolset="alternatives"}' --format json` and `uv run devops prometheus query 'ALERTS{alertname="RoadmapServiceToolUnused"}' --format json`, and post in one comment on #10780 the time of the last sample of that series and that no `RoadmapServiceToolUnused` alert names the toolset `alternatives` 7 days after that sample.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
