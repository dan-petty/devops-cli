# Proposal: #11263

## Why

A review text of the roadmap Service ends in the middle of a sentence when the model wants to write a double quote. The double quote ends the text of the JSON reply. The fix agent then reads half of an instruction. The second review of pull request #11249 on 2026-12-24 ends at ``This scenario requires `job=``.

## What Changes

- `src/devops_cli/ai/tasks/roadmap_review_pull.md` and `src/devops_cli/ai/tasks/roadmap_review_defects.md` tell the reviewer to write a single quote in place of a double quote inside a text.
- A test loads the two prompts and reads the rule.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `roadmap-pr-review`: a new requirement for the quotes in the texts of a review.

## Impact

- The two review calls of each head get 1 more paragraph in the system prompt. No code, setting or schema changes.

## Feasibility

**Premise verdict:** holds

A replay of the 2 captured review requests of #11249 on 2026-12-24, at the gateway and with the sampling of #11253:

| Prompt | Replies | Replies with a text that ends at a quote |
| --- | --- | --- |
| Before | 6 | 3 |
| With the rule | 10 | 0 |

With the rule, the replies name the selectors in full, for example `job=~'roadmap-service|roadmap-.+'`. The verdicts do not change: 5 of 6 and 9 of 10 replies ask for a fix.

## Existing Tool Considered

A repair of the JSON after the call cannot help: the reply is valid JSON, and the rest of the text was never written. The change is one rule in two prompts and builds no code.
