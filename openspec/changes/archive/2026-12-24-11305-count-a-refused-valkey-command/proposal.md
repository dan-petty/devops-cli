# Proposal: #11305

## Why

Since #11292, an issue read of the project brain counts `source` when Valkey refuses its command with an error reply, such as a refusal of the ACL (#11305). Before #11292 it counted `fallback`. The alert `BrainValkeyFallback` counts only `fallback`, so it does not see this error.

`_refusal` in `src/devops_cli/roadmap/stores/brain_issues.py` asks `shared_tier_down()`, which reads only two states: the tier failed to build, or its breaker is open. An error reply opens no breaker, because `exclude=[ValkeyCommandError]` in `src/devops_cli/valkey/cache.py` keeps it out.

## What Changes

- `_refusal` counts `source` only when the process has no shared tier. In each other case in which the `GET` of the key prefix gives no answer, a read counts `fallback`, as before #11292.
- The helper `shared_tier_down()` of `src/devops_cli/valkey/tiered.py` goes. `TieredMapping.__getitem__` holds its rule again and does not change its behavior.
- Two live checks of the requirement on the cache password read the entry of the container environment. The present checks count the text in the whole object, and the annotation of the last applied object holds that text a second time.

## Capabilities

- Modified: `project-brain/shared-cache` (the result that a read counts when Valkey refuses a command).
- Modified: `llm-valkey` (the live checks of the cache password).

## Impact

Only the label `result` of `devops_cli_brain_reads_total{store="issue"}` changes, and only for a command that Valkey refuses. No request, setting, manifest or alert rule changes.

## Feasibility

**Premise verdict:** holds

- With the code of #11292, `test_a_command_that_valkey_refuses_counts_fallback` fails with `{("issue", "source"): 1.0}`.
- `kubectl -n devops get workflowtemplate roadmap-split -o yaml | grep -c DEVOPS_CLI_VALKEY_PASSWORD` prints 2 for a template that holds the entry one time.

## Existing Tool Considered

No tool applies: the change corrects one condition of our own code and removes a function. Cost: about 1,000 tokens of code and less than 1 hour.
