# Spec Delta

## ADDED Requirements

### Requirement: Price file keeps good overrides

The load of `pricing_overrides.json` SHALL keep each valid price override. It SHALL log a warning that names each bad entry: a value that is not an object, or that fails the price validation. For a file that cannot be read or that holds no JSON object, it SHALL log a warning that names the file.

#### Scenario: Price file with one bad entry
- **WHEN** the price file has a valid entry, an entry with the prompt price `not-a-number` and an entry that is a string
- **THEN** the valid entry prices its model, and one warning names each bad entry

#### Scenario: Price file with no JSON object
- **WHEN** the price file holds `{`, `[]` or a byte that is not UTF-8
- **THEN** the load gives no error, and a warning names the file
