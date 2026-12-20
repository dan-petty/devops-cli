# gateway-dashboard-owner Specification

## Purpose
Give the dashboard of a Deployment that a Gateway API controller makes to the catalog service that renders its Gateway.

## Requirements

### Requirement: A Gateway counts as the workload that its controller makes
The catalog SHALL accept `catalog_service` when an Application of that service renders a `Gateway` with the namespace and name of the dashboard workload.

#### Scenario: A Gateway of the same name
- **WHEN** the service renders only a `Gateway` with the name of the dashboard workload
- **THEN** the dashboard joins that service

#### Scenario: A Gateway of another name
- **WHEN** the rendered `Gateway` has another name
- **THEN** the catalog refuses the dashboard
