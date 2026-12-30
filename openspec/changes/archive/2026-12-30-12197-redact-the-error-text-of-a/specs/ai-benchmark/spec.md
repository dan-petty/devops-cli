# Spec Delta

## ADDED Requirements

### Requirement: A failed peer evaluation redacts its error text

The benchmark runner SHALL pass the text of a failed peer evaluation through `redact_text()` before it logs that text, and SHALL put only the masked text in the `feedback` of the returned peer grade, which the saved report holds.

#### Scenario: A failed peer evaluation holds a credential

- **WHEN** the evaluator client of a peer evaluation raises an exception whose text holds a synthetic GitHub token
- **THEN** the log record of the peer evaluation failure and the `feedback` of the returned peer grade hold the masked form of the token and no part of its value

### Requirement: An embedding failure redacts the whole reason before its cut

The embedding benchmark runner SHALL pass the whole reason text of a failed run through `redact_text()` before it cuts that text to the maximum length of an error detail, so the cut cannot split a secret into a part that the mask does not find. The log line, the terminal line and the `error` of the saved result SHALL hold the masked text.

#### Scenario: An embedding failure holds a credential past the cut

- **WHEN** an embedding run fails with an exception whose text holds a synthetic GitHub token and is longer than the maximum length of an error detail
- **THEN** the reason of the failed result, the log record and the terminal line hold the masked form of the token and no part of its value
