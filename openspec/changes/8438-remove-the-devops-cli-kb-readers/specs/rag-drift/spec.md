## ADDED Requirements

### Requirement: The drift check reports only the tree and the git head

`RAGDriftDetector.detect_drift` SHALL read the files of the tree, the index cache and the git head only. It SHALL make no scroll for a `devops-cli-kb` point and SHALL compare no knowledge-base digest. `RAGDriftReport` SHALL hold no `kb_drift`, `installed_kb_digest` or `recorded_kb_digest` field, and the JSON of `devops ai rag drift`, which the MCP tool `ai_rag_drift` runs, SHALL hold none of those keys.

#### Scenario: A store with no knowledge-base point and a clean tree

- **WHEN** a test indexes a tree of one file with `FakeQdrantClient`, adds no `devops-cli-kb` point, and calls `RAGDriftDetector.detect_drift`
- **THEN** the report holds `drift_score` 0.0, `git_commit_drift` false, no stale file and no new file, and the gauge `devops_cli_rag_drift_detected` is 0

#### Scenario: The JSON of the drift check

- **WHEN** `devops ai rag drift --format json` runs on a tree that holds no drift
- **THEN** the command exits 0 and its JSON object holds no `kb_drift`, `installed_kb_digest` or `recorded_kb_digest` key
