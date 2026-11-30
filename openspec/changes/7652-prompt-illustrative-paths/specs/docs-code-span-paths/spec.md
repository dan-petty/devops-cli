## MODIFIED Requirements

### Requirement: Rule runs over hand-written documents
`devops docs check` SHALL run the code-span path rule over the hand-written document class, which holds hand-written pages, project skills, and the bundled AI knowledge base, and over the prompt class, which holds the Markdown prompts under `src/devops_cli/ai/tasks/` and `src/devops_cli/ai/personas/`.

#### Scenario: Each hand-written document kind is inspected
- **WHEN** the check runs over a tree with one project skill and one knowledge-base document, each with one stale path
- **THEN** the check reports two findings, each with its file and line

#### Scenario: A prompt document is inspected
- **WHEN** the check runs over a tree with one prompt document that holds one stale path
- **THEN** the check reports one finding with the file and line of that path

## ADDED Requirements

### Requirement: An example span in a prompt document is skipped
The rule MUST NOT report a finding for a code span that a `*(example)*` or `_(example)_` mark follows. A span with no such mark is checked as before.

#### Scenario: A marked example and an unmarked stale path
- **WHEN** a prompt document holds `src/app.py:12` *(example)*, `tests/roadmap/test_feature.py` _(example)_, and `tests/roadmap/test_gone.py`
- **THEN** only `tests/roadmap/test_gone.py` reports a finding
