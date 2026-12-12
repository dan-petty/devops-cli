# Proposal

## Why

Issue #9103 records that a LiteLLM A2A agent registered through `POST /v1/agents` sends the literal `os.environ/<VAR>` text to the upstream agent. The knowledge base row that records this limitation links only this repository's issue, and that issue names `BerriAI/litellm#49427`, which reports `X-A2A-*` header forwarding (row 38 of the manual) and not this defect. A reader therefore reaches no tracker that carries the fix. The `litellm-a2a-kb` requirement asks for an upstream bug link on every failed check, and row 39 has none.

## What Changes

- Add `BerriAI/litellm#57192` to the Linked Issue column of the `os.environ/` resolution row in `src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md:39`, after the existing `dan-petty/devops-cli#9103` link.
- Keep the Check, Result and Measured Behavior cells, the `reviewed` date and operational rule 4 unchanged. No new measurement runs, so the change claims no new review date.
- Add no row. The existing row already holds the limitation and the measured behavior.
- Change no code. The expansion runs in upstream `litellm/llms/a2a/common_utils.py`, and the repository holds no LiteLLM package to patch.
- The change fits one pull request. It edits one document and adds one link.
- The change has no spec delta and sets `skip_specs: true`. It edits a document only. No `devops` command, option or message, no manifest and no service behavior changes. The existing `litellm-a2a-kb` requirement does not change; this change makes its document meet that requirement.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. The `litellm-a2a-kb` requirement already asks for an upstream bug link on every failed check. The change edits its document to satisfy the requirement and changes no requirement text.

## Impact

- Document: `src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md` (row 39 only).
- Code, tests, dependencies, manifests and services: no change.
- Internal code deleted: none.

## Acceptance

- Criterion 1 (the row names the upstream report): task 1.1. `git grep -n -E 'POST /v1/agents.*57192' -- src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md` prints one line.
- Criterion 2 (the hooks pass on the entry): task 1.2. `uv run pre-commit run --files src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md` exits 0.
- The `litellm-a2a-kb` scenario also passes: tasks 1.3, 1.4 and 1.5.

## Feasibility

Checked on 2026-12-12 against the repository and the upstream tracker.

- The row. `git grep -n 'os.environ/.*POST /v1/agents' -- src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md` prints row 39, which links `dan-petty/devops-cli#9103`. `git grep -n 'litellm/issues/57192' -- src tests docs` prints no match, so the upstream link is absent.
- The upstream report. `https://github.com/BerriAI/litellm/issues/57192`, opened 2026-12-08, describes this defect on `1.112.3` and on `main 670d582`: `resolve_a2a_hop_auth_header` (`litellm/llms/a2a/common_utils.py:169`) puts `litellm_params["api_key"]` into the header unresolved, and `static_headers` are copied as is. The report records the same two header values as the issue comment of 2026-12-08 and gives the `config.yaml` workaround. Read on 2026-12-12.
- The related report is different. `https://github.com/BerriAI/litellm/issues/49427` reports that `X-A2A-{agent}-{header}` forwarding lets a caller set `Authorization` and `Cookie`. It is the link of row 38, not of row 39. Read on 2026-12-12.
- The repository cannot patch the expansion. `grep -n litellm pyproject.toml` prints no line, and `git grep -n resolve_a2a_hop_auth_header` matches only the text of rows 38 and 39. The gateway runs from `ghcr.io/berriai/litellm:1.112.3` (`litellm.md:26`), so a fix comes from a newer image.
- The requirement exists. `openspec show litellm-a2a-kb --type spec` prints one requirement, "LiteLLM A2A gateway knowledge base manual", which asks for "upstream bug links for every failed check". Row 39 is a `Fail` row with no upstream link, so the premise holds.

## Existing Tool Considered

LiteLLM (`https://github.com/BerriAI/litellm`), verdict in-use, per the alternatives check of 2026-12-12 in the issue body. The check names no other tool and states that LiteLLM does not expand `os.environ/` for agents registered through `POST /v1/agents`. The change builds no code and deletes no internal code. The defect sits in upstream `litellm/llms/a2a/common_utils.py`, which the next LiteLLM image replaces. The change records the upstream report on the existing knowledge base row, next to the internal issue and the workaround.
