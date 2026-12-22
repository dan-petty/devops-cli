## ADDED Requirements

### Requirement: Renovate branch needs only the build
The build of the bundle SHALL be the one step that a Renovate update of a package of the bundle needs. The commit on the `renovate/*` branch SHALL change only files under `src/devops_cli/roadmap/project_review/assets/ui/`. An update that also needs a change of `web/` SHALL get its own pull request.

#### Scenario: Title needs no step
- **WHEN** Renovate opens a pull request for a package of the bundle, and an agent commits the new bundle to its branch
- **THEN** the check `Semantic PR title` passes with the title that Renovate wrote, and the merge commit has the type `fix`.
