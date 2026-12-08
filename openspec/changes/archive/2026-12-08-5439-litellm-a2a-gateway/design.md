# Design

## Decisions
- Deploy `litellm-a2a-lab` under a `4` CPU and `8Gi` memory `ResourceQuota`, default-deny `NetworkPolicy` (intra-namespace, DNS UDP/TCP `53`, and `otel` Tempo `4317`/`4318` only), and a generated secret key that prints zero characters.
- Match homelab `llm` settings (`agent_access_default_deny: true`, `sse_keepalive_ping_interval_seconds: 30`, `cancel_on_disconnect: true`, `DEFAULT_A2A_AGENT_TIMEOUT`, `$0` `mock_response` chat model) and `otel` `transform/key_data` trace filtering.
- Copy pre-bundled Linux x86_64 Python `3.12` wheels into the agent and driver pods so zero internet egress is needed inside `litellm-a2a-lab`.
- Wait for every failed check to produce a filed issue or upstream comment URL before authoring `litellm.md`.

## Rejected alternatives
- Enabling external PyPI egress inside `litellm-a2a-lab` pods: rejected because `NetworkPolicy` must enforce default-deny egress without internet access.
- Running code-inspection-only verification: rejected because the 7-day `implement` job grade is `<60` (`< 90%`).
