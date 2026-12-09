# Design

## Decisions
- Add `!=4.2.8` to the existing skip list of `fastmcp` and `fastmcp-slim`. The spec of `renovate-service` requires named skips, so a later release stays a candidate with no edit that removes a range.
- Keep `fastmcp==4.2.5` in `pyproject.toml`. It is the highest release that `pydantic-ai-slim` `2.80.0` allows.

## Rejected alternatives
- A range cap `<4.2.6`. Rejected by the requirement of `renovate-service` and by the design of the archived change `2026-12-06-8841-skip-pydantic-ai-2-79`: a range cap blocks every later release until a person edits the file, so a release after the cap lifts would never open a pull request.
- Remove the direct `fastmcp` pin. Rejected: the code imports `fastmcp`, and `pydantic-ai-slim` brings only `fastmcp-slim`.
