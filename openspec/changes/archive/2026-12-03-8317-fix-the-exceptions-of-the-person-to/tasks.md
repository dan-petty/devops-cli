# Tasks

## 1. Person line

- [x] 1.1 Add the failing tests that each of the 7 exceptions is in the line of `AGENTS.md` and in the generated line, each by its own check, with 1 retry and the second agent
  - Verification: `$ uv run devops ci test tests/invariants/test_agents_md.py`
- [x] 1.2 Change the line of `AGENTS.md` and of `AGENTS.md.j2`, and keep both within `CONST_AGENTS_MD_MAX_CHARS`
  - Verification: `$ uv run devops ci test tests/invariants/test_agents_md.py tests/commands/test_instruction_generator.py`

## 2. Texts

- [x] 2.1 Fix the alert dismissal, "both reviews" and the list of units in `SECURITY.md`, and the spec `trivy-config-alerts`
  - Verification: `$ uv run devops ci --check --only openspec,docs`
- [x] 2.2 Add the rotation sentence to `k8s/README.md`, and make the 3 documents on required checks agree
  - Verification: `$ uv run devops ci --check --only docs`
- [x] 2.3 Extend the tests of the `person` kind and of the rotation notice, then change the prompt and the notice
  - Verification: `$ uv run devops ci test tests/roadmap/refine/test_roadmap_refine_proposal.py tests/crypto/test_ssh.py`
