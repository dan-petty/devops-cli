## MODIFIED Requirements

### Requirement: The request holds the decisions of the ADRs
The request of an item SHALL hold the key `decisions`. For each ADR in force it SHALL hold the number as four digits, the title, a line `Amended by` with each ADR of its `amended-by`, and the options, the highest number first. The text SHALL hold at most `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` tokens. The cut SHALL take whole entries, and the job SHALL log a warning that names each ADR that the cut leaves out. A repository with no `docs/adr/` SHALL send no `decisions` key.

#### Scenario: Two ADRs
- **WHEN** the repository holds ADR 0006 with `amended-by: ["9001"]`, ADR 0007, and ADR 9001 with `supersedes: ["0007"]` and `amends: ["0006"]`
- **THEN** `decisions` holds the entry of ADR 9001, then the entry of ADR 0006, and no entry of ADR 0007
- **AND** the entry of ADR 0006 holds the line `Amended by ADR 9001.` and its options

#### Scenario: The decisions are cut to the cap
- **WHEN** the entries of the ADRs hold more tokens than `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`
- **THEN** `decisions` holds whole entries only, starts with the ADR of the highest number, and holds no more tokens than the cap
- **AND** a warning names each ADR that the cut leaves out

#### Scenario: A repository with no ADR directory
- **WHEN** the repository has no `docs/adr/`
- **THEN** the request holds no `decisions` key, and the verdict is the one that the reply gives
