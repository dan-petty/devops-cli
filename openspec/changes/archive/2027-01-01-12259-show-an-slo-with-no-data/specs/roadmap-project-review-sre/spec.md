# Spec Delta: roadmap-project-review-sre

## ADDED Requirements

### Requirement: Record a Sloth SLO with no series
The SRE review SHALL record the name of each Sloth SLO of the configured specs in
`SreReview.unmeasured_slos` when the error query or the total query of that SLO gives no series over
the review window. It SHALL NOT add an SLO to the SLO table when its queries give no series.

#### Scenario: A Sloth SLO gives no series
- **WHEN** `evaluate_sre` runs with a Sloth spec of one SLO and a Prometheus answer with no series for each query of the window
- **THEN** `SreReview.unmeasured_slos` holds the name `<service>/<name>` of that SLO, and `SreReview.slos` holds no row

#### Scenario: A Sloth SLO gives both series
- **WHEN** `evaluate_sre` runs with a Sloth spec of one SLO and an error series and a total series that hold a value
- **THEN** `SreReview.unmeasured_slos` is empty, and `SreReview.slos` holds one row

### Requirement: Record the stage SLO with no series
The SRE review SHALL record `roadmap-service/stage` in `SreReview.unmeasured_slos` when the 7-day
stage query gives no series over the review window.

#### Scenario: The stage query gives no series
- **WHEN** `evaluate_sre` runs with a Prometheus answer with no series for the stage good query or the stage total query
- **THEN** `SreReview.unmeasured_slos` holds `roadmap-service/stage`, and `SreReview.stage_sli` is `None`

### Requirement: The SLO tile and summary count an unmeasured SLO
The tile "SLOs met" and each summary phrase of the SLOs SHALL count each unmeasured SLO in its
total. The tile SHALL have the state "Not known" when no SLO is breached or at risk, and the
summary phrase SHALL add the note `(<n> had no reading)`.

#### Scenario: One SLO met and one SLO with no series
- **WHEN** a review has one SLO row with the status `met` and one SLO in `SreReview.unmeasured_slos`
- **THEN** the tile "SLOs met" has the value `1 / 2` and the state "Not known", the sentence of the
  section "Outages & reliability" says `1 of 2 SLOs met objective (1 had no reading)`, and the
  executive summary says the same

### Requirement: A known SLO breach stays above Not known
The tile "SLOs met" and the summary of the SLOs SHALL keep the state of a breached or at-risk SLO
when an unmeasured SLO is also present, and the summary SHALL still say how many SLOs had no
reading.

#### Scenario: A breached SLO and an SLO with no series
- **WHEN** a review has one SLO row with the status `breached` and one SLO in
  `SreReview.unmeasured_slos`
- **THEN** the tile "SLOs met" has the state "Fail", and the sentence of the section
  "Outages & reliability" says `1 of 2 SLOs breached (1 had no reading)`

#### Scenario: An at-risk SLO and an SLO with no series
- **WHEN** a review has one SLO row with the status `at risk` and one SLO in
  `SreReview.unmeasured_slos`
- **THEN** the tile "SLOs met" has the state "Warn", and the sentence of the section
  "Outages & reliability" says `1 of 2 SLOs are at risk (1 had no reading)`

### Requirement: The SLO table shows a row for an unmeasured SLO
The SLO table of the review page SHALL show one row for each SLO of
`SreReview.unmeasured_slos`, with `-` in each numeric column and the status "Not known" with the
dashed circle. The SLO tiles and the SLO table SHALL render when the review has unmeasured SLOs and
no row of `SreReview.slos`.

#### Scenario: An SLO with no series appears in the SLO table
- **WHEN** `render_review_page` renders a review with one SLO in `SreReview.unmeasured_slos` and no
  row in `SreReview.slos`
- **THEN** the SLO table has a row with that SLO name, `-` in each numeric column, and the status
  "Not known", and the tile "SLOs met" has the value `0 / 1` and the state "Not known"

### Requirement: A stored SLO review without the unmeasured field loads
A stored review whose SRE data has no `unmeasured_slos` field SHALL load with
`unmeasured_slos` equal to an empty list, and the SLO tile, the summary and the SLO table SHALL
render without an error.

#### Scenario: Old stored SRE data
- **WHEN** `devops roadmap review rebuild` loads a stored `data.json` whose `sre` object has no
  `unmeasured_slos` field
- **THEN** the review has `sre.unmeasured_slos` equal to `[]`, and the page renders with no error
