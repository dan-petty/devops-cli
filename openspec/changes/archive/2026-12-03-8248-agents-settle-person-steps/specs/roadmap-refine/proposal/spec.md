## MODIFIED Requirements

### Requirement: Only a person's decision waits on a person
A pre-build question of kind `person` SHALL be an open question with "(a person decides)", and the item SHALL wait on a person. Post-merge merge questions and post-release live-proof questions SHALL become no open question, and an open question with no "(a person decides)" mark SHALL NOT wait on a person.

#### Scenario: A decision that AGENTS.md reserves for a person
- **WHEN** the proposal asks "Which value does the owner type for the deploy key?" as a `person` question and the proposal passes its form check
- **THEN** the item waits on a person, the Open questions of its refine section hold "Which value does the owner type for the deploy key? (a person decides)", and the comment names Open questions

### Requirement: Refine limits person questions to owner-only acts
The refine reply prompt `src/devops_cli/ai/tasks/roadmap_refine_reply.md` SHALL give the `decision` kind to a project management step, a repository setting and a homelab node. Its `person`-kind sentence SHALL name only the steps that `SECURITY.md` (Agent Steps) leaves to a person, with no merge word, milestone, label or host. The prompt SHALL ask a `decision` for at least `CONST_ROADMAP_REFINE_MIN_OPTIONS` options and SHALL name `Pending a person after the merge`.

#### Scenario: Refine reply prompt restricts person questions to owner-only decisions
- **WHEN** a test reads `src/devops_cli/ai/tasks/roadmap_refine_reply.md`
- **THEN** the `person` sentence names no repository setting, homelab node, project management step, merge, milestone, label or host, the `decision` sentence names all three agent steps, the `options` line asks for at least 2 options, and the prompt contains `Pending a person after the merge`

### Requirement: Pre-build person questions still wait
`validate_proposal` MUST keep a `person` question open when its answer changes the pre-build plan, including a secret value, hardware or an edit of `config.yaml`, also when the question mentions merging.

#### Scenario: Pre-build person questions hold the item
- **WHEN** a proposal asks "Which value does the owner type for the deploy key?", "Which config.yaml setting enables the merge?", and "Which disk does the owner put in the node before the deploy?" as `person` questions
- **THEN** all three stay in `open_questions`, `check_ready` returns false, and `next_step_of` returns `person`
