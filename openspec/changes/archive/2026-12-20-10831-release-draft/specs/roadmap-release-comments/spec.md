## REMOVED Requirements

### Requirement: A missing tag of a new release is not yet
**Reason**: A release is public before its images, so the age of a release says nothing (#10831).
**Migration**: The failed `Release` run reports a missing image.

### Requirement: A missing tag of an older release and other read errors fail
**Reason**: One release with no image stopped the check of every other release (#10831).
**Migration**: Other registry errors still fail the row.

## ADDED Requirements

### Requirement: A release with no image is not live
The row `release_comments` SHALL treat an HTTP 404 for the `service` or the `runner` tag of a release as not live, with no failure, at any age of the release. The row SHALL skip that release in the round, SHALL continue with the older releases of the window, and SHALL read the release again in a later round. A skipped release SHALL get no `Live since` comment and SHALL stay not done in the ledger.

#### Scenario: A 404 on a release
- **WHEN** a round reads the `service` tag of a release and the registry answers HTTP 404
- **THEN** the round raises nothing and the release gets no `Live since` comment

#### Scenario: Newer release missing, older release live
- **WHEN** the registry answers HTTP 404 for the newest release and holds both digests of an older release that the cluster runs
- **THEN** the older release gets its `Live since` comment in the same round

#### Scenario: The images are pushed in a later round
- **WHEN** a later round finds both digests of the release and the cluster runs them
- **THEN** the release gets its `Live since` comment

### Requirement: Other registry read errors fail
The row SHALL fail with `RoadmapRunError` for each registry status other than HTTP 404.

#### Scenario: HTTP 500
- **WHEN** a round reads the `service` tag of a release and the registry answers HTTP 500
- **THEN** the row raises `RoadmapRunError` that names the release
