## MODIFIED Requirements

### Requirement: Local savings by backend show each in-cluster service
Local savings by backend server: USD per hour SHALL show one series for each Kubernetes service of an in-cluster Ollama, with the legend `{{backend}}`. The query SHALL join the tokens on `model_id` to the service name in the `api_base` of `litellm_deployment_total_requests_total`, and a deployment with no `api_base` SHALL take the name of its `model_id`. No series SHALL name only the gateway.

#### Scenario: Two groups on one service and an embedding deployment
- **WHEN** promtool evaluates the panel over fixture series in which `ollama-48gib-fast` runs $1 an hour, two groups on `ollama-64gib-standard` run $0.50 and $0.25 an hour, two embedding deployments (`ollama-24gib-embed-gpu0` and `ollama-24gib-embed-gpu1`) with no `api_base` share `qwen3-embedding:0.6b` at $0.125 an hour each, and the deployment counter also has series with no `api_base` and with no `model_id`
- **THEN** the panel gives `ollama-48gib-fast` $1, `ollama-64gib-standard` $0.75, `ollama-24gib-embed-gpu0` $0.125, and `ollama-24gib-embed-gpu1` $0.125 for the hour
