## ADDED Requirements

### Requirement: Dated texts support only history facts in refine proposals
The shared refine reply prompt `src/devops_cli/ai/tasks/roadmap_refine_reply.md` SHALL state that an issue body, a file under `openspec/changes/archive/`, a changelog entry, and a test fixture record a value on their date and SHALL NOT be cited as sources of a current value.

#### Scenario: Reply prompt restricts dated texts to history facts
- **WHEN** a test reads `src/devops_cli/ai/tasks/roadmap_refine_reply.md`
- **THEN** the `sources` section names those four dated text kinds, bans citing them for a current value, and keeps them valid for a history fact

### Requirement: Unpinned live values take a first-read criterion without blocks
When work depends on a live value that no pinned commit file or dated release page gives, `src/devops_cli/ai/tasks/roadmap_refine_reply.md` SHALL instruct refine to write an acceptance criterion that reads the live value first and SHALL forbid setting a `suspected_block`, deferred part, or `person` question on it.

#### Scenario: Reply prompt governs unpinned live values
- **WHEN** a test reads `src/devops_cli/ai/tasks/roadmap_refine_reply.md`
- **THEN** both `sources` and `suspected_block` forbid setting a `suspected_block`, deferred part, or `person` question on an unpinned live value and `sources` requires an acceptance criterion that reads it first
