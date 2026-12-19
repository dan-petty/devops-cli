# Spec Delta

## MODIFIED Requirements

### Requirement: A burst of writes or of own deliveries warns

`RoadmapServiceGitHubWritesHigh` SHALL fire above 600 `POST`, `PUT`, `PATCH` and `DELETE` REST requests of the Service in 1 hour. `RoadmapServiceSelfDeliveriesHigh` SHALL fire after 30 minutes above 4 `self` deliveries for each write of `roadmap-service` and the `roadmap-` Jobs, at 50 writes or more. It SHALL NOT be read as a loop guard: another bot's deliveries are not `self`. Both SHALL count the first value of a series that starts in the hour.

#### Scenario: 660 writes in an hour
- **WHEN** `promtool test rules` evaluates REST POST and PATCH requests of the Service that add up to 660 in an hour, beside GET, GraphQL and workstation requests
- **THEN** `RoadmapServiceGitHubWritesHigh` fires, and the summary gives 660

#### Scenario: 360 writes in an hour
- **WHEN** `promtool test rules` evaluates REST POST and PATCH requests of the Service that add up to 360 in an hour, beside GET, GraphQL and workstation requests
- **THEN** `RoadmapServiceGitHubWritesHigh` stays quiet

#### Scenario: 307 writes in an hour
- **WHEN** `promtool test rules` evaluates 307 REST writes of the Service in an hour
- **THEN** `RoadmapServiceGitHubWritesHigh` stays quiet

#### Scenario: 240 writes in an hour
- **WHEN** `promtool test rules` evaluates 240 REST writes of the Service in an hour
- **THEN** `RoadmapServiceGitHubWritesHigh` stays quiet

#### Scenario: Requests with no method label
- **WHEN** `promtool test rules` evaluates 660 REST requests of the Service in an hour, in a series with no `method` label
- **THEN** `RoadmapServiceGitHubWritesHigh` stays quiet

#### Scenario: The write methods of the rule
- **WHEN** `promtool test rules` evaluates `tests/fixtures/prometheus_rules/roadmap_service_activity_tests.yaml`
- **THEN** `RoadmapServiceGitHubWritesHigh` matches each method of `CONST_GH_MUTATION_HTTP_METHODS` and no other

#### Scenario: 180 deliveries of the Service's own writes
- **WHEN** `promtool test rules` evaluates 180 self deliveries in an hour with no write series
- **THEN** `RoadmapServiceSelfDeliveriesHigh` stays quiet

#### Scenario: A ratio of 1.2 at 250 writes an hour
- **WHEN** `promtool test rules` evaluates 300 self deliveries and 250 writes in an hour (ratio 1.2)
- **THEN** `RoadmapServiceSelfDeliveriesHigh` stays quiet

#### Scenario: A ratio of 5 fires after 30 minutes
- **WHEN** `promtool test rules` evaluates 300 self deliveries and 60 writes in an hour (ratio 5), quiet at 60 minutes
- **THEN** `RoadmapServiceSelfDeliveriesHigh` fires at 90 minutes, and the summary gives 5.0

#### Scenario: The writes of a roadmap Job count
- **WHEN** `promtool test rules` evaluates 300 self deliveries, 60 writes of `roadmap-service` and 60 writes of `roadmap-implement` in an hour (ratio 2.5)
- **THEN** `RoadmapServiceSelfDeliveriesHigh` stays quiet

#### Scenario: The write floor counts each roadmap Job
- **WHEN** `promtool test rules` evaluates 300 self deliveries, 30 writes of `roadmap-service` and 30 writes of `roadmap-fix-checks` in an hour (ratio 5)
- **THEN** `RoadmapServiceSelfDeliveriesHigh` fires at 90 minutes, and the summary gives 5.0

#### Scenario: A ratio above 4 with fewer than 50 writes
- **WHEN** `promtool test rules` evaluates 300 self deliveries and 30 writes in an hour (ratio 10)
- **THEN** `RoadmapServiceSelfDeliveriesHigh` stays quiet
