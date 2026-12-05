## ADDED Requirements

### Requirement: Gateway README names the spend metadata header
`k8s/README.md` SHALL document `x-litellm-spend-logs-metadata` (its JSON `{"repo": "<owner/name>"}` repository spend attribution form) in its gateway section.

#### Scenario: Docs check passes with gateway headers documented
- **WHEN** `uv run devops docs check` validates `k8s/README.md`
- **THEN** the docs check passes with the spend metadata header documented

### Requirement: Repository spend-log metadata from scope
Each gateway call inside an active `repo_scope` SHALL send the casefolded `RepoRef.key` (`owner/name`) as the `repo` entry of the `x-litellm-spend-logs-metadata` JSON header, and calls outside a scope MUST send no `repo` entry (clearing stale headers on reused requests).

#### Scenario: Scope sets and clears x-litellm-spend-logs-metadata
- **WHEN** a test enters `repo_scope("Dan-Petty/DevOps-CLI")`, checks `gateway_caller_headers()` and a gateway client call, then exits the scope and sends another call
- **THEN** calls inside the scope carry `x-litellm-spend-logs-metadata` decoding to `{"repo": "dan-petty/devops-cli"}`, and calls outside carry no `x-litellm-spend-logs-metadata` header

### Requirement: Job commands enter repository scope
`roadmap stage`, `roadmap implement`, `roadmap step fix-checks`, and `roadmap step fix-conflict` SHALL enter `repo_scope` for the resolved repository across their run so gateway requests carry `repo`.

#### Scenario: Job requests carry x-litellm-spend-logs-metadata
- **WHEN** tests run `roadmap implement`, `roadmap stage`, `roadmap step fix-checks`, and `roadmap step fix-conflict` with `--repo Dan-Petty/DevOps-CLI` around a gateway call
- **THEN** `gateway_caller_headers()` inside each run contains `x-litellm-spend-logs-metadata` with `{"repo": "dan-petty/devops-cli"}`
