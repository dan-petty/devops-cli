# Design

## The tree check scopes an ignored file to the folder of the root

`_dirty_paths(checkout, relative)` reads `git status --porcelain --untracked-files=all --ignored` on the full checkout, as it does now (`src/devops_cli/tf/converge.py:740`), and returns the porcelain lines that make the tree not clean, so the caller tells an ignored line (`!! `) from a change or an untracked line. A line of a change or of an untracked file stays in the list at any place in the checkout. An ignored line stays in the list only when its path is the folder of the root or below it (`relative`, such as `tf/github/dan-petty`) and no part of the path is `.terraform`.

`require_checkout` passes the `relative` that it already holds (`src/devops_cli/tf/converge.py:750`). Its one caller `preflight_local` already gives that value (`src/devops_cli/tf/converge.py:841`), so no other caller changes, and no test calls `_dirty_paths` (proof: `git grep -n _dirty_paths src/ tests/` names `src/devops_cli/tf/converge.py` only, apart from the unrelated `count_dirty_paths` of `src/devops_cli/git/worktree_inventory.py:191`).

The reason text and the message keep their shape: the paths of the first three kept lines, then the remedy. `ERRORS.tf.converge_checkout_refused` gets a `{remedy}` placeholder, which is the empty text for every other reason and the remedy text of `move the file, or use a new clone` when a kept line is ignored. Both callers pass `remedy=""` except that one.

Proof that the folder of the root is the only one OpenTofu reads for these files: `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md:42` gives the reason of the check, and the variable-files section of the OpenTofu documentation (`https://opentofu.org/docs/v1.7/language/values/variables`) names the root module directory. `tests/tf/test_converge.py:1168` shows the defect: `!! .ansible/`, an ignored path outside every root, currently stops the run.

## ADR 0046

The body of the accepted record does not change. `docs/adr/README.md:49-55` allows a later pull request to change only a status key of the front matter, one dated line at the end of `## Status History`, or the target of a broken link, and states that an agent never edits the body. `docs/adr/README.md:40` and `tests/invariants/test_adr_records.py:25` enforce it: `record_problems` recalculates the hash of the body and fails with "the body changed after acceptance" when it is not `body-hash`.

So the bullet of section "The apply of one root" that names the ignored files (`docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md:42`) stays as it is, and the pull request adds one line at the end of the `## Status History` section of the record, in the form of `docs/adr/README.md:65` with 30 words or fewer after the date:

```
2026-12-30: Fact out of date: an ignored file stops the tree check only inside the folder of the root (#12195).
```

The line states the scoped rule that the code applies: an ignored file in the folder of the root other than `.terraform` stops the command, and an ignored file outside that folder does not. The owner approves the less strict check (AGENTS.md rule 8: write the document as merged).

## Rejected alternatives

- **Keep the ignored-file refusal over the full checkout.** The log line of the item stops on `.kube/<file>, .venv/.gitignore, .venv/.lock`, and OpenTofu reads no variable file from those folders, so the refusal stops a clean clone for no change of the plan (`src/devops_cli/tf/converge.py:746`).
- **Pass a pathspec to `git status` so git lists the folder of the root only.** The output would then hold no change and no untracked file outside the root, so a change or an untracked file elsewhere in the checkout would pass the check. The acceptance criterion "with a changed file or an untracked file at any place in the checkout, the preflight stops" fails.
- **Name only a new clone in the message.** A person with a working clone and one `.venv/` folder keeps their notes, their branch and their `git` object cache; moving the file costs one command. Both remedies are named.

## Open questions

- None.
