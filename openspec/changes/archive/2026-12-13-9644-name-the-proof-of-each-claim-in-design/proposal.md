# Proposal: #9644

## Why

Issue #9644 comes from a study of about 190 unique review defects in Service plan pull requests of 2026-12-12 and 2026-12-13. Reviews found defects in round 1 for 22 of 24 plans. The largest class, 34 defects, is a false claim about how code, a library or the live system behaves. Examples are #9590, #9628 and #9615. No script can find this class. The `design` rules of `openspec/config.yaml` ask for evidence only for a rejected alternative, so a claim of behavior has no proof, and a review must read the code to find that it is false.

## What Changes

Add one rule to the `design` list of `openspec/config.yaml`. Each claim about how code, a library or the live system behaves names the command or the `path:line` that proves it, and the agent runs the proof before it writes the claim. This change adds no hook, no test, no script and no plan-shape check, because the owner decision of 2026-12-01 keeps plans checked only by `openspec validate`. It alters no behavior that a consumer observes, so it has no spec delta (`skip_specs: true`).

Measure: share of plan pull requests with a false-claim defect in round 1. The study gives the baseline of 22 of 24 plans with any round 1 defect, and 34 of about 190 defects as false claims. Compare the share over the next 20 plans.

The change fits one pull request.

## Capabilities

None. This change edits one planning rule.

## Impact

The plan agent reads the rule in its next run. The cost is one rule line in the prompt of the `design` artifact.

## Feasibility

Confirmed with command output. `roadmap_stage_coder.md` step 5 orders the plan agent to run `openspec instructions <artifact> --change <change>`, which gives "the rules of the repository for it". After the edit, `uv run openspec instructions design --change <change>` prints the new rule in its rules block (line 20 of the output while the change is active), next to the rule for rejected alternatives. So the rule reaches the plan agent through the same path as the existing rule. No document lists the plan rules: `git grep -n "Rejected alternatives" -- docs README.md CONTRIBUTING.md AGENTS.md src/devops_cli/ai/tasks` finds nothing, so no document needs an edit.

## Existing Tool Considered

OpenSpec already carries the rules of `openspec/config.yaml` into the artifact instructions, so this change adds no tool and no code. No tool can check that a claim of behavior is true. A check that fails a claim with no proof would add code that the project keeps, and the owner decision of 2026-12-01 keeps it out. The cost is one rule line and no elapsed time. No internal code is deleted.
