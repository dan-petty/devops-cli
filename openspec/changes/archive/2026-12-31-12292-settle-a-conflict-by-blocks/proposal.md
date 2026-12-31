# Proposal: #12292

## Why

The conflict step gives the model three full texts of each conflicted file and asks for the full text of each file back. A small conflict in long files thus needs a reply longer than the output limit. The step discards the cut reply, reports only that tier 1 did not settle the conflict, and the item becomes Blocked with a reviewed pull request in conflict (#12292).

## What Changes

- `git merge-file --object-id --zdiff3` merges the three index stages of each file. The model gets this one text, with a number at each conflict block, and gives back the text of the blocks.
- A reply that does not fit the blocks goes back to the model one time with the reason.
- The reason of a stop names its cause: the reason of the model, the error of the model call or the reason of git.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-phases`: the input and the reply of the shared model conflict step.
- `roadmap-fix-conflict`: the reason of a stop.

## Impact

- Changed: `src/devops_cli/roadmap/phases/rebase.py`, its callers in `fix_conflict_phases.py` and `fix_checks_phases.py`, the prompt `roadmap_resolve_conflict.md` and the messages.
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- The trace of the Job of #12270 shows one request with 130,416 input tokens and 64,000 output tokens, which is the limit.
- The new step settled the same conflict with the same model in one request of 109 s: 9 blocks, 13,657 characters. The merged tree has no conflict marker, and its tests of the docs site pass.

## Existing Tool Considered

git writes the merged text and the blocks, so the step holds no merge code. The runner image has git 2.48 or later, which knows the options. Mergiraf merges by syntax, but its list of languages has no Markdown (https://mergiraf.org/languages.html), and the long files are Markdown.
