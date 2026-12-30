# Spec Delta

## ADDED Requirements

### Requirement: The design spec numbers each rule of its families
`docs/DESIGN.md` SHALL hold the chart rules C1 to C15, the table rules T1 to T10, the drawing rules D1 to D13, the fact rules F1 to F8 and the page rules P1 to P7, each one time and in order.

#### Scenario: A rule number is absent or twice
- **WHEN** the test reads each table with the header Rule, Name and Rule text
- **THEN** each family has consecutive numbers from 1 to its last rule

### Requirement: Each ground behind text is quiet
`color.bg`, `color.surface`, `color.screen` and `color.band` SHALL have an OKLCh chroma of 0.02 or less in each theme.

#### Scenario: The grounds are measured
- **WHEN** the test converts the four built colors of the light and of the dark theme to OKLCh
- **THEN** no chroma is more than 0.02

## MODIFIED Requirements

### Requirement: The status mark has one form in the phosphor layer and in the reports
`phosphor-status` SHALL have the box, the text and the status colors of the `.status-mark` of `report.css`. `docs/DESIGN.md` SHALL give the five shapes of the report template. The state "Not known" SHALL have a dashed circle in the neutral color of the state Info. The `.status-mark` of the web bundle SHALL have the same color for each of the five states.

#### Scenario: The two status marks are compared
- **WHEN** the test compares the declarations of `phosphor-status` and of `.status-mark`, and the shapes of `docs/DESIGN.md` and of `report.html.j2`
- **THEN** the display, the alignment, the gap, the font, the size, the line height, the colors of the five states and the five shapes are equal
