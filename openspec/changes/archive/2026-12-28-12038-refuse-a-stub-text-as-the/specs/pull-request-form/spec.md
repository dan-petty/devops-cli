# Spec Delta

## ADDED Requirements

### Requirement: The placeholder rule reads the first word of a text
`is_placeholder` in `src/devops_cli/roadmap/pull_form.py` SHALL refuse a text whose first word is one of the words of `_PLACEHOLDER_LEAD_WORDS`, whatever follows it. It SHALL read that word after the characters of `_PLACEHOLDER_EDGES` are removed from the start of the text and from the two ends of the word, and without case. It SHALL keep the whole-text rule of `_PLACEHOLDERS` and the lead `not yet:`. `ReplyText` SHALL refuse each such text with the type `placeholder_text`.

#### Scenario: A stub of one more word
- **WHEN** `is_placeholder` gets `Placeholder reason.`, `Placeholder evidence.` or `Placeholder with different words.`
- **THEN** the call returns `True`, and `ReplyText` refuses the text with the type `placeholder_text`

#### Scenario: A stub with leading punctuation and capital letters
- **WHEN** `is_placeholder` gets `- PLACEHOLDER value.` with 2 spaces and no other text before the dash
- **THEN** the call returns `True`

#### Scenario: A sentence that uses the word after its first word
- **WHEN** `is_placeholder` gets `The placeholder of the template stays in the body.`
- **THEN** the call returns `False`, and a `ReplyText` with that text validates

#### Scenario: A real text that starts with an entry of the fixed list
- **WHEN** `is_placeholder` gets `Draft the release notes`, `Ignore the pending items`, `None of the tests pass.`, `Test results show a pass.`, `- [x] The test passes.`, `x is None when the file is empty`, `Y axis has no unit`, `N/A: the change adds no tool` or `bar chart loses its labels`
- **THEN** the call returns `False`, because the first word of each of these texts is an entry of `_PLACEHOLDERS` that `_PLACEHOLDER_LEAD_WORDS` does not hold

#### Scenario: A text that is an entry of the fixed list
- **WHEN** `is_placeholder` gets `placeholder` or `none`
- **THEN** the call returns `True`, as the whole-text rule gives
