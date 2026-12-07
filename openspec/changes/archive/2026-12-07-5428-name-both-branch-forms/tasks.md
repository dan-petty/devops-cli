# Tasks

## 1. The texts (documents)

- [x] 1.1 Say in `CONTRIBUTING.md` section 4 that the hook refuses a commit on a branch that fits neither accepted form.
  - Verification: `$ ! git grep -n "breaks either form" -- CONTRIBUTING.md`
- [x] 1.2 Name `ci/repository-template` in the module docstrings of `src/devops_cli/git/branch_form.py` and `tests/git/test_branch_form.py`.
  - Verification: `$ uv run pytest tests/git/test_branch_form.py -q`
- [x] 1.3 Check the documents and the change artifacts.
  - Verification: `$ uv run devops docs check && uv run devops openspec validate 5428-name-both-branch-forms --strict`
