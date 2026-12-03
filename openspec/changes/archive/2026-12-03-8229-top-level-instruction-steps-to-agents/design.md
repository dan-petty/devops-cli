# Design

## Decisions

- One source holds the rule: the section "Agent Steps" of `SECURITY.md`. `AGENTS.md` is at its cap of 4,500 characters (`CONST_AGENTS_MD_MAX_CHARS`, 4,500 characters on the base), so its person-only line stays one line and links the section. The other documents link the section and do not repeat it.
- The person-only line keeps its place (line 21), because `ALLOWED_OWNER_CLASS_SOURCES` of `src/devops_cli/roadmap/resolve.py` cites `AGENTS.md:21`.
- The review after each step is the default. Both reviews apply to a step that deletes, revokes or replaces a live object. This follows the owner direction of 2026-12-03.
- A change of an agent access level stays one owner edit of `config.yaml`, because AGENTS.md rule 12 forbids an agent edit and `refuse_agent_raise` refuses it. The agent proposes the change in a comment.
- A dismissal of a code scanning alert is an agent step only for `false positive` and `used in tests`. A `won't fix` dismissal accepts a risk past the limit of "A Finding with No Fix", so it stays with the owner.

## Rejected alternatives

- Raise `CONST_AGENTS_MD_MAX_CHARS` to hold the full rule in `AGENTS.md`: rejected. The spec `agent-instructions` caps it at 4,500, and an edit of a threshold is not in the scope of #8229.
- Keep the long list "labels, milestones, duplicates, evaluation verdicts" in `AGENTS.md` line 21: rejected. With the agent steps it gives 453 characters on the line against 399 on the base, so `AGENTS.md` goes past its cap.
- Let an agent set `infra.repos[].agent_access` or `tf.stacks[].agent_access`: rejected. Both live in `config.yaml` (`.gitignore` line `/config.yaml`), and AGENTS.md rule 12 forbids an agent edit of it.
