---
applies_to:
  - "tool:litellm"
sources:
  - "https://github.com/BerriAI/litellm"
  - "https://github.com/pydantic/fasta2a"
reviewed: "2026-12-08"
tags:
  - litellm
  - a2a
  - fasta2a
  - gateway
  - proxy
---

# LiteLLM A2A Gateway Limits & Guidance

The DevOps CLI routes agent and model traffic through the LiteLLM gateway. Live measurements in `litellm-a2a-lab` establish exact limits for version `1.112.3` with `fasta2a==2.1.1`.

## Measured Versions

All checks ran in `litellm-a2a-lab` against production-parity gateway configuration and OTel Collector `transform/key_data` filtering. Each LLM call used `$0` mock completions (`mock_response`). The config set `agent_access_default_deny: true`, `sse_keepalive_ping_interval_seconds: 30`, and `cancel_on_disconnect: true`.

| Component | Version or Image | Release Date | Role |
| :--- | :--- | :--- | :--- |
| LiteLLM Proxy | `ghcr.io/berriai/litellm:1.112.3@sha256:316c6ca078b508527a05db43293262aef49b13b1e018259c7628bfc9f5c25799` | `2026-12-07` | A2A gateway and chat-bridge proxy |
| `fasta2a` | `2.1.1` | `2026-10-05` | Upstream A2A worker framework |
| `a2a-sdk` | `1.4.0` | `2026-11-30` | A2A wire schema and Protobuf parser |
| `openai` | `3.66.0` | `2026-12-07` | OpenAI client (`a2a/<agent>` chat bridge) |
| Postgres | `ghcr.io/cloudnative-pg/postgresql:18.6` (`UTF8`) | - | Key, agent, and spend persistence |
| OTel Collector | `otel/opentelemetry-collector-contrib:0.166.0` | - | Trace filtering (`transform/key_data`) |

## Security, Policy, and Telemetry Checks

