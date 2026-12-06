## MODIFIED Requirements

### Requirement: The check reads the ADRs of the repository
The check SHALL list the files of `docs/adr/` on the default branch once for a run, before it selects the items. It SHALL read each file named with four digits, a hyphen and a name that ends with `.md`, and keep its number, its title, its front matter and its `Considered Options` section. It SHALL read the status from the front matter, never from prose. A failed read SHALL stop the run, but a missing directory SHALL NOT. A front matter that is not valid SHALL leave its record out.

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
- **THEN** its output lists the read of `docs/adr` and the read of each file of it, with the `gh` command of each

## ADDED Requirements

### Requirement: The reader ignores a front matter key that it does not define
`read_adrs` SHALL ignore a front matter key that `AdrFrontMatter` does not define, such as `tags`, `parent` or `nav_order`, and SHALL keep the record with no warning.

#### Scenario: Unknown front matter keys
- **WHEN** a record of the repository holds `tags: [a]`, `parent: ADR-0001` and `nav_order: 3`
- **THEN** `read_adrs` returns an `Adr` for it with its number and its title, and logs no warning

### Requirement: The reader takes decision-makers as text or a list
`read_adrs` SHALL read `decision-makers` as a text value or as a list of values and SHALL keep the record with no warning.

#### Scenario: Free-text and listed decision-makers
- **WHEN** a record holds `decision-makers: Ann, Bob` and another record holds a YAML list under `decision-makers`
- **THEN** `read_adrs` returns an `Adr` for each, logs no warning, and the front matter of the first holds one item and that of the second holds one item for each value of its list

### Requirement: The reader normalizes the status of a record
`read_adrs` SHALL match a status value without case, SHALL read `superseded by ADR-NNNN` as `AdrStatus.SUPERSEDED`, and SHALL read a status value that `AdrStatus` does not hold as `AdrStatus.PROPOSED`, so that the record is not in force.

#### Scenario: The status forms of another repository
- **WHEN** three records hold `status: Accepted`, `status: draft` and `status: superseded by ADR-0005`
- **THEN** `read_adrs` logs no warning, the first gives `AdrStatus.ACCEPTED` and reaches the request, and the other two give `AdrStatus.PROPOSED` and `AdrStatus.SUPERSEDED` and do not reach it

#### Scenario: A record with no status
- **WHEN** a record holds no `status` key
- **THEN** `read_adrs` keeps it with no status, and it reaches the request

### Requirement: The reader takes a date of month precision
`read_adrs` SHALL keep a record whose `date` is not a full ISO date, with no date, and SHALL keep the date of a record whose `date` is a full ISO date.

#### Scenario: A month-only date
- **WHEN** a record holds `date: 2025-01` and another holds `date: 2025-01-15`
- **THEN** `read_adrs` logs no warning, the first holds no date, and the second holds the date 2025-01-15

### Requirement: The reader leaves out a record whose front matter is not valid
`read_adrs` SHALL leave out a record whose front matter is still not valid after the lenient read, SHALL log one warning that names the file, and SHALL return the other records.

#### Scenario: A front matter that is not YAML
- **WHEN** the repository holds one valid record and one record whose front matter is not valid YAML
- **THEN** `read_adrs` returns the valid record only, and the warning names the file of the other record

#### Scenario: A link number that is not a quoted string
- **WHEN** a record holds `superseded-by: [0012]`, which YAML reads as the integer 10
- **THEN** `read_adrs` leaves that record out and logs one warning that names its file
