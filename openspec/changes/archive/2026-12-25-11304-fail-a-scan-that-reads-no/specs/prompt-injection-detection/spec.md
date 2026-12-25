## ADDED Requirements

### Requirement: Hidden-folder rule reads the path below the target
The injection scan SHALL test the path parts of a file for a leading dot only below the scan target, so a folder with a dot name above the target hides no file.

#### Scenario: A scan target below a hidden folder
- **WHEN** an offline test scans the folder `.hidden` that holds `a.md` with a bidirectional control character
- **THEN** the scan reports one INJ002 finding whose location ends at `a.md:1`

#### Scenario: A hidden folder below the target is not read
- **WHEN** an offline test scans a folder whose only file is `.git/a.md`, which holds a bidirectional control character
- **THEN** the scan reports no finding

#### Scenario: A named file with a dot name
- **WHEN** an offline test scans the file `.hidden/a.md`, which holds a bidirectional control character
- **THEN** the scan reports one INJ002 finding

### Requirement: Pruned-folder rule reads the path below the target
The injection scan SHALL test the path parts of a file for a name of the pruned folder table only below the scan target, so a folder of that name above the target hides no file.

#### Scenario: A target below a pruned folder name
- **WHEN** an offline test scans the folder `node_modules/pkg` that holds `a.md` with a bidirectional control character
- **THEN** the scan reports one INJ002 finding

#### Scenario: A pruned folder below the target is not read
- **WHEN** an offline test scans a folder whose only file is `node_modules/a.md`, which holds a bidirectional control character
- **THEN** the scan reports no finding
