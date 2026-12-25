## ADDED Requirements

### Requirement: The mark of a JSON key opens no value
After a credential name and a separator, the secret masking system SHALL take a quote mark as the end of a JSON key when a colon and a whole JSON item follow the mark. The item after such a key SHALL stay as written. When the character after the colon is no white space and starts no such item, the mark SHALL open a value, also when the value has no closing mark.

#### Scenario: A JSON key that ends with a separator
- **WHEN** secret masking processes `{"token=":[1735000000],"user":"ada"}`
- **THEN** the text comes back unchanged

#### Scenario: A value that starts with a colon
- **WHEN** secret masking processes `password=":hunter2 hunter2hunter2"`
- **THEN** the result is `password="<masked-password>"`

#### Scenario: A value with no closing mark
- **WHEN** secret masking processes `password=":hunter2hunter2`
- **THEN** the result is `password="<masked-password>`
