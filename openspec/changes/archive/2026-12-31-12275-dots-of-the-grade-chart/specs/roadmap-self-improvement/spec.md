# Spec Delta

## ADDED Requirements

### Requirement: An interval chart draws each point and its interval
An interval chart of the review page SHALL draw one point and one 95% interval for each row that has a result, in the row of its name. It SHALL draw no mark for a row with too few attempts, with a pending result or with no interval. The table view of the chart SHALL hold each row.

#### Scenario: Three graded jobs and one job with too few attempts
- **WHEN** a browser opens a review page with three graded jobs and one job with the verdict "too few"
- **THEN** each of the three jobs has its point and its interval inside the chart area, in the row with its name
- **AND** the chart has no row for the fourth job, and the table view holds four rows
