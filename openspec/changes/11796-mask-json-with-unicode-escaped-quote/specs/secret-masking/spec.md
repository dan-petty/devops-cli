# Spec Delta

## ADDED Requirements

### Requirement: Unicode-escaped JSON quotes are masked at each depth
The secret masking system SHALL treat a quote mark written as the escape `\u0022`, with one to fifteen backslashes before it, as a JSON quote mark. It SHALL mask the value under a credential key at each nesting depth from zero through four when the quote marks use that escape, and it SHALL keep each escape token and its backslashes in the result.

#### Scenario: Nested unicode-escaped JSON at depths zero through four
- **WHEN** a test builds a JSON document with a member whose key is `password` and an invented value in quote marks, next to the member `user` with the value `alice`, then replaces each backslash and quote mark pair in the text with `\u0022` and wraps the text in the member `body` of another JSON text with the same replacement zero through four times
- **THEN** `redact_text` returns text with no occurrence of the invented value at each depth from zero through four, and the label `<masked-password>` is present

#### Scenario: A credential key with the escape in a token document
- **WHEN** a test masks a JSON text at depth one whose member key `token` and value use quote marks written as `\u0022`
- **THEN** the value becomes `<masked-token>`, the key `token` stays, and each `\u0022` token of that document stays in the text

### Requirement: Masked unicode-escaped JSON stays valid and idempotent
The masked result of a JSON document whose quote marks use `\u0022` SHALL parse as JSON at each nesting depth from zero through four. A second call of `redact_text` on the masked result SHALL change nothing.

#### Scenario: Valid JSON at each depth
- **WHEN** a test parses each masked result at depths zero through four with `json.loads`
- **THEN** parsing succeeds at every depth, and the parsed text holds the masked label in place of the invented value

#### Scenario: A second call changes nothing
- **WHEN** a test calls `redact_text` on each masked result of depths zero through four
- **THEN** the second result equals the first result

### Requirement: A log without the escape keeps the existing masking path
For a text with no `\u0022` escape, `redact_text` SHALL run the existing compiled rules without the unicode quote mark handling, adding no work other than a presence test for `u0022`. The mean time that `redact_text` takes on a representative log without that escape SHALL NOT rise by more than 5 percent above the mean time on the default branch.

#### Scenario: An ordinary JSON log does not use the unicode rules
- **WHEN** a test replaces the private helper that applies the unicode quote rules with a sentinel and calls `redact_text` on JSON documents at depths zero and one with no `\u0022` escape
- **THEN** the sentinel is not called and each document is masked as the existing rules mask it

#### Scenario: An ordinary escaped document keeps its result
- **WHEN** a test masks a JSON document at depth zero and a JSON document inside a string at depth one, with the member `password` and a value in quote marks
- **THEN** each value becomes `<masked-password>` and each `json.loads` call parses the result
