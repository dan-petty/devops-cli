# Proposal

## Why

`devops brain digest` prints one line for each pending proposal of the client, whatever its op is: `digest_lines` adds each record that `_pending_records` selects by author only (`src/devops_cli/roadmap/brain_durable.py:352-360`, `src/devops_cli/roadmap/brain_durable.py:488-490`). A feedback proposal (`confirm`, `stale`, `wrong` or `tombstone`) holds neither a title nor a body, so its line is `- proposal:<id> [] "": ""`, and it takes space from the 8,000-character digest (`src/devops_cli/roadmap/brain_durable.py:56`) that a real entry could use. While `roadmap.brain.mode` is `plan`, the pending field of a workstation proposal expires after 45 days (`src/devops_cli/roadmap/brain_store.py:72`), so the start digest of each other harness of the client holds that line for the whole time (#11756).

## What Changes

- `digest_lines` of `src/devops_cli/roadmap/brain_durable.py` adds a pending proposal only when its `op` is in `CONTENT_OPS` (`add` or `update`), beside the visibility rule that it already applies.
- Search, show and list keep the pending proposals of the caller unchanged, including a pending feedback proposal.

The lines of `devops brain digest` and of the MCP tool `brain_digest` change, so a consumer observes the change and it carries a spec delta.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:
- `project-brain/service` (`openspec/specs/project-brain/service/spec.md`): one ADDED requirement, "A start digest holds a pending proposal only when its op carries text".

## Impact

- Code: `src/devops_cli/roadmap/brain_durable.py` (`digest_lines`). The command `devops brain digest`, the MCP tool `brain_digest`, and the brain endpoint of the Service call it (`src/devops_cli/roadmap/brain_service.py:834`), so one edit covers each reader.
- Tests: `tests/commands/test_brain_commands.py` (the digest cases and the `_seed_pending` helper), `tests/roadmap/test_brain_durable.py`.
- No message, document, manifest or workflow changes: no help text, no document and no MCP description names the pending proposals of the digest.
- Fits one pull request.

## Feasibility

**Premise verdict:** holds

The premise was confirmed on 2026-12-26 in this checkout at commit `956c5f2ae` with a probe over the in-memory Valkey of the tests, `PYTHONPATH=. uv run python` at `.data/agent/scratch/probe_11756.py`: it wrote one entry of client `ws-1` from harness `claude-code`, one pending proposal of `ws-1` for each op `confirm`, `stale`, `wrong`, `tombstone`, `add` and `update`, and read `brain_durable.digest_lines` with a `kilo` reader. The output was:

```text
- proposal:p0 [insight] "": ""
- proposal:p1 [insight] "": ""
- proposal:p2 [insight] "": ""
- proposal:p3 [insight] "": ""
- proposal:p4 [insight] "Token budget": "More on the budget."
- proposal:p5 [insight] "Token budget": "More on the budget."
- entry:a [insight] "Token budget": "The stage plan keeps its token budget below 40k."
```

The four feedback ops give the empty line. The cause is in the code: `_pending_records` filters on `record.get("author") == author` only (`src/devops_cli/roadmap/brain_durable.py:358`), and `digest_lines` adds each record that `rule.admits` accepts (`src/devops_cli/roadmap/brain_durable.py:488-490`). Each pending record carries `op`: `_record` writes `"op": request.op` (`src/devops_cli/roadmap/brain_store.py:725`), and `_check_schema` refuses an `add` or `update` with an empty title or body and refuses another op with no identifier (`src/devops_cli/roadmap/brain_store.py:396-403`).

Census of the set that the new guard decides: `grep -n "_WORKSTATION_OPS\|CONTENT_OPS" src/devops_cli/roadmap/brain_store.py` prints one table of 6 workstation ops (`src/devops_cli/roadmap/brain_store.py:64`) and one of 2 content ops (`src/devops_cli/roadmap/brain_store.py:61`). The 4 remaining workstation ops are `confirm`, `stale`, `wrong` and `tombstone`; each stays out of the start digest and each stays readable by search, show and list of its own client. The current behavior of `brain list` is not a defect: `list_entries` reads the entries hash only (`src/devops_cli/roadmap/brain_durable.py:450`).

## Existing Tool Considered

The alternatives check of 2026-12-26 in the issue body records verdict `none` with `Tool: none found`. No open tool or library filters the pending proposals of a digest: the need is one condition over the project's own `CONTENT_OPS` table.

Cost to build instead: one condition in `digest_lines` and its tests, about 10k tokens and less than 1 hour to build, keep and fix. Internal code deleted: none.
