# roadmap-alternatives/adr Specification

## Purpose
How an alternatives check reads the ADRs of the repository: their decisions, their supersession, their hash, and their rejection rules.

## Requirements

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

### Requirement: The check leaves out an ADR that a later ADR supersedes
The check SHALL keep only the ADRs in force: an ADR whose `status` is `accepted`, or that has no status, whose `superseded-by` is empty and whose number no `supersedes` of another ADR names. Either ADR of a supersession can say so in its front matter. An ADR that another ADR amends SHALL stay.

#### Scenario: The older ADR says so
- **WHEN** ADR 0001 has `superseded-by: ["0002"]` and ADR 0002 has no `supersedes`
- **THEN** the check keeps ADR 0002 and leaves out ADR 0001

#### Scenario: The newer ADR says so
- **WHEN** ADR 0005 has `supersedes: ["0004"]` and ADR 0004 has no `superseded-by`
- **THEN** the check leaves out ADR 0004

#### Scenario: An ADR that is not accepted
- **WHEN** ADRs have the status `proposed`, `rejected`, `deprecated` and `superseded`, an ADR has `status: accepted` and an ADR has no front matter
- **THEN** the check keeps the accepted ADR and the ADR with no front matter only

#### Scenario: An ADR that a later ADR amends or supersedes in part
- **WHEN** ADR 0004 has `amended-by: ["0014"]`, the link of an amendment or of a supersession in part, and ADR 0014 has `amends: ["0004"]`
- **THEN** the check keeps both ADRs, and the entry of ADR 0004 names ADR 0014

### Requirement: The request holds the decisions of the ADRs
The request of an item SHALL hold the key `decisions`. It SHALL hold the newest ADRs in force in full (number as four digits, title, `Amended by` line, and `Considered Options`) up to `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`, followed by one `ADR NNNN: <title>` index line for every other ADR in force within the token cap. No warning SHALL be logged for an ADR retained in the index. A repository with no `docs/adr/` SHALL send no `decisions` key.

#### Scenario: Two ADRs
- **WHEN** the repository holds ADR 0006 with `amended-by: ["9001"]`, ADR 0007, and ADR 9001 with `supersedes: ["0007"]` and `amends: ["0006"]`
- **THEN** `decisions` holds the entry of ADR 9001, then the entry of ADR 0006, and no entry of ADR 0007
- **AND** the entry of ADR 0006 holds the line `Amended by ADR 9001.` and its options

#### Scenario: The decisions are cut to the cap
- **WHEN** the entries of the ADRs hold more tokens than `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`
- **THEN** `decisions` holds whole newest entries first followed by `ADR NNNN: <title>` index lines for the remaining ADRs in force, holds no more tokens than the cap, and logs no warning for indexed ADRs

#### Scenario: Five ADRs with a cap of 500 tokens
- **WHEN** a test builds the request with five ADRs in force and a cap of 500 tokens
- **THEN** `decisions` starts with the whole entries that fit, holds the line `ADR NNNN: <title>` for each other ADR in force, holds at most 500 tokens, and logs no warning about a record that the index holds

#### Scenario: A repository with no ADR directory
- **WHEN** the repository has no `docs/adr/`
- **THEN** the request holds no `decisions` key, and the verdict is the one that the reply gives

### Requirement: A change of the ADRs makes a check due
The check SHALL take an item of no skip class whose check is current when its recorded `alternatives.adr_hash` differs from the hash of the ADRs at HEAD, or when its check recorded none, in the order of the items whose check is old. It SHALL NOT take a skip-class item for that reason.

#### Scenario: Another ADR hash
- **WHEN** four items were checked 2 days ago with unchanged bodies: one with the hash at HEAD, one with another hash, one with no hash, and one skip-class item with no hash
- **THEN** the run takes the items with another hash and with no hash, and leaves the other two current

### Requirement: ADR rejection ignores link targets
`rejects()` SHALL ignore Markdown link targets when matching a tool name in an ADR.

#### Scenario: A repository named only in an issue link
- **WHEN** `rejects()` inspects ADR 0014 with `<owner>/devops-cli` and `devops-cli`
- **THEN** `rejects()` returns `False`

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

### Requirement: Confirmed ADR conflict detection against rejected options and item prose
`alternatives` SHALL accept an optional `adr_conflict` (`adr`, `option`, `quote`) on `AlternativesReply`, confirm in code that `adr` is in `decisions`, `option` names a non-chosen rejected option of that ADR, and `quote` appears in `title` or body text outside both job blocks, drop unconfirmed proposals, and make no extra calls for repositories lacking `docs/adr/`.

#### Scenario: Confirmed vs unconfirmed ADR conflict and no-ADR repository
- **WHEN** the fake model proposes `adr_conflict` for a rejected option quoted in item text, for an ADR absent from `decisions`, for a chosen option, or for a missing quote, and when a repository has no `docs/adr/`
- **THEN** only the confirmed proposal is kept, unconfirmed proposals produce no `alternatives.adr_conflict`, and repositories without `docs/adr/` issue the same number of model calls as baseline

### Requirement: The read tool gives an indexed entry
The toolset of the check MUST give the full entry of one ADR in force by its number.

#### Scenario: Read an indexed ADR
- **WHEN** the model calls the ADR read tool with the number of an ADR that the index holds
- **THEN** the tool returns that ADR's full entry, and the first line of the entry is the index line of that ADR

### Requirement: The read tool refuses a number that is not in force
The ADR read tool MUST return a tool error for a number that no ADR in force holds.

#### Scenario: Read a superseded ADR
- **WHEN** the model calls the ADR read tool with the number of a superseded ADR
- **THEN** the tool returns an error that names the number, and it returns no entry

### Requirement: The check confirms a rejection by an indexed ADR
`_confirmed_adr` MUST confirm the ADR of a reply against all ADRs in force.

#### Scenario: A reply names a tool that an indexed ADR rejects
- **WHEN** the reply names a tool, and an ADR that the index holds rejects that tool
- **THEN** the check records the verdict `rejected` and the number of that ADR

### Requirement: The ADR hash covers all ADRs in force
`adr_hash` MUST change when any ADR in force changes, in full or in the index.

#### Scenario: An indexed ADR changes
- **WHEN** a test computes `adr_hash_of` over two tuples of ADRs in force that differ only in an ADR that the index holds
- **THEN** the two hashes differ
