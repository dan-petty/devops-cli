# Spec Delta

## ADDED Requirements

### Requirement: The end line of a stage Job names the installation window
The end line of a stage Job SHALL say that the request count is the requests of the whole installation in the last hour, of the hourly budget. It SHALL NOT say that the pod sent them.

#### Scenario: A Job ends with a busy window
- **WHEN** a stage Job ends and the hourly window of the installation holds 3558 requests of a budget of 4000
- **THEN** the end line reads `The installation sent 3558 GitHub requests in the last hour, of a budget of 4000.` and holds no word `pod` for the count
