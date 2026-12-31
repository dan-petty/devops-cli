# Spec Delta

## ADDED Requirements

### Requirement: A value with no reading is not known
The review page SHALL show a number with no reading as `-` and its state as "Not known" with a dashed circle. A summary state SHALL be "OK" only when the page has each reading that can change it. A sentence SHALL name a value with no reading and SHALL NOT count it as 0. A source that answered with no row is a reading of 0. An SLO with too few events SHALL have no verdict.

#### Scenario: No burn rate and no CI run
- **WHEN** `render_review_page()` renders a review with no burn-rate reading and no CI run
- **THEN** the tile "Peak window burn rate" has the value `-` and the state "Not known", and the performance line of the executive summary has the state "Not known"

#### Scenario: An SLO with no event
- **WHEN** one of two SLOs has no event and the other SLO is met
- **THEN** the two tiles "SLOs met" have the state "Not known", and the summary says that 1 SLO had too few events

#### Scenario: A failure and a missing reading
- **WHEN** a container is throttled and the review has no CI run
- **THEN** the performance line has the state "Warn"

#### Scenario: A healthy state with a missing reading of the cluster
- **WHEN** each SLO is met and the OOM kills have no reading
- **THEN** the line "Outages & reliability" has the state "Not known" and names the OOM kills

#### Scenario: An intervention with no result
- **WHEN** one of two interventions is better and the other one has the verdict "too few"
- **THEN** the line "Evals & quality" has the state "Not known" and counts 1 intervention with no result

#### Scenario: A week with no reading of one metric
- **WHEN** the trend chart has 3 weeks and one metric has no reading in the second week
- **THEN** the line of this metric has a gap in the second week, and its last value is in the third week

#### Scenario: A source that answered with no row
- **WHEN** the query of the firing hours of the alerts gives no row
- **THEN** the tile "Distinct alerts fired" has the value 0 and the state "OK"

### Requirement: Colors of the chart series
A chart of the review page SHALL have at most 3 colored series and one neutral series. A series SHALL NOT have a status color. A chart with one series SHALL use the text color. An entity SHALL have the same color in each chart with 2 or more series.

#### Scenario: More than 3 failure classes
- **WHEN** the failures of a review have more than 3 classes
- **THEN** the failure chart shows the 3 largest classes and one neutral series "Other" with the sum of the rest

#### Scenario: One entity in two charts
- **WHEN** a review has the trend chart and the chart of the work by label
- **THEN** the closed issues have the same color in the two charts

## MODIFIED Requirements

### Requirement: Executive summary highlights and per-section summaries
The rendered Project Review HTML page SHALL present an Executive Summary containing bullet-point highlights covering major outages or reliability issues, project trending direction, performance changes, and evals/self-improvement changes, and SHALL render a 1–3 sentence summary paragraph under every visible section heading.

#### Scenario: Rendered report includes executive highlights, section summaries, and distinct label chart colors
- **WHEN** `render_review_page()` renders a `ReviewData` payload with SRE, CI/CD, work breakdown, metrics, and catalog sections.
- **THEN** The Executive Summary renders bullet-point highlights covering outages/reliability, project direction, performance, and evals/quality; every visible section renders a 1–3 sentence `.section-summary` paragraph; report tables omit `Source` columns; and `chart-work-by-label` assigns the color keys `cat1`, `cat2` and `cat3` to `Issues closed`, `Pull requests merged`, and `Issues opened`.
