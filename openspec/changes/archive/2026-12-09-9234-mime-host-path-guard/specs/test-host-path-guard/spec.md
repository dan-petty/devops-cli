## ADDED Requirements

### Requirement: The guard allows the system mime table
The host path guard SHALL allow a read of `/etc/mime.types`, which `mimetypes` reads at the first lookup of a process, and SHALL keep the refusal of other files outside the allowed roots.

#### Scenario: First mime lookup of a process
- **WHEN** a test resets the state of `mimetypes` and looks up the type of `example.py`
- **THEN** the guard allows the read of `/etc/mime.types` and the lookup gives `text/x-python`

#### Scenario: Another system file
- **WHEN** a test opens a file outside the checkout, the temporary directory, the interpreter and the allowed system files
- **THEN** the guard refuses the path
