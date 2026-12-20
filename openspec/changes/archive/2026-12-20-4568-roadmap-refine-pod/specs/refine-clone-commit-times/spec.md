## MODIFIED Requirements

### Requirement: Refine adapter attaches its lane clone
`_run_refine_adapter`, the refine row of the Service, SHALL attach its `source` clone to `GitHubRoadmapStore` before it selects the items to refine. A pod run of `devops roadmap refine --job-item` SHALL attach its blobless clone in the same way before it plans.

#### Scenario: Refine round attaches clone
- **WHEN** `_run_refine_adapter` runs with a `GitHubRoadmapStore` and a `clone_path`
- **THEN** `store.clone_path` equals `source` when the selection reads the commit times of the cited paths
