# Tasks

## 1. Class, source and offers

Kind: behavior. Reads: `src/devops_cli/roadmap/page_fetch.py`, `src/devops_cli/roadmap/agent_run.py`. Changes: `src/devops_cli/roadmap/page_fetch.py`, `src/devops_cli/roadmap/agent_run.py`, `src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/roadmap/ask_tools.py`, `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/telemetry/instruments.py`, `tests/roadmap/test_roadmap_page_fetch.py`, `tests/roadmap/test_roadmap_alternatives.py`, `tests/roadmap/test_roadmap_ask_tools.py`.

- [x] 1.1 Tests for the error class `refused`, the label `source`, and the offers of `github_repository`, `deps_dev_package`, `research_lookup` and `research_grep` fail first.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_page_fetch.py tests/roadmap/test_roadmap_alternatives.py tests/roadmap/test_roadmap_ask_tools.py -q -n 4`
- [x] 1.2 `refused_answer`, `PageFetch.comment_urls`, the offers and the new message.
  - Verification: `$ uv run pytest tests/roadmap tests/telemetry -q -n 4`

## 2. Documents

- [x] 2.1 The spec, `docs/TELEMETRY.md` and the three documents of the URL rule state the change.
  - Verification: `$ uv run devops docs check`
