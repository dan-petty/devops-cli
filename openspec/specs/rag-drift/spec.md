# rag-drift Specification

## Purpose
The drift check that compares the working tree and the Qdrant points of one project, and the project name that the check reads for its points, its cache entries and its report.

## Requirements

### Requirement: Drift takes the project name of the repo option
`devops ai rag drift` SHALL compare the project that the option `--repo owner/name` names when the user gives it, and the name of the directory that it runs in otherwise.

#### Scenario: Drift runs outside the checkout
- **WHEN** The user runs `devops ai rag drift` with the option `--repo owner/name` from a directory that holds another name
- **THEN** The report names the project owner/name and reads its points and its cache entries.

### Requirement: The drift check reports only the tree and the git head

`RAGDriftDetector.detect_drift` SHALL read the files of the tree, the index cache and the git head only. It SHALL make no scroll for a `devops-cli-kb` point and SHALL compare no knowledge-base digest. `RAGDriftReport` SHALL hold no `kb_drift`, `installed_kb_digest` or `recorded_kb_digest` field, and the JSON of `devops ai rag drift`, which the MCP tool `ai_rag_drift` runs, SHALL hold none of those keys.

#### Scenario: A store with no knowledge-base point and a clean tree

- **WHEN** a test indexes a tree of one file with `FakeQdrantClient`, adds no `devops-cli-kb` point, and calls `RAGDriftDetector.detect_drift`
- **THEN** the report holds `drift_score` 0.0, `git_commit_drift` false, no stale file and no new file, and the gauge `devops_cli_rag_drift_detected` is 0

#### Scenario: The JSON of the drift check

- **WHEN** `devops ai rag drift --format json` runs on a tree that holds no drift
- **THEN** the command exits 0 and its JSON object holds no `kb_drift`, `installed_kb_digest` or `recorded_kb_digest` key
