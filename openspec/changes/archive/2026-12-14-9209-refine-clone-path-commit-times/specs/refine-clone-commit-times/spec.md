## ADDED Requirements

### Requirement: Clone-backed path commit time read with literal pathspecs
When `GitHubRoadmapStore` has a `clone_path`, `path_changed_at` SHALL read the committer timestamp of the newest commit on `path` from the clone using `git --literal-pathspecs log -1 --format=%cI`, cache the result in `_path_changes`, run zero `gh` commands, and return `None` when no commit matches.

#### Scenario: Clone path, literal wildcard, and per-store cache
- **WHEN** `path_changed_at` runs on a `GitHubRoadmapStore` attached to a local git repository containing commits for `src/app.py` and `a*b.txt`
- **THEN** it returns each file's exact committer timestamp in UTC without invoking `gh`, matches `a*b.txt` literally, and invokes `git log` only once for repeated lookups of the same path

### Requirement: GitHub fallback when no clone path is set
When `GitHubRoadmapStore` has no `clone_path`, `path_changed_at` SHALL keep reading the GitHub commits listing via `path_commits_args`.

#### Scenario: Unattached store reads GitHub
- **WHEN** `path_changed_at` runs on a `GitHubRoadmapStore` with `clone_path=None`
- **THEN** it reads the GitHub commits listing and returns the first commit's committer time

### Requirement: Refine adapter attaches its lane clone
`_run_refine_adapter` SHALL attach its `source` clone to `GitHubRoadmapStore` before calling `plan_refine`.

#### Scenario: Refine round attaches clone
- **WHEN** `_run_refine_adapter` runs with a `GitHubRoadmapStore` and a `clone_path`
- **THEN** `store.clone_path` equals `source` when `plan_refine` is called