| Check | Result | Measured Behavior | Linked Issue |
| :--- | :--- | :--- | :--- |
| Default-deny key via `a2a/<agent>` | Pass | `agent_access_default_deny: true` blocks keys without `object_permission.agents` grants (`403`) on `/a2a/{agent}` and `/v1/chat/completions` (`model: a2a/<agent>`). It blocks `models`-only keys (`0` on `/v1/agents`) and cross-agent calls (`403`). | - |
| Caller header override | Partial Fail | Gateway overwrites caller `X-LiteLLM-User-Id` and `X-LiteLLM-Team-Id` headers and keeps `static_headers` immutable. Adding `Authorization` to `extra_headers` causes `resolve_a2a_hop_auth_header` to drop `litellm_params.api_key` and forward the caller credential upstream. | [BerriAI/litellm#49427](https://github.com/BerriAI/litellm/issues/49427) |
| `os.environ/` resolution in agent entry | Fail | Static config YAML agents expand `os.environ/` values at startup when `extra_headers` omits `Authorization`. DB-registered agents (`POST /v1/agents`) send literal `os.environ/<VAR>` strings upstream. | [dan-petty/devops-cli#9103](https://github.com/dan-petty/devops-cli/issues/9103), [BerriAI/litellm#57192](https://github.com/BerriAI/litellm/issues/57192) |
| Caller cost field impact on spend row | Pass | Gateway ignores caller `response_cost` and `cost_per_query` fields on JSON-RPC and `/v1/chat/completions` calls. `LiteLLM_SpendLogs` total spend stays `0` across `7` rows, and `/key/info` shows `0.0`. | - |
| Error marker propagation past `transform/key_data` | Fail | Gateway `403` and `502` spans keep error status and message in Tempo past `transform/key_data`. Streamed `TASK_STATE_FAILED` completions leave gateway spans at `STATUS_CODE_OK`, and version `1.112.3` omits `traceparent` upstream. LiteLLM now sends `traceparent` (BerriAI/litellm#57212, in release `1.115.0`). It also sets the span attribute `a2a.task.state: failed` (BerriAI/litellm#58345, not in `1.115.0`). The span status stays `STATUS_CODE_OK`. | [BerriAI/litellm#57194](https://github.com/BerriAI/litellm/issues/57194) |
| Key-metadata cap without agent entry | Pass | Keys setting `metadata` agent hints without an `object_permission.agents` entry receive `403` on `/a2a/{agent}` and `a2a/<agent>`. `GET /v1/model/info` returns zero `a2a/*` models for those keys. | - |

## Transport and Lifecycle Checks

These checks ran because the 7-day `implement` job grade (`<60`, `26/62 = 0.4194`) was below `90%`.

| Check | Result | Measured Behavior | Linked Issue |
| :--- | :--- | :--- | :--- |
| `30-min stream` (`/a2a/{id}/message/stream`) | Pass | The stream completed at `1830.15 s` across a `620 s` silent gap. Sixty SSE keepalive comments kept maximum wire silence at `30.0 s` with matching SHA-256 (`TASK_STATE_COMPLETED`). | - |
| `chat bridge past 1500 s` (`model: a2a/<agent>`) | Fail | Streaming aborts at `600.25 s` (`408 Timeout on reading data from socket`) because chat completions ignore `DEFAULT_A2A_AGENT_TIMEOUT` (`6000.0 s`). Non-streaming fails HTTP `500` on missing `configuration.acceptedOutputModes`. | [dan-petty/devops-cli#9100](https://github.com/dan-petty/devops-cli/issues/9100) |
| `GetTask` (`tasks/get` and `GetTask`) | Fail (stock `fasta2a`) / Pass (UTC `Z`) | Untouched `fasta2a==2.1.1` `InMemoryStorage` omits timezone offsets (`datetime.now().isoformat()`). LiteLLM (`a2a-sdk` Protobuf parser) fails HTTP `500`. With UTC `Z` timestamps, `200 OK` passes on `1.0` and `0.3`. | [dan-petty/devops-cli#9105](https://github.com/dan-petty/devops-cli/issues/9105) |
| `cancel` (`tasks/cancel`) | Pass | `tasks/cancel` returns `200 OK` and transitions the active upstream task to `canceled`. | - |
| `disconnect` (`cancel_on_disconnect: true`) | Fail | Closing the client SSE stream on `/a2a/{id}/message/stream` drops the client socket without calling `tasks/cancel` upstream. The upstream task stays in `working` state. | [dan-petty/devops-cli#9101](https://github.com/dan-petty/devops-cli/issues/9101), [BerriAI/litellm#56017](https://github.com/BerriAI/litellm/issues/56017) |
| `gateway restart` | Pass | Against `UTF8` Postgres, a restarted pod recovers keys, proxied cards (`200`), pre-restart `tasks/get` (`200`), and `message/send` (`200`). Non-`UTF8` (`SQL_ASCII`) databases crash startup in `litellm_proxy_extras`. | - |
| `forced 502` (upstream HTTP `502 Bad Gateway`) | Fail | `/v1/chat/completions` returns HTTP `502`, while `/a2a/{id}/message/send` turns upstream `502` into HTTP `500` (`JSON-RPC -32603`). `/a2a/{id}/message/stream` returns HTTP `200` SSE with `-32603`. | [dan-petty/devops-cli#9102](https://github.com/dan-petty/devops-cli/issues/9102) |

## Operational Rules for A2A Clients and Gateway Config

1. Route tasks longer than `600 s` through `/a2a/{agent_id}/message/stream`, never through `/v1/chat/completions` (`a2a/<agent>`).
2. Enable `sse_keepalive_ping_interval_seconds: 30` so silent gaps over `10 min` stay open without socket timeouts.
3. Omit `Authorization` from `extra_headers` so caller bearer keys never replace `litellm_params.api_key` on upstream hops.
4. Configure upstream secrets in `config.yaml` rather than `POST /v1/agents` when an agent uses `os.environ/` expansion.
5. Emit RFC 3339 UTC timestamps ending in `Z` from `fasta2a` storage classes so `a2a-sdk==1.4.0` Protobuf parsing passes.
6. Set `UTF8` encoding on the gateway Postgres database so `litellm_proxy_extras` migration checks decode names cleanly.
7. Run `devops telemetry profile --trace-id <trace-id>` and query Loki logs to verify zero leaked credentials after changes.
8. Expect HTTP 429 with `retry-after: 60` when a caller key is over its `rpm_limit`. LiteLLM `1.115.0` counts the embedding and chat calls of a key together and refuses a call before its router, so no `num_retries` applies. An agent run waits and sends the call again (`RateLimitWait`, #11247).
9. Set `default_api_key_rpm_limit` in the `litellm_params` of the embedding deployment to keep a part of the `rpm_limit` of each key for chat calls. A key with its own `model_rpm_limit` ignores the default.
