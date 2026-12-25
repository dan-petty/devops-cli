# Proposal: #11385

## Why

`devops ai harness offload` reports "Found 0 match(es)" with the status `success` when it read only the first 100 Python files (#11385, part of #11311). A symbol in a file past the limit shows as absent.

## What Changes

- A harness search that stops at its limit has the status `incomplete`, and its output names the limit. This is one rule for the symbol search, the file search and the symbol catalog.
- `devops ai harness offload` and `devops ai harness run` exit 1 when the search is incomplete or failed.

The change fits one pull request, together with #11379, which changes another command of the scope `ai`.

## Capabilities

### New Capabilities

- `ai-harness`: what the local searches of the agent harness report.

## Impact

- `src/devops_cli/ai/harness/slots.py` and `src/devops_cli/commands/ai_harness.py`.
- The MCP tool `ai_harness_offload` gives an incomplete search as a tool error, which holds the output.
- With no `--symbol` and no `--pattern`, both commands catalog a tree of more than 30 Python files as `incomplete` and exit 1.

## Feasibility

Checked on `origin/main` e3fa57555: a tree of 101 Python files gave 100 files scanned, the status `success` and exit 0.

## Existing Tool Considered

None: the change corrects the output of the project's own command, and deletes no code.
