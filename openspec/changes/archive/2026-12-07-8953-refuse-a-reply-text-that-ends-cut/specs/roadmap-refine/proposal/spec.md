# Spec Delta

## ADDED Requirements

### Requirement: The refine reply holds no cut text
`ReplyText` SHALL refuse a text that ends in a cut marker, with the error type `placeholder_text`. A cut marker is `(truncated)`, or `[truncated` followed by any text up to `]`, with an optional `...` or `…` before it, in any case. A text that names the marker before its end SHALL stay valid.

#### Scenario: A deferred part that ends in a cut marker
- **WHEN** a reply gives a deferred part whose `problem` is ``It reports no group for band `review`... (truncated)``
- **THEN** the schema refuses the reply with the type `placeholder_text`, the reply goes back to the model once, and a second such reply files no issue and writes nothing to the item

#### Scenario: The marker in a sentence
- **WHEN** a reply sets `problem_statement` to `The summary ends in "(truncated)" today, and this change keeps it whole.`
- **THEN** the schema accepts the reply
