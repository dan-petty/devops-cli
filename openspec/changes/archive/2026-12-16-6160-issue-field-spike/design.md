# Design

## Decisions

- **The record is a subsection of `docs/ROADMAP_WORKFLOW.md`**: the issue names this file, after the paragraph on the labels.
- **`add` for issue types**: a type is one field, and `docs/ROADMAP_WORKFLOW.md` keeps the state in labels.
- **`add` for issue fields**: `setIssueFieldValue` with the `devops-cli-service` token and `--row implement` changed the value, and each value write sent an `issues` delivery. The spike did not check board views or queries by field value.
- **No change of ADR 0016**: ADR 0042 supersedes it, and `docs/adr/README.md` says not to amend a superseded record.

## Rejected alternatives

- **`replace` for issue fields**: the spike wrote one single-select field on one issue. The board read failed with `requires one of the following scopes: ['read:project']`.
- **`neither` for issue fields**: the App write succeeded, and `GET /repos/{owner}/{repo}/issues/{number}/issue-field-values` gave the value back.
- **A new scratch repository**: it is a repository setting change that a person merges (`SECURITY.md`, Agent Steps). One field and one issue cost less.
