# Tasks

## 1. Hook and CI (workflow and hook configuration)

- [x] 1.1 Add the hook `vale-test` to `.pre-commit-config.yaml`
  - Verification: `$ uv run pre-commit run vale-test --hook-stage manual --files .vale/styles/STE/SentenceLength.test.yml`
- [x] 1.2 Run the hook in the `OpenSpec` job, and skip it in `make lint` of `Static Analysis`
  - Verification: `$ uv run pre-commit run actionlint --hook-stage manual --all-files`
- [x] 1.3 Correct the comments of the branch gate, whose group `rest` runs the hook
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_branch_gate_scripts.py`

## 2. Documents

- [x] 2.1 Name the hook in `CONTRIBUTING.md`, `docs/SDLC.md`, `k8s/README.md` and the page of the CI
  quality gate
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: between the merge and 30 days after it, make the branch
  `test/10264-broken-vale-fixture` from `origin/main` with one commit,
  `git rm .vale/styles/STE/PassiveVoice.yml`. The commit breaks `PassiveVoice.test.yml`, and the
  commit hook reads no deleted file, so each hook runs. Push it, open a draft pull request with
  `uv run devops pr create`, and run `uv run devops pr monitor --allow-draft --no-require-reviews <pr>`.
  Post one comment on #10264 with the URL of the `OpenSpec` check, which fails in the step
  `Vale rule fixtures`, then close the pull request and delete the branch.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
