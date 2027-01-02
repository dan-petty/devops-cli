# Tasks

## 1. Who must approve a change to an agent file

Kind: behavior. Changes: `src/devops_cli/security/agent_access/agent_files.py`, `src/devops_cli/security/agent_access/approval.py`, `tests/security/agent_access/test_approval.py`.

- [x] 1.1 Write the failing tests of the CODEOWNERS patterns, the rulesets, the classic protection and the hidden rules
  - Verification: `$ uv run pytest -n 0 tests/security/agent_access/test_approval.py`
- [x] 1.2 Read the owners and the rules, and give the strictest approval
  - Verification: `$ uv run pytest -n 0 tests/security/agent_access/test_approval.py`

## 2. The joined report

Kind: behavior. Changes: `src/devops_cli/security/agent_access/`, `tests/security/agent_access/`.

- [x] 2.1 Write a sample repository for each risk and a safe one, and the failing tests of the report
  - Verification: `$ uv run pytest -n 2 tests/security/agent_access`
- [x] 2.2 Read the workflows, join the three parts and order the findings
  - Verification: `$ uv run pytest -n 2 tests/security/agent_access`

## 3. The command

Kind: behavior. Changes: `src/devops_cli/commands/scan_agents.py`, `src/devops_cli/commands/scan.py`, `src/devops_cli/exceptions/security.py`, `src/devops_cli/lang/en/`, `tests/commands/test_scan_agents.py`.

- [x] 3.1 Write the failing tests of the report file, the JSON, the exit status and the dry run
  - Verification: `$ uv run pytest -n 0 tests/commands/test_scan_agents.py`
- [x] 3.2 Add `devops scan agents`
  - Verification: `$ uv run pytest -n 0 tests/commands/test_scan_agents.py`

## 4. The documents

Kind: documentation.

- [x] 4.1 Generate the command and error documents
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
