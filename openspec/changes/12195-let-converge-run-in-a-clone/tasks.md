# Tasks

## 1. Scope the ignored-file refusal to the folder of the root

- [ ] 1.1 In `tests/tf/test_converge.py`, change the cases of `test_an_ignored_file_makes_the_tree_not_clean` to the ignored paths of the folder of the root (`!! tf/github/dan-petty/terraform.tfvars`, `!! tf/github/dan-petty/x.auto.tfvars`, `!! tf/github/dan-petty/x.auto.tfvars.json`) and drop `!! .ansible/` from that set; in `test_private_root_is_refused_unless_homelab_checkout_is_clean_main_at_origin`, change `!! terraform.tfvars` to `!! tf/github/dan-petty-private/terraform.tfvars`
  - Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`
- [ ] 1.2 In `tests/tf/test_converge.py`, add tests of the tree check: an ignored path outside the folder of the root (`.venv/.lock`, `.venv/.gitignore`, `.kube/config`) lets the run through, a change (` M README.md`) or an untracked file (`?? k8s/x.yaml`) outside the folder of the root still stops the run, and the message for a refused ignored file names moving the file and a new clone
  - Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`
- [ ] 1.3 In `src/devops_cli/tf/converge.py`, make `_dirty_paths(checkout, relative)` return the kept `git status --porcelain` lines: every line of a change or of an untracked file, and an ignored line only when its path is `relative` or below it and no part of the path is `.terraform`
  - Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`
- [ ] 1.4 In `src/devops_cli/tf/converge.py`, call `_dirty_paths(checkout, relative)` in `require_checkout`, drop the `!! ` prefix when it names the paths in the reason, and pass the remedy text to `ERRORS.tf.converge_checkout_refused`; in `src/devops_cli/lang/en/errors.py`, add the `{remedy}` placeholder to `converge_checkout_refused` and pass the empty text at the failed-fetch call
  - Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`

## 2. Generated command documentation

- [ ] 2.1 Regenerate the command documentation for the changed error message of `devops tf converge`
  - Verification: `$ uv run devops docs generate` then `$ uv run devops docs check`

## 3. Amend ADR 0046 with a Status History line

- [ ] 3.1 In `docs/adr/0046-an-agent-applies-the-github-settings-root-after-the-merge.md`, add one line at the end of `## Status History`: `2026-12-30: Fact out of date: an ignored file stops the tree check only inside the folder of the root (#12195).` Change no word of the body and no front matter key of the accepted record (`docs/adr/README.md:47-55`)
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py`
  - Verification: `$ uv run pre-commit run rumdl-check --all-files`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: merge the pull request after all checks pass, because a person merges a pull request outside homelab.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
