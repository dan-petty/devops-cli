# Tasks

## 1. Behavior

- [x] 1.1 Write failing unit tests covering source loading, allow-list refusal, JSON/RSS/CSAF/curated-page collectors, deduplication, revision, injection omission, zero files in repo tree, and CLI dry-run/ingest (`tests/research/test_ingest.py` and `tests/commands/test_research_ingest.py`).
  - Kind: behavior.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/research/test_ingest.py tests/commands/test_research_ingest.py`
- [x] 1.2 Add `feedparser==6.0.14`, extract shared `read_bytes` helper in `devops_cli.http.public_api`, implement `.devops/research-sources.toml`, `devops_cli.research.sources`, `devops_cli.research.ingest`, language strings, and `devops research ingest` CLI command so all tests pass.
  - Kind: behavior.
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/research/test_ingest.py tests/commands/test_research_ingest.py tests/http/ tests/ai/research/test_research_store.py`

## 2. Documents

- [x] 2.1 Regenerate CLI documentation and verify `devops docs check` and full `make lint`.
  - Kind: documents.
  - Verification: `$ unset VIRTUAL_ENV && uv run devops docs generate && uv run devops docs check && make lint`

## Workflow follow-up

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
