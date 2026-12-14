## ADDED Requirements

### Requirement: A failed delete of the points keeps the checkout of a removed repository
The cleanup of a removed repository SHALL raise the error of `delete_points_by_project` when the store fails the delete, and SHALL NOT remove the local checkout of that repository. The pass SHALL fail with that error. A later pass SHALL delete the points and then the checkout.

#### Scenario: The store fails the delete
- **WHEN** `delete_points_by_project` raises `QdrantClientError` during the cleanup of a repository that `service.repos` no longer lists
- **THEN** the cleanup raises that error, and the checkout folder `repos/<owner>/<name>` of that repository stays on disk

#### Scenario: A pass whose cleanup fails
- **WHEN** the pass runs while `service.repos` no longer lists `owner/gone`, the store holds points of `owner/gone`, and the delete of those points raises `QdrantClientError`
- **THEN** `run_ingest_pass` raises that error, and the checkout folder of `owner/gone` stays on disk
