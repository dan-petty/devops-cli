# Tasks

## 1. Documents

- [x] 1.1 Write the README as an introduction, and move its egress and workstation facts to `SECURITY.md` and `ARCHITECTURE.md`.
  - Verification: `$ uv run devops docs check`
- [x] 1.2 Remove the links to the private repository from `docs/CLUSTER.md`.
  - Verification: `$ ! git grep -n 'github.com/dan-petty/homelab/blob' -- docs/CLUSTER.md`

## 2. Label and test data

- [x] 2.1 Set the description of `scope/review` with `copier update` and the answer `scope_descriptions`.
  - Verification: `$ ! git grep -ni 'multi-persona' -- .copier-answers.yml .github/labels.yml README.md`
- [x] 2.2 Use neutral example names in the SSH key test.
  - Verification: `$ uv run pytest -n 0 tests/crypto/test_ssh.py -q`
