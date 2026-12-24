# model-gateway-error Specification

## Purpose

The error that a model call or embedding call raises when the model gateway cannot serve it, and what its message names about the gateway reply.

## Requirements

### Requirement: An HTTP 429 names the request limit
When `ModelGatewayUnreachableError` wraps a cause with HTTP status 429, its message SHALL name the gateway, HTTP 429 and the request limit, and MUST NOT say that the gateway did not answer. A cause with another status or with no status SHALL keep the message that says the gateway did not answer, with the class and text of the cause.

#### Scenario: The gateway answers HTTP 429
- **WHEN** a fake gateway answers an embedding or model request with HTTP 429 and a body that names the request limit
- **THEN** the raised `ModelGatewayUnreachableError` message contains `429` and `request limit` and does not contain `did not answer`

#### Scenario: The gateway does not answer
- **WHEN** a model call fails with a connection error and no HTTP status
- **THEN** the raised `ModelGatewayUnreachableError` message names the gateway and says that it did not answer with the class of the cause
