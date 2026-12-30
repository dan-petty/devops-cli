# Spec Delta

## REMOVED Requirements

### Requirement: The drift check reports only the tree and the git head
**Reason**: It demanded the absence of three field names in the report. A field with another name passes that check.
**Migration**: The requirement "The drift check reads only the tree and the git head" keeps the behavior.

## ADDED Requirements

### Requirement: The drift check reads only the tree and the git head

`RAGDriftDetector.detect_drift` SHALL read the files of the tree, the index cache and the git head only. It SHALL make no scroll for a `devops-cli-kb` point and SHALL compare no knowledge-base digest.

#### Scenario: A store with no knowledge-base point and a clean tree

- **WHEN** a test indexes a tree of one file with `FakeQdrantClient`, adds no `devops-cli-kb` point, and calls `RAGDriftDetector.detect_drift`
- **THEN** the report holds `drift_score` 0.0, `git_commit_drift` false, no stale file and no new file, and the gauge `devops_cli_rag_drift_detected` is 0
