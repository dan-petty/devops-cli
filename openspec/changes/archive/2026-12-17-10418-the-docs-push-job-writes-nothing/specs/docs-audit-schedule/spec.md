## MODIFIED Requirements

### Requirement: Docs push webhook launches one DOCS_AUDIT runner Job
Default-branch `push` deliveries whose changed paths match `docs_audit.DOCS_AUDIT_GLOBS` SHALL launch one `devops-cli-runner` Job (`ServiceRow.DOCS_AUDIT`) whose step args hold no `--confirm`, unless a Job of that repository already exists; source-only or non-default-branch pushes SHALL launch zero Jobs. The push Job SHALL write nothing in each row mode, because its container `publish` holds no model key. The weekly CronWorkflow `roadmap-docs-audit` files the findings.

#### Scenario: Docs change vs source-only change
- **WHEN** a `push` edits `docs/x.md` vs `src/app.py` on the default branch
- **THEN** only the `docs/x.md` push creates one `DOCS_AUDIT` runner Job, with the args `roadmap step docs-audit --repo <repo>`

#### Scenario: Two pushes of one repository
- **WHEN** two default-branch `push` deliveries for `octo/repo` carry different commit IDs and different delivery IDs and each changes `docs/x.md`, and the Job of the repository exists after the first delivery
- **THEN** the fake cluster holds one `DOCS_AUDIT` Job, named `RepoRef("octo/repo").unit_name(ServiceRow.DOCS_AUDIT, "push")`, and the second delivery creates no Job

#### Scenario: A redelivered old push
- **WHEN** a redelivered `push` for `octo/repo` carries a commit ID older than the first push, and the Job of the repository exists
- **THEN** the second launch returns the name of the first Job, and the fake cluster holds one `DOCS_AUDIT` Job
