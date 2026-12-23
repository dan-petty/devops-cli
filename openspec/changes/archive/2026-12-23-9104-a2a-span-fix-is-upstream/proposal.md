# Proposal: #9104

## Why
LiteLLM `1.112.3` leaves the spans of a failed A2A stream at `STATUS_CODE_OK` and sends no `traceparent` to the agent (#9104). The defect is in LiteLLM, and its issue is BerriAI/litellm#57194. The knowledge base names only this item, and not the upstream issue.

## What Changes
The row of the error marker in `src/devops_cli/ai/knowledge_base/devops_cli/libraries/litellm.md` names the upstream issue, the two upstream fixes and the release that holds the first fix. No behavior changes, so the change has no spec delta.

## Capabilities
None. The change edits one row of a document.

## Impact
A reader finds the upstream state. The change fits one pull request.

## Feasibility
- `litellm/integrations/opentelemetry.py` at the tag `v1.115.0` holds no task-state code, so that release does not hold BerriAI/litellm#58345. Release `1.115.0` holds BerriAI/litellm#57212.
- The cluster runs no A2A agent, and a Tempo search found no A2A span. So the defect has no effect in the cluster.

## Existing Tool Considered
LiteLLM is the tool, and it holds the fix. Renovate brings the release that holds the second fix.
