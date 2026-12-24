# roadmap-sweep Delta

## ADDED Requirements

### Requirement: The near-cap skip reads both hourly windows
`devops roadmap sweep` SHALL skip a low-priority row when less than 15% of the hourly window of all requests is free, or less than 15% of the hourly window of the requests that make content. `RequestWindows.remaining_ratio` SHALL give the smaller one of the two free parts, from 0 to 1.

#### Scenario: A full window of the content requests
- **WHEN** the hourly window of the content requests is full, and the hourly window of all requests has room
- **THEN** `remaining_ratio` gives 0, and the sweep skips the row `redeliver`
