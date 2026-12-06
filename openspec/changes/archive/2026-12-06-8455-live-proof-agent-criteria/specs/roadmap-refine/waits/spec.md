# roadmap-refine/waits Specification Delta

## ADDED Requirements

### Requirement: Post-release live proofs use an agent criterion and one-command items use next_step=agent
`refine` and `resolve_answer` SHALL classify post-release live proofs and live reads via one shared helper into `Pending an agent after the release` (naming the command, earliest start, and retention-based latest start without `a person MUST complete`), while keeping `Pending a person after the merge` for owner-only merge steps. When `cannot_build` sets `agent_command`, refine SHALL record `refine.next_step=agent` and `refine.agent_command` without `refine.cannot_build`. `CONST_ROADMAP_REFINE_RULES_SINCE` MUST match `docs/roadmap/refine.md`.

#### Scenario: Live proof criterion vs merge criterion and one-command agent item
- **WHEN** `validate_proposal` receives a post-release live-proof question or a `cannot_build` reply with `agent_command`
- **THEN** a live-proof question adds `Pending an agent after the release`, a merge question adds `Pending a person after the merge`, and a one-command `cannot_build` reply sets `refine.next_step=agent` and `refine.agent_command`
