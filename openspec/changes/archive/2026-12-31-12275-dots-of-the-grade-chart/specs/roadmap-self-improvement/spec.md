# Spec Delta

## ADDED Requirements

### Requirement: An interval chart draws each point and its interval
An interval chart of the review page SHALL draw one point and one 95% interval for each row that has a result, in the row of its name. The interval SHALL be of the value at the point. It SHALL draw no mark for a row with too few attempts or with no interval, also for a row of the previous window. The table view SHALL list such a row too, up to its row limit. The tooltip SHALL be of the row under the pointer.

#### Scenario: Three graded jobs and one job with too few attempts
- **WHEN** a browser opens a review page with three graded jobs and one job with the verdict "too few"
- **THEN** each of the three jobs has its point and its interval inside the chart area, in the row with its name
- **AND** the chart has no row for the fourth job, and the table view holds four rows

#### Scenario: A job had too few attempts in the previous window
- **WHEN** the page has the grades of the previous window, and one of its jobs has the verdict "too few"
- **THEN** the chart has no row for this job of the previous window

#### Scenario: Two jobs have the same ratio
- **WHEN** two jobs have the ratio 100%, and the pointer is on the point of the second one
- **THEN** the tooltip names the second job, with its ratio and its interval
