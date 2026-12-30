# Proposal: #12195

## Why

`devops tf converge` stops in its preflight on each working clone that holds an ignored file, also when the file is outside the folder of the root. An ordinary clone of `dan-petty/homelab` makes `.venv/` and `.kube/`, so the command stops for a person in their usual clone, and the error names no way out. OpenTofu reads the ignored variable files `terraform.tfvars` and `*.auto.tfvars` from the folder of the root only, so an ignored file elsewhere cannot change the plan.

## What Changes

- The tree check of `devops tf converge` counts an ignored file only when it is in the folder of the configured root, apart from the folder `.terraform`.
- The tree check keeps the refusal of each change and each untracked file in the full checkout.
- The message for a refused ignored file names two remedies: move the file, or use a new clone.
- ADR 0046 gets one dated `## Status History` line that states the scoped rule. The body of the accepted record does not change (`docs/adr/README.md:47-55`). The owner approves the less strict check, and the same pull request amends the record.

## Capabilities

### Modified Capabilities

- `tf-github-agent-guard`: the converge requirement "Converge command stops unless the checkout and the services are right" scopes the ignored-file refusal to the folder of the root and names a remedy in the message.

## Impact

`src/devops_cli/tf/converge.py` (`_dirty_paths`, `require_checkout`), `src/devops_cli/lang/en/errors.py`, `docs/commands/tf.md`, `tests/tf/test_converge.py` and `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`. The change fits one pull request.

## Feasibility

- `src/devops_cli/tf/converge.py:735` runs `git status --porcelain --untracked-files=all --ignored` on the full checkout and drops only the lines that hold `.terraform` in the path parts (`src/devops_cli/tf/converge.py:746`). A clone with `.venv/` or `.kube/` therefore stops the command, which the log line of the item shows.
- `tests/tf/test_converge.py:1168` holds `!! .ansible/` in the set of lines that stop the run, although that folder is outside `tf/github/dan-petty`. The test reproduces the defect offline.
- `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md:42` states the rule that the change tightens to the folder of the root: "An ignored file other than `.terraform` makes the tree not clean, because OpenTofu reads `terraform.tfvars`."
- OpenTofu reads `terraform.tfvars` and `*.auto.tfvars` from the root module directory only (`https://opentofu.org/docs/v1.7/language/values/variables`), so an ignored file outside that folder does not change the plan.

**Premise verdict:** holds

## Existing Tool Considered

The change edits the internal `_dirty_paths` of `src/devops_cli/tf/converge.py`. No open tool or library gives this scoped git-status preflight: `git status` itself offers a pathspec, but a pathspec hides the changes and the untracked files outside the root, which the command must still refuse. The cost to build and keep the fix is about 1,000 tokens and 20 minutes; it adds no dependency. The change deletes no internal code.
