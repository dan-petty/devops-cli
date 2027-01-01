# Spec Delta

## ADDED Requirements

### Requirement: A review page table shows an issue number as a reference
The shared table cell formatter of the project review page SHALL render a numeric value in an `item` or `issue` column as `#<number>` with no thousands separator. It SHALL keep every other numeric column in its formatted number form.

#### Scenario: Numeric item cell
- **WHEN** a review page renders an `Improvements and their effect` table row whose `item` is `7001`
- **THEN** the item cell text is `#7001` and holds no comma

#### Scenario: Numeric issue cell
- **WHEN** a review page renders an `Improvements and their effect` table row for an invalid signal line whose `issue` is `7001`
- **THEN** the issue cell text is `#7001` and holds no comma

### Requirement: A review page table shows a list cell as text
The shared table cell formatter of the project review page SHALL render a list or tuple cell value as its items separated by a comma and a space. An empty list or tuple SHALL render `-`.

#### Scenario: Flags list cell
- **WHEN** a review page renders an `Improvements and their effect` table row whose `flags` is `['spike', 'release']`
- **THEN** the flags cell text is `spike, release` and holds no bracket or quote

#### Scenario: Empty flags list cell
- **WHEN** a review page renders an `Improvements and their effect` table row whose `flags` is empty
- **THEN** the flags cell text is `-`
