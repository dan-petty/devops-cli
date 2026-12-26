# Spec Delta

## MODIFIED Requirements

### Requirement: The value of a key in quote marks is masked and JSON stays valid
The secret masking system SHALL apply the rule above to a key in quote marks, also in a JSON document inside a string of another one. The value SHALL end at the quote mark that opened it, or at the end of the outer string, and not at an escaped quote mark. A value with no quote marks, such as a number, SHALL get the quote marks of the key. A JSON document SHALL stay valid at each depth of strings that holds it, and the keys of the document SHALL be read at each such depth.

#### Scenario: A JSON document
- **WHEN** secret masking processes a JSON document whose member is the key `password` and a value in quote marks, next to the member `n` with the number 1
- **THEN** the value under `password` is `<masked-password>` in quote marks, the member `n` keeps the number 1, and `json.loads` parses the result

#### Scenario: A JSON document inside a string
- **WHEN** secret masking processes a JSON document inside a string, whose key `token` holds a value in escaped quote marks
- **THEN** the value is `<masked-token>` in the escaped quote marks, the key `token` stays, and `json.loads` parses the text

#### Scenario: A JSON document that a log cut inside a string
- **WHEN** secret masking processes a JSON document inside a string whose member `password` has no closing quote mark, with the member `user` that holds `ada`
- **THEN** the value under `password` is `<masked-password>`, the member `user` keeps `ada`, and `json.loads` parses the outer text

#### Scenario: A Python dictionary that a log cut inside a string
- **WHEN** secret masking processes a JSON document inside a string whose text is a Python dictionary in single quote marks, cut inside the value under `password`, with a member `note` whose value has an apostrophe
- **THEN** the value under `password` is `<masked-password>`, the apostrophe of `note` stays, and `json.loads` parses the outer text

#### Scenario: A JSON number under a password key
- **WHEN** secret masking processes a JSON document whose member is the key `password` with the number 1234567890
- **THEN** the value under `password` is `<masked-password>` in quote marks, and `json.loads` parses the result

## ADDED Requirements

### Requirement: A JSON document inside two or more strings is masked
The secret masking system SHALL read the keys of a JSON document that two or more strings hold. It SHALL decode the string that holds the document, mask the decoded text with the rules above, and encode the masked text as a JSON string again when the mask changed it. It SHALL make that step at most eight strings deep. It SHALL decode no string of a text that holds no three backslashes in a row before a quote mark, and no string whose text holds no credential word.

#### Scenario: A credential at each depth from 0 through 4
- **WHEN** secret masking processes, for each of the four names, a JSON document that holds that name with a value and the member `user` with `alice`, inside the member `body` of another JSON document zero through four times deep
- **THEN** each value is masked with the label of its name, being one of `<masked-password>`, `<masked-token>`, `<masked-api-key>` and `<masked-client-secret>`, `json.loads` parses the outer text and each `body` string that it holds, and the member `user` keeps the value `alice`

#### Scenario: A second run of the mask changes nothing
- **WHEN** a second call of secret masking processes each masked document of depths 0 through 4
- **THEN** its result equals the text that the first call gave

#### Scenario: A log with no deep escape makes no JSON parse
- **WHEN** secret masking processes a log of JSON lines at depths 0 and 1 while a spy wraps `json.loads`
- **THEN** the spy records zero calls
