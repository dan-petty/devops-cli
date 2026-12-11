# Delta for project-brain/digest

## ADDED Requirements

### Requirement: One count for each alternatives brain read
The alternatives check SHALL record one `devops_cli_brain_first_reads_total` count for each brain read, with `row="alternatives"` and `result` set to `answered`, `partial` or `none`, and SHALL record no count for a check that reads no brain.

#### Scenario: Three fixture first reads
- **WHEN** a test runs the alternatives check of three fixture items with the `otlp` fake, and the fixture brain index makes the digest give one answered, one partial and one none result
- **THEN** the fake holds three `devops_cli_brain_first_reads_total` observations, each with `row="alternatives"` and one `result` of `answered`, `partial` and `none`

### Requirement: Answered first read
The alternatives check SHALL record `result="answered"` when the brain digest holds an entry for every near item that the item entry names, the tool entry that each near item names, and no cut leaves out an entry.

#### Scenario: A digest that answers in full
- **WHEN** a test runs the alternatives check of an item whose index entry names two near items, and the fixture brain index holds an entry and a tool entry for each
- **THEN** the fake holds `devops_cli_brain_first_reads_total` with `row="alternatives"` and `result="answered"`

### Requirement: Partial first read
The alternatives check SHALL record `result="partial"` when the brain digest holds at least one entry but a named near item has no entry, a named tool entry is missing, or a cut leaves out an entry.

#### Scenario: A digest that answers in part
- **WHEN** a test runs the alternatives check of an item whose index entry names three near items, and the fixture brain index holds no entry of one of them
- **THEN** the fake holds `devops_cli_brain_first_reads_total` with `row="alternatives"` and `result="partial"`

### Requirement: First read with no entry
The alternatives check SHALL record `result="none"` when the digest returns no entry, as for an item with no entry in the brain index, an item entry that names no near item, or a store that does not answer.

#### Scenario: A digest with no entry
- **WHEN** a test runs the alternatives check of an item that the fixture brain index does not hold
- **THEN** the fake holds `devops_cli_brain_first_reads_total` with `row="alternatives"` and `result="none"`

### Requirement: The brain sync keeps its count
The brain sync SHALL keep its `devops_cli_brain_first_reads_total` count with the label `row` only and no `result` label.

#### Scenario: A sync of one new entry
- **WHEN** a test syncs a round that writes one new entry, with the `otlp` fake installed
- **THEN** the fake holds one `devops_cli_brain_first_reads_total` observation with the `row` attribute and no `result` attribute
