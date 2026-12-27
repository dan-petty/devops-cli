## ADDED Requirements

### Requirement: The success line of a scan report names the scanners that ran
With no finding at or above the threshold, the table output of `devops scan report` SHALL print a success line only when at least one scanner has the status `ran`, and that line SHALL name each of them. When no scanner ran, the output SHALL warn that nothing was checked, or, when a scanner has a coverage gap, that no scanner checked all of the target. These texts SHALL NOT change the exit code.

#### Scenario: No scanner is installed
- **WHEN** no directory of PATH holds a scanner, and `devops scan report <folder>` runs
- **THEN** the output says `No scanner ran on <folder>, so nothing was checked.` and prints no success line, and the command exits 0

#### Scenario: One scanner ran
- **WHEN** one scanner ran with no finding, a second one has a coverage gap, a third one is not installed, and `devops scan report <folder>` runs
- **THEN** the success line names only the first scanner

#### Scenario: Only a coverage gap
- **WHEN** one scanner has a coverage gap with no finding, no other scanner ran, and `devops scan report <folder>` runs
- **THEN** the output warns that no scanner checked all of the folder, and prints no success line

### Requirement: A scan report gives the reason of each scanner that checked nothing or too little
The table output of `devops scan report` SHALL warn about each scanner that failed, is not installed or has a coverage gap, with the reason. When no scanner ran, it SHALL also warn about each other scanner, with the reason.

#### Scenario: A coverage gap and a scanner that is not installed
- **WHEN** one scanner ran, a second one has a coverage gap, a third one is not installed, a fourth one is not applicable, and `devops scan report <folder>` runs
- **THEN** one warning gives the reason of the second scanner, one warning gives the reason of the third one, and no warning names the fourth one

#### Scenario: No scanner ran
- **WHEN** one scanner is not installed, a second one is not applicable, and `devops scan report <folder>` runs
- **THEN** one warning for each of the two gives its reason

### Requirement: The JSON of a scan report gives the outcome of each scanner
The JSON and YAML output of `devops scan report` SHALL hold `outcomes`, which gives the status and the reason of each scanner by its name.

#### Scenario: A scanner that is not installed
- **WHEN** one scanner ran with no finding, a second one is not installed, and `devops scan report <folder> --json` runs
- **THEN** `outcomes` gives the first scanner the status `ran` and an empty reason, and the second one the status `not installed` and its reason

#### Scenario: A folder with no lock file
- **WHEN** `devops scan report <folder> --json` runs on a folder with no lock file and no package manifest
- **THEN** `outcomes` gives osv-scanner the status `not_applicable` and the reason `No lockfiles found`
