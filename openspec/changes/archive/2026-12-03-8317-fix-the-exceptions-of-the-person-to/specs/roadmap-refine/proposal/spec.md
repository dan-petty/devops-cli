## MODIFIED Requirements

### Requirement: Refine limits person questions to owner-only acts
The refine reply prompt `src/devops_cli/ai/tasks/roadmap_refine_reply.md` SHALL give the `decision` kind to a project management step, a repository setting and a homelab node. Its `person`-kind sentence SHALL name only the steps that `SECURITY.md` (Agent Steps) leaves to a person. The prompt SHALL ask a `decision` for at least `CONST_ROADMAP_REFINE_MIN_OPTIONS` options and SHALL name `Pending a person after the merge`.

#### Scenario: Refine reply prompt restricts person questions to owner-only decisions
- **WHEN** a test reads `src/devops_cli/ai/tasks/roadmap_refine_reply.md`
- **THEN** the `person` sentence names a secret value, hardware, a release step, `config.yaml`, an exposed credential, the 14-day limit, a forced drain and the provider spend limit, and names no repository setting, homelab node, project management step, merge, milestone, label or host; the sentence about a step after delivery names the merge outside homelab; the `decision` sentence names all three agent steps, and the `options` line asks for at least 2 options
