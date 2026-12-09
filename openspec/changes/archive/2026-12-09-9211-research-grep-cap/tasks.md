# Tasks

## 1. Capped match lines

Kind: behavior. Reads: `src/devops_cli/roadmap/ask_tools.py`, `src/devops_cli/roadmap/ask_index.py`, `src/devops_cli/roadmap/agent_run.py`. Changes: the same files, `src/devops_cli/roadmap/refine/refine_investigation.py`, `tests/roadmap/test_roadmap_ask_tools.py`, `tests/roadmap/test_roadmap_ask_index.py`.

- [x] 1.1 Tests for the capped lines, the cut metric, the expiry, the single page, the page limit, no input and a bad pattern fail first.
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_ask_tools.py tests/roadmap/test_roadmap_ask_index.py -q`
- [x] 1.2 `ResearchAsk.grep` and `ResearchIndex.grep` do the work, and the cut helpers move to `agent_run.py`.
  - Verification: `$ uv run pytest tests/roadmap -q -n 4`

## 2. Documents

- [x] 2.1 The spec `roadmap-ask-tools` and the two documents of the tool name the new answer.
  - Verification: `$ uv run devops docs check`
