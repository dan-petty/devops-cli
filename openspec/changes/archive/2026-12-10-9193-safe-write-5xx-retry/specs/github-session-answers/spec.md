## ADDED Requirements

### Requirement: Only a full last page is not stored
The GitHub session SHALL drop a stored page that links no next page only when it holds at least the `per_page` items of its URL, or 30 when the URL sets none. It SHALL keep a shorter page and send the next GET of its URL with `If-None-Match`.

#### Scenario: A short last page answers 304
- **WHEN** a listing of 3 items with `per_page=100` is read twice
- **THEN** the second read sends `If-None-Match` and returns the 3 stored items on the 304

#### Scenario: A full last page is read in full
- **WHEN** a listing of 2 items with `per_page=2` and no next link is read twice
- **THEN** the second read sends no `If-None-Match`
