## ADDED Requirements

### Requirement: A dropped unmanaged repository delivery logs its repository after a valid signature
When a validly signed delivery carries `repository.full_name` outside `service_manager.managed_repos`, the webhook route SHALL set the delivery log record field `repo` to that value, with the `event` and `delivery` fields, and keep HTTP 200 with `{"status": "unmanaged_repository"}` and no repository name in the body. It SHALL count the outcome `rejected` and MUST NOT log a repository name from an absent or invalid signature.

#### Scenario: Signed unmanaged repository event
- **WHEN** a validly signed `issues` delivery with id `unmanaged-1` carries `repository.full_name` `example-org/unmanaged` outside `service_manager.managed_repos`
- **THEN** the route answers HTTP 200 with `{"status": "unmanaged_repository"}` and no repository name in the body
- **AND** the delivery log record has `repo` equal to `example-org/unmanaged`, `event` equal to `issues` and `delivery` equal to `unmanaged-1`

#### Scenario: Absent or invalid signature
- **WHEN** a delivery of the same payload has no signature header or a signature of another secret
- **THEN** the route answers HTTP 401 with `missing signature` or `invalid signature`
- **AND** no delivery log record has `repo` equal to `example-org/unmanaged`

### Requirement: The Webhook route runbook finds unmanaged repositories in Loki
The subsection Webhook route of `docs/CLUSTER.md` SHALL document a LogQL query that parses the Service log records, filters the dropped delivery records with a non-empty `repo` field, and shows `repo`, `event` and `delivery` for the reader to compare with `service.repos`.

#### Scenario: A reader finds the dropped repositories
- **WHEN** a reader opens the subsection Webhook route of `docs/CLUSTER.md`
- **THEN** the subsection holds a LogQL query with `| json`, `outcome="rejected"` and a non-empty `repo` filter, and the query shows the `repo`, `event` and `delivery` fields
