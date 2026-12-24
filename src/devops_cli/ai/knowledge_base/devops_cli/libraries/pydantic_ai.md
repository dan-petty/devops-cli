---
applies_to:
  - "pkg:pypi/pydantic-ai"
sources:
  - "https://ai.pydantic.dev/"
  - "https://github.com/pydantic/pydantic-ai"
reviewed: "2026-11-20"
tags:
  - "pydantic-ai"
  - "ai"
  - "agents"
---

# Code Library: PydanticAI (Type-Safe Multi-Agent Framework)

## 1. Project References

| Resource | Endpoint / URL |
| :--- | :--- |
| **Official Documentation** | [ai.pydantic.dev](https://ai.pydantic.dev/) |
| **Public Git Repository** | [github.com/pydantic/pydantic-ai](https://github.com/pydantic/pydantic-ai) |
| **Official PyPI Package** | [pypi.org/project/pydantic-ai](https://pypi.org/project/pydantic-ai/) |
| **Decision Models Reference** | [decision_models.md](decision_models.md) (System One / TypeSafe Jev question and threshold rules) |
| **DevOps CLI Integration** | [`src/devops_cli/ai/agents/`](../../../../../../src/devops_cli/ai/agents/) • [`src/devops_cli/ai/review/`](../../../../../../src/devops_cli/ai/review/) |

---

## 2. General Information & Architecture

**PydanticAI** is a typed agent framework built by the Pydantic team designed for production-grade software engineering, deterministic tool execution, and typed agent workflows. It combines Pydantic's data validation with LLM orchestration, model-agnostic provider abstractions, dependency injection, and native Model Context Protocol (MCP) tool integration.

In `devops-cli`:
- **Chat Personas**: Interactive assistant personas (`devsecops`, `architect`, `auditor`, `qa`, `pm`) operate via `Agent` instances built by `build_agent`.
- **Dynamic Toolsets**: `FunctionToolset` dynamically exposes local filesystem scanners, AST analyzers, and remote Kubernetes controllers to agent stages.
- **Usage & Budget Tracking**: `AgentUsage` tracks token consumption across agent pipelines with strict maximum turn budgets.

---

## 3. Comparable Projects & Tradeoffs

| Framework | Strengths | Weaknesses | Why `devops-cli` Chose PydanticAI |
| :--- | :--- | :--- | :--- |
| **`pydantic-ai`** | 100% Pydantic v2 type safety, structured outputs, zero prompt boilerplate, native MCP client support, lightweight async lifecycle. | Newer framework compared to LangChain. | **Selected**: Cleanest software engineering design, zero legacy prompt templating hacks, perfect alignment with Pydantic codebase. |
| **`langchain` / `langgraph`** | Enormous ecosystem of integrations. | Heavyweight, complex abstract class chains, fragile token routing, frequent breaking API deprecations. | Rejected: Bloated dependencies and complex monkey-patching patterns. |
| **`crewai`** | High-level role-playing multi-agent abstractions. | Opinionated loop abstractions, relies heavily on LangChain internals, difficult to type-check strictly. | Rejected: Lacks pure functional toolset isolation and strict Mypy compatibility. |
| **`autogen`** (Microsoft) | Conversational multi-agent framework. | High LLM chatter/token consumption, hard to constrain to strict deterministic pipelines. | Rejected: Harder to enforce strict zero-drift verification gates. |

---

## 4. Key Concepts & Core Patterns

1. **`Agent`**: Core agent class from `pydantic_ai` coordinating LLM inference, system instructions and tool execution.
2. **`MCPToolset`** (`pydantic_ai.mcp`): Pydantic AI's own client for a Model Context Protocol server. devops-cli wires no outbound MCP client today. The class takes the server (a URL, a script path or a FastMCP server) as its first argument:
   ```python
   from pydantic_ai import Agent
   from pydantic_ai.mcp import MCPToolset

   async with MCPToolset("http://localhost:8000/sse") as mcp:
       agent = Agent("test", toolsets=[mcp])
       result = await agent.run("Audit Kubernetes security policies")
   ```
3. **`AgentTool`**: Strongly typed tool definitions with runtime parameter schema validation and path traversal safety checks.
4. **Retries in the message history**: A retry that answers a tool call is the `ToolReturnPart` of that call with `outcome='retried'`. A retry that answers no call, such as a text reply that breaks the output schema, is a `RetryFeedbackPart`. Find both with `is_retry(part)` from `pydantic_ai.messages`. pydantic-ai 2.60 and later build no part of the deprecated kind `retry-prompt`, so a class check on that part finds nothing. A test gets the parts from a recorded run with `refused_call`, `refused_output` and `refused_text` of `tests/support/model_script.py`.
5. **Output token limit**: When the output token limit cuts a reply that holds no output, pydantic-ai raises `OutputTokenLimitExceeded`, a kind of `UnexpectedModelBehavior`, and by default sends no retry. It also raises it, with a `ValidationError` as its cause, when the limit cuts JSON text of `NativeOutput` or `PromptedOutput`. The capability `CutReplyRetry` sends the request a second time (#10902). It raises `RetryModelRequest` in its after hook, and it keeps a reply that holds a complete answer. Do not use `RetryOnModelErrors` for this: it judges no streamed reply, and it turns off the retries of the SDK. When the limit cuts that reply too, `run_structured_output` maps the error to `OutputTokenLimitError` with the limit and the output tokens of the last reply, before it reads the cause, and the failure class is `output_cap`, not `provider` (#10865).
6. **Structured replies**: `LLMClient.chat_structured(system, prompt, schema)` delegates to one `build_agent` run with `retries={'output': max_retries}` and returns a validated Pydantic model. It picks `NativeOutput(schema)` when the resolved model profile reports `supports_json_schema_output` and provider is not `copilot`, so `pydantic-ai` sends the provider's native schema constraint (`response_format` or `output_config.format`) and returns pydantic validation errors as `RetryFeedbackPart` output retries. Where the profile disables native structured output or the provider is `copilot`, it selects `PromptedOutput(schema)` and lets `pydantic-ai` prompt the schema instead of sending a native constraint. A schema is a subclass of `StructuredReply` (`ai/client/structured.py`), the one base of each reply model and of each model nested in a reply. Its `model_config` sets `json_schema_mode_override="serialization"` and `json_schema_serialization_defaults_required=True`. Pydantic then lists each field that has a default in the `required` list of the schema. A model that answers `{}` then fails the constraint. Validation still fills a missing key with its default. A nested model needs the base too, because Pydantic applies the config only to the model that sets it. An agent call that sends a reply model with `output_type=` wraps it in `structured_output_type`, which refuses a plain `BaseModel`, and a `create_model(...)` call names `__base__=StructuredReply`. A test fails on a call in `src` that skips either.

---

## 5. Common & Advanced Usage Examples

### Instantiating a Multi-Tool Review Agent
```python
from pydantic_ai import Agent
from devops_cli.ai.agents.tools import AgentTool, FunctionToolset


async def analyze_dependencies(ctx, package_name: str) -> str:
    """Audit installed package for known vulnerabilities."""
    return f"Package {package_name} verified clean (0 CVEs)."


toolset = FunctionToolset()
toolset.add_tool(
    AgentTool(
        name="analyze_dependencies",
        description="Audit package vulnerabilities",
        func=analyze_dependencies,
        parameters={"package_name": {"type": "string"}},
    )
)

agent = Agent(
    "test",
    system_prompt="You are a principal software architect evaluating system modularity.",
    toolsets=[toolset],
)
```

### MCP Client Sampling & Custom TLS Configuration
```python
import httpx2
from pydantic_ai import Agent
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.models import Model


async def review_ingress(sampling_model: Model) -> None:
    # Custom HTTP client with homelab TLS certificates
    http_client = httpx2.AsyncClient(timeout=httpx2.Timeout(15.0))

    # `sampling_model` lets the connected MCP server request completions
    async with MCPToolset(
        "http://localhost:8000/sse",
        http_client=http_client,
        sampling_model=sampling_model,
    ) as mcp:
        agent = Agent("test", toolsets=[mcp])
        result = await agent.run("Review Kubernetes ingress security")
```

---

## 6. Best Practices & Security Standards

1. **Path Traversal Guards**: Always sanitize file paths passed as agent tool arguments using `_check_path_traversal()` to prevent directory escapes.
2. **Bounded Max Turns**: Always configure `max_turns` (default 5–10) to prevent runaway LLM agent execution loops.
3. **Pure Markdown Prompt Tasks**: Load system prompts exclusively from `.md` files under `src/devops_cli/ai/tasks/` via `load_task_prompt()`. Never write multi-line inline prompt strings.
