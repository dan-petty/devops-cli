# coordination Delta

## ADDED Requirements

### Requirement: A long wait names the full window
When a request waited 10 seconds for a shared request window, `RequestWindows.admit` SHALL write one line at the level WARNING. The line SHALL name the full window that has room last as `<scope>/<granularity>`, the installation, the row of the request scope, the seconds that the request waited and the seconds until that window has room. One wait SHALL write at most one line.

#### Scenario: A full hourly window
- **WHEN** the hourly window of all requests is full, and a request of the row `redeliver` waits until it has room
- **THEN** the log holds one line, and it names the window `all/hour` and the row `redeliver`

#### Scenario: A short wait
- **WHEN** a request waits less than 10 seconds for a window
- **THEN** the log holds no line of the wait
