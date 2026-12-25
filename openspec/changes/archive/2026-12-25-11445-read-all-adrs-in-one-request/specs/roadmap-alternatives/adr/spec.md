# Spec Delta

## MODIFIED Requirements

### Requirement: The check reads the ADRs of the repository
The check SHALL read the files of `docs/adr/` on the default branch once for a run, in one GitHub request, before it selects the items. It SHALL keep the number, the title, the front matter and the `Considered Options` section of each file named with four digits, a hyphen and a name that ends with `.md`. It SHALL read the status from the front matter only. A failed read SHALL stop the run, but a missing directory SHALL NOT. A front matter that is not valid SHALL leave its record out.

#### Scenario: A file that is no ADR
- **WHEN** `docs/adr/` holds `README.md` and `0009-third.md`
- **THEN** the check keeps the third ADR only

#### Scenario: An ADR with no options
- **WHEN** an ADR has a title and no `Considered Options` section
- **THEN** the check keeps its number and its title and no options text

#### Scenario: A front matter that is not valid
- **WHEN** the front matter of `docs/adr/0011-old.md` holds a record number that is not a quoted string of four digits
- **THEN** the check leaves `docs/adr/0011-old.md` out of the request, logs one warning that names it, and keeps the other records

#### Scenario: A run of skip-class items
- **WHEN** every selected item is a skip class
- **THEN** the run reads `docs/adr/` once and makes no model call

#### Scenario: A failed read
- **WHEN** GitHub fails the read of `docs/adr/` with a server error
- **THEN** the run stops with that error and writes no check

#### Scenario: A dry run
- **WHEN** the command runs with `--dry-run`
- **THEN** its output lists one read of the files of `docs/adr`, with its `gh` command

#### Scenario: Many ADRs
- **WHEN** `docs/adr/` holds 89 records
- **THEN** the check reads all of them with one GitHub request

#### Scenario: A text that the answer cuts
- **WHEN** the answer cuts the text of one ADR
- **THEN** the check reads that ADR from the contents of the repository, and the others from the answer

#### Scenario: A binary file beside the ADRs
- **WHEN** `docs/adr/` holds one ADR and `diagram.png`, whose text GitHub does not give
- **THEN** the check reads the ADR and sends no request for the diagram
