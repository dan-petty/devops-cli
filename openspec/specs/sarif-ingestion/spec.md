# sarif-ingestion Specification

## Purpose

How devops-cli reads a SARIF 2.1.0 document into findings: the one reader `from_sarif`, the decoding of each location URI, the results that it skips, and the readers that use it, such as the scanner adapters and the tool canaries.

## Requirements

### Requirement: A location URI decodes to the path that it names
`from_sarif` SHALL decode each percent escape of a location URI one time. It SHALL give the local path of a `file` URI, and it SHALL keep a relative URI relative.

#### Scenario: A file URI holds %20 and %2520
- **WHEN** a SARIF result has the URI `file:///<tree>/sub%20dir/b%2520.py`
- **THEN** the path of its finding is `<tree>/sub dir/b%20.py`

#### Scenario: A relative URI holds %20
- **WHEN** a SARIF result has the URI `src/a%20b.py`
- **THEN** the path of its finding is `src/a b.py`

### Requirement: A location URI resolves through the base ids of its run
`from_sarif` SHALL resolve the `uriBaseId` of a location through the `originalUriBaseIds` of its run, also through a base URI that names a base id of its own. It SHALL stop at a base id that it met before and at a base id that the run does not define.

#### Scenario: A chain of two base ids
- **WHEN** a result has the URI `a%20b.py` with the base id `SRCROOT`, `SRCROOT` is `src/` with the base id `REPO`, and `REPO` is `file:///repo/`
- **THEN** the path of its finding is `/repo/src/a b.py`

#### Scenario: Two base ids name each other
- **WHEN** a result has the URI `a.py` with the base id `A`, `A` is `x/` with the base id `B`, and `B` is `y/` with the base id `A`
- **THEN** `from_sarif` returns one finding with the path `y/x/a.py`

### Requirement: A malformed URI drops only its own result
`from_sarif` SHALL skip a result whose `file` URI names no local path, such as a URI that names a host or that is not absolute. It SHALL also skip a result when its URI or a base URI in its `uriBaseId` chain is malformed. It SHALL keep each other result of the document.

#### Scenario: One result has a host in its file URI
- **WHEN** a SARIF document has one result with the URI `file://host/x.py` and one result with the URI `kept.py`
- **THEN** `from_sarif` returns one finding, with the path `kept.py`

#### Scenario: The base URI of one result is malformed
- **WHEN** a SARIF document has one result with the URI `a.py` and the base id `SRC`, `SRC` is `http://[bad/`, and one result has the URI `kept.py`
- **THEN** `from_sarif` returns one finding, with the path `kept.py`

### Requirement: The reader keeps the fix and the help URI of a result
`from_sarif` SHALL put the description of the first fix of a result into `fix_description` and the `helpUri` of its rule into `references`. The `fix` of a finding SHALL stay the `help` of its rule.

#### Scenario: A result has a fix and its rule has a help URI
- **WHEN** a result has a fix with the description `Replace with None`, and its rule has the help `guidance` and the help URI `https://example.com/r`
- **THEN** the finding has the `fix` `guidance`, the `fix_description` `Replace with None` and the `references` `("https://example.com/r",)`

### Requirement: The SARIF canary reads every run
The canary of Ruff and golangci-lint SHALL read the `(rule, line)` pairs of every run of a SARIF document through `from_sarif`, and SHALL give no pair for an output that is not a SARIF 2.1.0 document.

#### Scenario: A document has two runs
- **WHEN** `parse_canary_output("ruff", ...)` reads a SARIF document with the result `B006` at line 21 in its first run and `F401` at line 3 in its second run
- **THEN** it returns `{("B006", 21), ("F401", 3)}`

#### Scenario: An output that is not SARIF
- **WHEN** `parse_canary_output("golangci-lint", ...)` reads an empty output, `[]`, `{}` or a text line
- **THEN** it returns no pair
