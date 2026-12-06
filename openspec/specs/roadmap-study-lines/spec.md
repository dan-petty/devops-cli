# roadmap-study-lines Specification

## Purpose

Record design studies in hidden `devops-study` HTML comments on roadmap issue bodies and read them from recorded listing snapshots with zero GitHub requests (#5222).

## Requirements

### Requirement: Study line parser
The roadmap SHALL parse a `devops-study` line in an issue body and return its version, date, topic and decision.

#### Scenario: Valid study line gives its four fields
- **WHEN** a test parses an issue body whose line 3 holds `<!-- devops-study: {"v":1,"date":"2026-11-12","topic":"snapshot reader","decision":"hidden line"} -->`
- **THEN** the parser returns version `1`, date `2026-11-12`, topic `snapshot reader` and decision `hidden line`

### Requirement: Invalid study line refused
The parser MUST refuse a bad study line and MUST name the line number.

#### Scenario: Each invalid study line raises with its line number
- **WHEN** a test parses three bodies that hold an unknown field, an integer `topic` and a non-ISO date `12-11-2026`, each on line 7
- **THEN** each parse raises `StudyLineError` naming line number `7`

### Requirement: Study lines from the listing snapshot
A function SHALL return the study line of each issue in a recorded listing snapshot and MUST send no GitHub request.

#### Scenario: Recorded snapshot gives study lines
- **WHEN** `study_lines(snapshot)` in `src/devops_cli/roadmap/project_review/readers.py` reads a recorded `ListingSnapshot` alongside a GitHub client that raises on each request
- **THEN** `study_lines` returns the study line of each issue and sends zero GitHub requests

### Requirement: One copy of the line format
The study-line parser and formatter MUST use `src/devops_cli/roadmap/signal_link.py` and MUST NOT keep a second copy of the line format.

#### Scenario: Formatter and parser round-trip a study line
- **WHEN** a test formats a `StudyLine` with `format_study_link` in `src/devops_cli/roadmap/signal_link.py` and parses the output with `parse_study_links`
- **THEN** the four fields match after the round trip

### Requirement: Self-improvement document names the line
`docs/SELF_IMPROVEMENT.md` MUST name the `devops-study` line, its four fields (`v`, `date`, `topic`, `decision`) and the agent that writes it.

#### Scenario: Self-improvement document states the rule
- **WHEN** `tests/invariants/test_self_improvement_study_line.py` reads `docs/SELF_IMPROVEMENT.md`
- **THEN** the test finds `devops-study`, all four field names and the writer rule

### Requirement: Filing skill names the rule
Each committed copy of `devops-roadmap/SKILL.md` MUST name the `devops-study` line and the rule that the agent writes it.

#### Scenario: Every committed copy of the filing skill states the rule
- **WHEN** `tests/invariants/test_skills.py` reads `.agents/skills/devops-roadmap/SKILL.md`, `.claude/skills/devops-roadmap/SKILL.md` and `.kilocode/skills/devops-roadmap/SKILL.md`
- **THEN** each copy holds `devops-study` and the writer rule
