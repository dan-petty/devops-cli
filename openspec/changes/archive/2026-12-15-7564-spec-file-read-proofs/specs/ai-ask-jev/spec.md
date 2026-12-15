## MODIFIED Requirements

### Requirement: The skill tells an agent when to ask Jev
The skill `ask-jev` SHALL name the command and the tool, say when to ask and when not to ask, say that a secret never goes to Jev, and say that a Jev answer is evidence and not a verdict. It SHALL exist with the same text in `.claude/skills`, `.agents/skills` and `.kilocode/skills`.

#### Scenario: The skill roots are compared
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** the texts are equal and name `devops ai ask-jev` and `ai_ask_jev`
