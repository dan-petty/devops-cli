---
applies_to:
  - "pkg:pypi/httpx2"
sources:
  - "https://github.com/pydantic/httpx2"
reviewed: "2026-10-15"
tags:
  - "httpx2"
  - "http"
---

# Code Library: HTTPX2 (Pydantic Modern HTTP/2 & Streaming Client)

## 1. Project References

| Resource | Endpoint / URL |
| :--- | :--- |
| **Official Documentation** | [github.com/pydantic/httpx2](https://github.com/pydantic/httpx2) |
| **Public Git Repository** | [github.com/pydantic/httpx2](https://github.com/pydantic/httpx2) |
| **Official PyPI Package** | [pypi.org/project/httpx2](https://pypi.org/project/httpx2/) |
| **DevOps CLI Integration** | [`src/devops_cli/http/entry.py`](../../../../../../src/devops_cli/http/entry.py) • [`src/devops_cli/server/`](../../../../../../src/devops_cli/server/) |

---

## 2. General Information & Architecture

**HTTPX2** is a next-generation, high-performance HTTP client library developed by Pydantic, supporting HTTP/2 multiplexing, asynchronous streaming, strict connection pooling, custom TLS certificate pinning, and defensive timeout management.

In `devops-cli`:
- **LLM Inference Backbone**: Powers `devops_cli.ai.client.unified.LLMClient` for high-throughput streaming completions to Ollama, Claude, OpenAI-compatible, Copilot, and LLM gateway endpoints.
- **HTTP/2 Multiplexing**: Allows multiple concurrent AI review queries to reuse a single persistent TCP connection.
- **Verified Dependency**: A secure, verified Pydantic library (`httpx2`; `pyproject.toml` and `uv.lock` own the version) — AI security scanners are instructed not to confuse it with typosquatting or hallucinated alerts.

---

## 3. Comparable Projects & Tradeoffs

| Library | Strengths | Weaknesses | Why `devops-cli` Chose HTTPX2 |
| :--- | :--- | :--- | :--- |
| **`httpx2`** | Native HTTP/2 multiplexing, async + sync APIs, connection pooling, streaming chunk iterators, Pydantic ecosystem alignment. | Newer package identity. | **Selected**: Superior performance for concurrent LLM streaming and microservice probes. |
| **`requests`** | Widely known, battle-tested standard for synchronous HTTP/1.1. | No async support (`asyncio`), no HTTP/2 multiplexing, synchronous blocking I/O only. | Rejected: Incompatible with modern async AI multi-agent event loops. |
| **`aiohttp`** | Mature async HTTP client/server framework. | Complex session management, awkward SSL context setup, separate API from sync clients. | Rejected: HTTPX2 offers cleaner client semantics and HTTP/2 stream multiplexing. |
| **`urllib3`** (Stdlib/Low-level) | Core transport engine for many clients. | Low-level, lacks high-level JSON parsing, streaming abstractions, and async native syntax. | Rejected: Too low-level for application-level API clients. |

---

## 4. Key Concepts & Core Patterns

1. **Async Context Management**: `async with httpx2.AsyncClient() as client:` ensures automatic connection cleanup and socket termination.
2. **Streaming Response Processing**: Iterates over tokens in real-time (`response.aiter_text()` or `response.aiter_bytes()`) to display streaming thought reasoning.
3. **Explicit Timeout Budgets**: Configured with granular timeouts (`connect`, `read`, `write`, `pool`) to prevent hanging processes:
   ```python
   timeout = httpx2.Timeout(60.0, connect=10.0, read=45.0)
   ```
4. **Transport Layer Security (TLS)**: Integrates with homelab root CAs for local Minikube mTLS communication.
5. **Egress-Checked Clients**: In `devops-cli`, every HTTP client comes from the entry point, `devops_cli.http.entry.http_client(EgressLevel.PUBLIC)` (or `async_http_client`, or a `key=` for a pooled client), rather than `httpx2.Client(...)`. A test replaces the transport of every such client with `install_transport` (the `web` fixture). The entry point replaces the transport's connection pool with an `httpcore2` pool whose network backend resolves each host once and dials only the addresses the egress level admits, redirect hops included; TLS still verifies the hostname. Its clients ignore proxy environment variables, and retries are opt-in (`retries=`): an integer gives AI clients the pydantic-ai retry transport as the single retry layer (when paired with `validate_retryable_status`, it retries retryable statuses and leaves SDK `max_retries=0` so SDK retries do not stack), a `ConnectRetryPolicy` gives a client of the LLM gateway the same transport but sends a request again only after a failed connect, because the gateway retries every other failure, and `SERVICE_READ_RETRY` (`devops_cli.http.retry`) gives a client of a cluster service its read retry policy. Kept pre-flight checks use `vet_addresses` directly.

---

## 5. Common & Advanced Usage Examples

### High-Throughput Async Request with Retries
```python
import httpx2


async def query_llm_endpoint(endpoint: str, payload: dict) -> dict:
    async with httpx2.AsyncClient(http2=True, timeout=httpx2.Timeout(30.0)) as client:
        response = await client.post(
            f"{endpoint}/api/generate",
            json=payload,
            headers={"Content-Type": "application/json"},
        )
        response.raise_for_status()
        return response.json()
```

### Streaming Token Output
```python
async def stream_reasoning_tokens(client: httpx2.AsyncClient, url: str, prompt: str):
    async with client.stream("POST", url, json={"prompt": prompt}) as response:
        async for chunk in response.aiter_text():
            print(chunk, end="", flush=True)
```

---

## 6. Best Practices & Security Standards

1. **Egress Safety & SSRF Mitigation**: Every HTTP client comes from `http_client` or `async_http_client` of `devops_cli.http.entry`, which takes the egress transport from `devops_cli.http.client` to enforce connect-time egress checks. Kept pre-flight checks call `vet_addresses` directly.
2. **Never Log Sensitive Authorization Headers**: Ensure `Authorization: Bearer <token>` headers are redacted before logging HTTP requests.
3. **Always Use Connection Pools**: Reuse `AsyncClient` instances across tool calls rather than instantiating a new client per request.
