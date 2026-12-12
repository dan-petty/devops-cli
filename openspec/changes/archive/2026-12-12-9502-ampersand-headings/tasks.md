# Tasks

## 1. Documents

- [x] 1.1 Replace the ampersand with "and" in the four linked headings and in the heading of the generator of `docs/TELEMETRY.md`
  - Verification: `$ ! git grep -nE "^#+ .*(Governance & Hierarchy|Tooling & Capabilities|Recovery & Troubleshooting|Tracing & W3C)" -- docs src/devops_cli/docs/generator.py`
- [x] 1.2 Update the links and the comment that name the four anchors
  - Verification: `$ uv run pre-commit run rumdl-check --all-files --hook-stage manual`
- [x] 1.3 Regenerate the documents
  - Verification: `$ uv run devops docs check`
- [x] 1.4 Test that the generated `docs/TELEMETRY.md` names the linked tracing heading without an ampersand
  - Verification: `$ uv run pytest -n 4 tests/docs/test_docs.py -k linked_tracing`
