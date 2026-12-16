# Spec Delta

## MODIFIED Requirements

### Requirement: A burst of writes or of own deliveries warns

`RoadmapServiceGitHubWritesHigh` SHALL fire above 300 REST writes of the Service in 1 hour: methods `POST`, `PUT`, `PATCH` and `DELETE`, each write method of the request classifier, and not a series with no `method` label. `RoadmapServiceSelfDeliveriesHigh` SHALL fire after 30 minutes when the ratio of `self` deliveries to those writes in the last hour is above 4 and the Service made at least 50 writes. Both SHALL count the first value of a series that starts in the hour.

#### Scenario: 360 writes in an hour
- **WHEN** `promtool test rules` evaluates REST POST and PATCH requests of the Service that add up to 360 in an hour, beside GET, GraphQL and workstation requests
- **THEN** `RoadmapServiceGitHubWritesHigh` fires, and the summary gives 360

#### Scenario: 240 writes in an hour
- **WHEN** `promtool test rules` evaluates 240 REST writes of the Service in an hour
- **THEN** `RoadmapServiceGitHubWritesHigh` stays quiet

#### Scenario: Requests with no method label
- **WHEN** `promtool test rules` evaluates 360 REST requests of the Service in an hour, in a series with no `method` label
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

#### Scenario: A ratio above 4 with fewer than 50 writes
- **WHEN** `promtool test rules` evaluates 300 self deliveries and 30 writes in an hour (ratio 10)
- **THEN** `RoadmapServiceSelfDeliveriesHigh` stays quiet
