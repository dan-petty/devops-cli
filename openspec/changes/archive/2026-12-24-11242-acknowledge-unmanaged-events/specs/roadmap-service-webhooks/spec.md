## MODIFIED Requirements

### Requirement: Managed repository only
When a validly signed GitHub delivery carries `payload.repository`, the webhook route SHALL accept it only when `payload.repository.full_name` is in `service_manager.managed_repos`. For any other repository, the route SHALL answer HTTP 200 with `{"status": "unmanaged_repository"}`, SHALL count the outcome `rejected`, and MUST NOT start a worker round. GitHub keeps an answer that is not 2xx as a failed delivery, so a refusal would make the row `redeliver` ask for the same event again.

#### Scenario: Unmanaged repository event
- **WHEN** a validly signed delivery carries `repository.full_name` outside `service_manager.managed_repos`
- **THEN** the route answers HTTP 200 with `{"status": "unmanaged_repository"}`, counts the outcome `rejected`, and no consumer gets the event

#### Scenario: Unmanaged repository event with a wrong signature
- **WHEN** the same delivery has a signature of another secret
- **THEN** the route answers HTTP 401
