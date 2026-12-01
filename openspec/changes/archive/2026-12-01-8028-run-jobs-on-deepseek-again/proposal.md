# Proposal: #8028

## Why

By the owner decision of 2026-12-01, the plan and implement jobs of the Service go back to DeepSeek. #7909 moved them to `claude-sonnet-5-5` on 2026-11-30, with an estimate of about 140 USD each day, against about 4 USD on DeepSeek.

## What Changes

- The tasks `stage`, `stage_review`, `fix_plan`, `fix_plan_review`, `implement` and `implement_split`, and each tier of `roadmap.implement.ladder`, name `openrouter/deepseek/deepseek-v4.1-flash-1017`.
- The six tasks set no `reasoning_effort`. The decision of #7974 was for the jobs that use Claude Sonnet.
- The item filter of #7975 stays: the two jobs take bug and security items only.
- The group `claude-sonnet-5-5`, its fallback, the effort support of #7974 and the spend alerts stay.

## Capabilities

### Modified Capabilities

- `roadmap-service-deployment`: the models of the plan and implement jobs.

## Impact

The prompts of the six tasks, with repository code, leave the cluster to OpenRouter and no longer to Anthropic. The change removes and renames no setting. Argo CD syncs the ConfigMaps from `main`.

## Feasibility

The six tasks and both ladder tiers named this model until #7912. The config values of this change are the values of that time.

## Existing Tool Considered

`git apply --reverse` of the config changes of #7912 and #7988. No new code.
