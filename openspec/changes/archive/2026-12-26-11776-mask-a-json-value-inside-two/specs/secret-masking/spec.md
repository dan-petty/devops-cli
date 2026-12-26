# Spec Delta

## MODIFIED Requirements

### Requirement: The value of a key in quote marks is masked and JSON stays valid
The secret masking system SHALL apply the rule above to a key in quote marks, also in a JSON document inside a string of another one. The value SHALL end at the quote mark that opened it, or at the end of the outer string, and not at an escaped quote mark. A value with no quote marks, such as a number, SHALL get the quote marks of the key. A JSON document SHALL stay valid at each depth of strings that holds it, and the keys of the document SHALL be read through nine strings.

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
The secret masking system SHALL read the keys of a JSON document that two or more strings hold, or whose quote marks are written as `\u0022` in one string or more. It SHALL decode each string that can hold such a document, at most eight strings deep, mask the deepest text first with the rules above, and encode a changed text as a JSON string again. It SHALL decode no string of a text that has no `\u0022` and no quote mark with 3, 7, 11 or more backslashes before it.

#### Scenario: A credential at each depth from 0 through 4
- **WHEN** secret masking processes, for each of the four names, a JSON document that holds that name with a value and the member `user` with `alice`, inside the member `body` of another JSON document zero through four times deep
- **THEN** each value is masked with the label of its name, being one of `<masked-password>`, `<masked-token>`, `<masked-api-key>` and `<masked-secret>`, `json.loads` parses the outer text and each `body` string that it holds, and the member `user` keeps the value `alice`

#### Scenario: Quote marks written as a unicode escape
- **WHEN** secret masking processes a JSON document with a credential inside one through four strings, and each quote mark in a string is written as `\u0022`
- **THEN** the credential is masked with the label of its name, and `json.loads` parses the outer text and each string that holds a document

#### Scenario: A second credential in the same document
- **WHEN** secret masking processes a JSON document with a value under `password` and a member that holds an `export` line with a short value in quote marks, inside zero through seven strings
- **THEN** the value under `password` is masked, and `json.loads` parses the outer text and each string that holds a document

#### Scenario: A second run of the mask changes nothing
- **WHEN** a second call of secret masking processes each masked document of depths 0 through 4
- **THEN** its result equals the text that the first call gave

#### Scenario: A log with no deep escape makes no JSON parse
- **WHEN** secret masking processes a log of JSON lines at depths 0 and 1 while a spy wraps `json.loads`
- **THEN** the spy records zero calls

### Requirement: A quote mark inside a value with no quote marks is a part of it
In a value with no quote marks, the secret masking system SHALL read a quote mark between two word characters as a part of the value. It SHALL end the value at that mark when the mark starts the name of the next value or opens a string with a prefix, such as a bytes literal. When a text has no string that the system decodes, the value ends at a quote mark that the text writes as `\"`.

#### Scenario: A password with a quote mark in a connection string
- **WHEN** secret masking processes `Password=` with a value that has an apostrophe between two letters, and `;Timeout=5` after it, as plain text and as a JSON string with the escape `\u0027`
- **THEN** no part of the value stays, and `;Timeout=5` stays

#### Scenario: A bytes literal with white space
- **WHEN** secret masking processes `password=` with a Python bytes literal that holds a comma and a space, in code and in data
- **THEN** no part of the value stays, and the prefix and both quote marks stay

#### Scenario: A password with a quote mark in a nested document
- **WHEN** secret masking processes a JSON document inside one or two strings, whose member holds `Password=` with a value that has a quote mark between two letters, and each writer uses `\"` or `\u0022`
- **THEN** no part of the value stays, and `json.loads` parses the outer text

### Requirement: A stray quote mark affects one line only
The secret masking system SHALL end the search for the string of a nested JSON document at the end of the line.

#### Scenario: A line with one quote mark before lines of JSON
- **WHEN** secret masking processes a line with one quote mark, and then lines that each hold a nested JSON document with a credential
- **THEN** each of these lines is masked as it is masked alone
