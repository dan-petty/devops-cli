# Tasks

## 1. Try later hits in research_lookup

Kind: behavior. Reads: `src/devops_cli/roadmap/ask_tools.py`, `src/devops_cli/roadmap/page_fetch.py`, `src/devops_cli/roadmap/agent_run.py`, `src/devops_cli/roadmap/tool_metrics.py`, `tests/roadmap/test_roadmap_ask_tools.py`. Changes: `tests/roadmap/test_roadmap_ask_tools.py`, `src/devops_cli/roadmap/ask_tools.py`.

- [x] 1.1 Write the failing tests first in `tests/roadmap/test_roadmap_ask_tools.py`. Use the existing `_ask`, `fake_pages` fixture, `SearchHit` and `patch("devops_cli.roadmap.ask_tools.web_search", ...)`. The first test is the re-scope case: a fake search returns three hits, `fake_pages.page_of` refuses the first URL and returns a `PageText` for the second. Assert that `ask.lookup` returns the second page text, its metadata is `ToolOutcome.OK`, `page_of` is called for the first and second URLs in order and not for the third, and the second page is stored. Add tests that every hit fails with an error and returns the error of the last hit with metadata `ToolOutcome.ERROR`, and that every hit is refused and returns the last refused outcome with error class `refused`. Add a test that an empty first page continues to a second page with text. Add a test that the loop stops at the page fetch limit: five hits, every fetch fails, the fetch count is 3 and the returned outcome is the third error, not the limit refusal. On the base, these tests fail because `lookup` calls `page_of` only for `hits[0]`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_ask_tools.py` (fails before 1.2, passes after)
- [x] 1.2 Change `ResearchAsk.lookup` in `src/devops_cli/roadmap/ask_tools.py` to try each hit from `web_search` in order after `self.pages.offer(hit.url for hit in hits)`. Stop at the first `PageText` and keep the existing store and frame steps. Stop the loop when the per-run page fetch limit is reached, and return the outcome of the last attempt that made a request. When no hit gives a `PageText`, return the last `ToolReturn` outcome unchanged. Put the loop in a small helper in the same module so `lookup` stays under the complexity and nesting caps in `CONTRIBUTING.md` Quality limits. Do not change `web_search`, `PageFetch`, `tool_metrics.py` or the alert rule.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_ask_tools.py tests/roadmap/test_roadmap_research_measure.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/ask_tools.py tests/roadmap/test_roadmap_ask_tools.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/ask_tools.py`

## 2. Document the fallback across hits

Kind: documents. Reads: `docs/roadmap/alternatives.md`, `docs/roadmap/refine.md`, `src/devops_cli/roadmap/ask_tools.py`. Changes: `docs/roadmap/alternatives.md`, `docs/roadmap/refine.md`.

- [x] 2.1 Update the `research_lookup` sentence in `docs/roadmap/alternatives.md` and `docs/roadmap/refine.md`. Replace "fetches the top page" with the behavior: it tries the hits that the search returned in order, fetches the first hit whose page is read, and returns the outcome of the last attempt when no page is read. Write the prose in ASD-STE100. Do not change `docs/CLUSTER.md` or the alert row.
  - Verification: `$ ! git grep -n "fetches the top page" docs/roadmap/alternatives.md docs/roadmap/refine.md`
  - Verification: `$ uv run devops docs check`

## 3. Integration checks

Kind: other. Reads: `openspec/changes/10170-warning-alert-roadmaptoolerrorsrise/.openspec.yaml`. Changes: none.

- [x] 3.1 Run the targeted tests.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_ask_tools.py tests/roadmap/test_roadmap_research_measure.py tests/roadmap/test_roadmap_alternatives.py`
- [x] 3.2 Prove that the change folder and the documents are valid. Both commands pass on the base too.
  - Verification (regression guard): `$ uv run devops docs check && uv run devops openspec validate 10170-warning-alert-roadmaptoolerrorsrise --strict`

## Workflow follow-up

The code and the documents of tasks 1 and 2 are on the branch of pull request #10344. #10170 stays open, because its alert also fires for other tools, so this change stays active until the pull request that closes #10170 archives it.

- Archive the change with `uv run devops openspec archive 10170-warning-alert-roadmaptoolerrorsrise` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed, run `uv run devops prometheus query 'sum(increase(devops_cli_roadmap_tool_calls_total{row="alternatives",tool="research_lookup",outcome=~"error|refused"}[1d])) / sum(increase(devops_cli_roadmap_tool_calls_total{row="alternatives",tool="research_lookup"}[1d]))'` and `uv run devops roadmap eval grades`, and post the `research_lookup` error ratio and error classes for row `alternatives` in one comment on #10170. The error ratio should fall below the 24-hour ratio of 26.5% that the issue comment reports, and no new `research_lookup` errors should come from a refused or failed first page.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
