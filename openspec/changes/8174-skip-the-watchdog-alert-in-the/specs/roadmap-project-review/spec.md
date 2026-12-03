## ADDED Requirements

### Requirement: The SRE review leaves the Watchdog alert out of the incident timeline
The SRE review SHALL leave a firing series whose `alertname` is `Watchdog` out of the incident timeline and out of the incident triggers.

#### Scenario: A firing Watchdog series and one other firing alert
- **WHEN** a test calls `_evaluate_alert_series` with a series set that holds a firing `alertname="Watchdog"` series and one other firing alert
- **THEN** the returned timeline holds one alert entry, for the other alert, and no entry names `Watchdog`

### Requirement: The SRE review keeps each firing alert that is not the Watchdog
The SRE review SHALL list each firing alert whose `alertname` is not `Watchdog` in the incident timeline, at each severity.

#### Scenario: A warning alert that is not the Watchdog
- **WHEN** a test calls `_evaluate_alert_series` with one firing series whose `alertname` is `HighLatency` and whose `severity` is `warning`
- **THEN** the returned timeline holds the entry `ALERTS firing: HighLatency (severity=warning)`

### Requirement: A critical alert raises an incident trigger at its threshold
The SRE review SHALL raise an incident trigger for an alert whose `severity` is `critical`, or whose `alertname` is `NodeNotReady`, when it fires at or longer than the critical threshold of the review settings.

#### Scenario: A critical alert over the threshold
- **WHEN** a test calls `_evaluate_alert_series` with a critical series that fires for 10 min and the critical threshold of 5 min
- **THEN** the returned trigger list holds one item that names `APIDown`

### Requirement: The firing series-hours leave out the Watchdog alert
The shipped fact `prometheus.alerts_firing_hours` SHALL give the firing series-hours of each alert whose `alertname` is not `Watchdog`.

#### Scenario: A firing Watchdog series and a firing HighLatency series
- **WHEN** promtool evaluates the query of the shipped fact prometheus.alerts_firing_hours, filled for a window of 1 hour, over fixture `ALERTS` series of a firing `Watchdog` alert and a firing `HighLatency` alert
- **THEN** the answer holds one series, for `HighLatency`
