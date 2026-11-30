# Tasks

## 1. The rule covers the prompt class and skips the example mark

Kind: behavior. Reads: `src/devops_cli/docs/path_collector.py`, `tests/docs/test_docs_path_collector.py`. Changes: `tests/docs/test_docs_path_collector.py`, `src/devops_cli/docs/path_collector.py`.

- [ ] 1.1 Add a test to `tests/docs/test_docs_path_collector.py` that a prompt document with a stale path fails, and that a prompt document with a span followed by `*(example)*` or `_(example)_` gives no finding for that span
  - Verification: `$ uv run devops ci test tests/docs/test_docs_path_collector.py` fails on the base
- [ ] 1.2 Run `check_documented_paths` over the prompt class and recognise the example mark beside the target mark in `src/devops_cli/docs/path_collector.py`
  - Verification: `$ uv run devops ci test tests/docs/test_docs_path_collector.py` passes

## 2. The prompts mark their illustrative paths

Kind: documents. Changes: `src/devops_cli/ai/tasks/roadmap_refine_investigation.md`, `src/devops_cli/ai/tasks/roadmap_refine_reply.md`, `src/devops_cli/ai/tasks/roadmap_stage_change.md`, `src/devops_cli/ai/tasks/roadmap_stage_coder.md`.

- [ ] 2.1 Add the mark `*(example)*` after each illustrative path of the four prompt documents
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- None.
