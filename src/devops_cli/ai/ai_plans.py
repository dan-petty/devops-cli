"""Dry-run request plan builders for AI model and gateway commands.

A dry run makes zero external requests and returns the ordered PlannedRequest items.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from devops_cli.ai.benchmark.model_spec import configured_provider, parse_model_spec
from devops_cli.ai.endpoints import resolve_ai_plan_base
from devops_cli.ai.rag.identifiers import find_code_identifier
from devops_cli.config.constants import (
    CONST_AI_GATEWAY_PROVIDER,
    CONST_RAG_IDENTIFIER_RRF_WEIGHT,
    CONST_RAG_LABEL_PAYLOAD_FIELDS,
    CONST_RAG_MAX_TOP_K,
    CONST_RAG_PREFETCH_LIMIT,
    CONST_RAG_RESULT_PAYLOAD_FIELDS,
    CONST_RAG_RRF_K,
    CONST_RAG_RRF_TIE_MARGIN,
    CONST_RAG_TEXT_INDEX_FIELD,
)
from devops_cli.config.defaults import (
    DEFAULT_AI_GATEWAY_SERVICE,
    DEFAULT_AI_PREWARM_KEEP_ALIVE,
    DEFAULT_AI_TEST_PROMPT,
    DEFAULT_LLM_NAMESPACE,
)
from devops_cli.config.settings import AIConfig, load_settings
from devops_cli.dry_run.requests import PlannedRequest


def plan_ai_agents(repo: Path | str = Path("."), template: bool = False) -> list[PlannedRequest]:
    """Plan agent instruction file generation requests."""
    if template:
        return []
    target = _get_llm_chat_target()

    return [
        PlannedRequest(
            method="POST",
            target=target,
            stdin='{"messages": [{"role": "system", "content": "<agent-instruction-prompt>"}]}',
        )
    ]


def _benchmark_targets(models: Sequence[str], servers: Sequence[str]) -> list[tuple[str, str]]:
    """The server and the model of each run of a benchmark: a plain model runs on each server, and
    a `model@endpoint` entry only on its endpoint."""
    targets: list[tuple[str, str]] = []
    for entry in models:
        model, endpoint = parse_model_spec(entry)
        targets.extend((server, model) for server in ([endpoint] if endpoint else servers))
    return targets


def _embedding_path(ai: AIConfig, provider: str, server: str) -> str:
    """The path that the embedding benchmark posts to on a server: the API of the configured
    server with that origin, else the API of the provider."""
    if (configured_provider(ai, server) or provider) in (
        "openai",
        "copilot",
        CONST_AI_GATEWAY_PROVIDER,
    ):
        return "/embeddings" if server.endswith("/v1") else "/v1/embeddings"
    return "/api/embed"


def plan_ai_benchmark(
    models: Sequence[str] | None = None,
    servers: Sequence[str] | None = None,
    benchmark_type: str = "tasks",
    provider: str | None = None,
) -> list[PlannedRequest]:
    """Plan AI model benchmark execution requests."""
    ai = load_settings().ai
    resolved_provider = (provider or ai.provider or "ollama").strip().lower()
    target_models = list(models) if models else [ai.model]
    is_embedding = benchmark_type.strip().lower() in ("embedding", "embed")
    if is_embedding and resolved_provider == CONST_AI_GATEWAY_PROVIDER:
        default_servers = [ai.gateway_url or "<ai.gateway_url>"]
    else:
        default_servers = ai.get_ollama_urls or ["<ai.ollama_urls>"]

    requests: list[PlannedRequest] = []
    for entry, model in _benchmark_targets(target_models, servers or default_servers):
        server = entry.rstrip("/")
        path = _embedding_path(ai, resolved_provider, server) if is_embedding else "/api/chat"
        field = "input" if is_embedding else "prompt"
        requests.append(
            PlannedRequest(
                method="POST",
                target=f"{server}{path}",
                stdin=f'{{"model": "{model}", "{field}": "<benchmark-evaluation-input>"}}',
            )
        )
    return requests


def plan_ai_chat(
    persona: str = "architect",
    model: str | None = None,
) -> list[PlannedRequest]:
    """Plan interactive chat completion request."""
    settings = load_settings()
    chosen_model = model or settings.ai.model
    target = _get_llm_chat_target()

    return [
        PlannedRequest(
            method="POST",
            target=target,
            stdin=f'{{"model": "{chosen_model}", "persona": "{persona}", "messages": "<chat-turn>"}}',
        )
    ]


def plan_ai_gateway_connect(
    context: str | None = None,
    namespace: str = DEFAULT_LLM_NAMESPACE,
    service: str = DEFAULT_AI_GATEWAY_SERVICE,
) -> list[PlannedRequest]:
    """Plan discovering LLM gateway NodePort and probing its health."""
    from devops_cli.config.commands import build_kubectl_cmd

    k8s_argv = tuple(
        build_kubectl_cmd(
            ["get", "service", service, "-n", namespace, "-o", "json"],
            context=context,
        )
    )
    return [
        PlannedRequest(
            method="kubectl",
            target=f"services/{namespace}/{service}",
            argv=k8s_argv,
        ),
        PlannedRequest(
            method="GET",
            target="http://<node-ip>:<node-port>/health/liveliness",
        ),
        PlannedRequest(
            method="GET",
            target="http://<node-ip>:<node-port>/model/info",
        ),
    ]


def plan_ai_gateway_load(window: str = "1h") -> list[PlannedRequest]:
    """Plan Prometheus query for gateway pool load metrics."""
    settings = load_settings()
    prom_url = (settings.prometheus.url or "http://prometheus.monitoring:9090").rstrip("/")
    return [
        PlannedRequest(
            method="GET",
            target=f"{prom_url}/api/v1/query",
            stdin=f"query=litellm_deployment_total_requests_total&window={window}",
        )
    ]


def plan_ai_gateway_probe_backend(
    backend: str,
    backend_url: str | None = None,
) -> list[PlannedRequest]:
    """Plan direct probe request to inference backend."""
    target = (backend_url or f"http://{backend}.local").rstrip("/") + "/health"
    return [
        PlannedRequest(
            method="GET",
            target=target,
        )
    ]


def _resolve_gateway_base(gateway_url: str | None) -> str:
    settings = load_settings()
    raw = gateway_url or settings.ai.gateway_url
    if not raw:
        return "<ai.gateway_url>"
    return raw.rstrip("/").removesuffix("/v1").rstrip("/")


def parse_keep_alive(raw: str | int) -> str | int:
    """Return numeric keep_alive as int so Ollama payloads send integers unquoted."""
    if not isinstance(raw, str):
        return raw
    try:
        return int(raw.strip())
    except ValueError:
        return raw


def _rag_collection_name() -> str:
    from devops_cli.ai.rag.indexer import rag_collection_name

    return rag_collection_name()


def plan_ai_gateway_model_info(gateway_url: str | None = None) -> list[PlannedRequest]:
    """Plan model info query to LLM gateway."""
    base = _resolve_gateway_base(gateway_url)
    return [
        PlannedRequest(
            method="GET",
            target=f"{base}/model/info",
        )
    ]


def plan_ai_gateway_status(gateway_url: str | None = None) -> list[PlannedRequest]:
    """Plan health status probe to LLM gateway."""
    base = _resolve_gateway_base(gateway_url)
    return [
        PlannedRequest(
            method="GET",
            target=f"{base}/health",
        )
    ]


def plan_ai_gateway_tune(
    model: str = "devops-default",
    gateway_url: str | None = None,
) -> list[PlannedRequest]:
    """Plan gateway hardware capacity and latency sweep requests."""
    base = _resolve_gateway_base(gateway_url)
    return [
        PlannedRequest(
            method="POST",
            target=f"{base}/chat/completions",
            repeat=f"concurrency sweep for model group '{model}'",
        )
    ]


def plan_ai_models() -> list[PlannedRequest]:
    """Plan listing available models from configured AI provider."""
    provider, base = resolve_ai_plan_base()
    target = f"{base}/api/tags" if provider == "ollama" else f"{base}/models"

    return [
        PlannedRequest(
            method="GET",
            target=target,
        )
    ]


def plan_ai_prewarm(
    model: str | None = None,
    keep_alive: str | int = DEFAULT_AI_PREWARM_KEEP_ALIVE,
    urls: Sequence[str] | None = None,
) -> list[PlannedRequest]:
    """Plan prewarming or evicting models across target Ollama servers."""
    settings = load_settings()
    target_model = model or settings.ai.model
    target_servers = list(urls) if urls else (settings.ai.get_ollama_urls or ["<ai.ollama_urls>"])
    payload = json.dumps({"model": target_model, "keep_alive": parse_keep_alive(keep_alive)})
    return [
        PlannedRequest(
            method="POST",
            target=f"{s.rstrip('/')}/api/generate",
            stdin=payload,
        )
        for s in target_servers
    ]


def plan_ai_prompt_eval(
    producer: str = "devsecops",
    dataset: Path | str | None = None,
) -> list[PlannedRequest]:
    """Plan review verdict evaluation and run recording requests."""
    settings = load_settings()
    requests: list[PlannedRequest] = []
    if settings.valkey.url:
        requests.append(
            PlannedRequest(
                method="valkey",
                target=f"SET devops:ai:run:prompt-eval:{producer}",
            )
        )
    return requests


def plan_ai_chat_eval(
    corpus: Path | str | None = None,
    model: str | None = None,
) -> list[PlannedRequest]:
    """Plan dual-arm fixed-corpus chat evaluation requests."""
    from devops_cli.ai.personas.chat_eval import load_chat_eval_corpus

    manifest = load_chat_eval_corpus(Path(corpus) if corpus is not None else None)
    target = _get_llm_chat_target()
    requests = [
        PlannedRequest(
            method="POST",
            target=target,
            stdin=json.dumps({"item": item.id, "arm": arm, **({"model": model} if model else {})}),
        )
        for item in manifest.items
        for arm in ("generic", "lens")
    ]
    return requests


def plan_ai_test(
    prompt: str = DEFAULT_AI_TEST_PROMPT,
    url: str | None = None,
) -> list[PlannedRequest]:
    """Plan sending a test prompt to verify AI provider connectivity."""
    target = f"{url.rstrip('/')}/api/chat" if url else _get_llm_chat_target()

    return [
        PlannedRequest(
            method="POST",
            target=target,
            stdin=f'{{"prompt": "{prompt}"}}',
        )
    ]


def _get_llm_chat_target() -> str:
    provider, base = resolve_ai_plan_base()
    if provider == "ollama":
        return f"{base}/api/chat"
    if provider == "claude":
        return f"{base}/v1/messages"
    return f"{base}/chat/completions"


def _get_llm_embedding_target() -> str:
    provider, base = resolve_ai_plan_base()
    if provider == "ollama":
        return f"{base}/api/embeddings"
    return f"{base}/embeddings"


def _get_qdrant_target(path: str) -> str:
    settings = load_settings()
    base = (settings.qdrant.url or "<qdrant.url>").rstrip("/")
    return f"{base}{path}"


def plan_ai_analyze_path(target: Path | str = ".") -> list[PlannedRequest]:
    """Plan codebase path analysis requests."""
    target_str = str(target)
    return [
        PlannedRequest(
            method="POST",
            target=_get_llm_embedding_target(),
            stdin=f'{{"input": "<file-content-batch>", "path": "{target_str}"}}',
        )
    ]


def plan_ai_analyze_branch(branch: str | None = None) -> list[PlannedRequest]:
    """Plan git branch change analysis requests."""
    ref = branch or "<current-branch>"
    return [
        PlannedRequest(
            method="POST",
            target=_get_llm_embedding_target(),
            stdin=f'{{"input": "<diff-content-batch>", "branch": "{ref}"}}',
        )
    ]


def plan_ai_analyze_pr(pr_number: int | str = 0) -> list[PlannedRequest]:
    """Plan pull request change analysis requests."""
    return [
        PlannedRequest(
            method="POST",
            target=_get_llm_embedding_target(),
            stdin=f'{{"input": "<pr-diff-content-batch>", "pr": "{pr_number}"}}',
        )
    ]


def plan_ai_rag_clear(
    force: bool = False,
    **kwargs: Any,
) -> list[PlannedRequest]:
    """Plan the deletion request of the Qdrant RAG collection."""
    return [
        PlannedRequest(
            method="DELETE",
            target=_get_qdrant_target(f"/collections/{_rag_collection_name()}"),
        )
    ]


def plan_ai_rag_drift(
    path: Path | str = ".",
    auto_sync: bool = False,
    fail_on_drift: bool = False,
    **kwargs: Any,
) -> list[PlannedRequest]:
    """Plan RAG drift detection requests comparing Qdrant vectors with local files."""
    return [
        PlannedRequest(
            method="POST",
            target=_get_qdrant_target(f"/collections/{_rag_collection_name()}/points/scroll"),
            stdin='{"limit": 100, "with_payload": true}',
        )
    ]


def plan_ai_rag_ingest(
    repo: Sequence[str] | None = None,
    **kwargs: Any,
) -> list[PlannedRequest]:
    """Plan managed repository RAG ingestion requests."""
    settings = load_settings()
    col = _rag_collection_name()
    target_repos = list(repo) if repo else list(settings.service.repos or ["<owner>/<repo>"])
    requests: list[PlannedRequest] = []
    for item in target_repos:
        project = {"must": [{"key": "project_name", "match": {"value": item}}]}
        requests.extend(
            [
                PlannedRequest(
                    method="GET",
                    target=f"https://api.github.com/repos/{item}",
                ),
                PlannedRequest(
                    method="GIT",
                    target=f"git ls-remote --symref https://github.com/{item}.git HEAD",
                ),
                PlannedRequest(
                    method="POST",
                    target=_get_qdrant_target(f"/collections/{col}/points/count"),
                    stdin=json.dumps({"filter": project}),
                ),
                # The first pass after a new class rule labels the stored points (#9698).
                PlannedRequest(
                    method="POST",
                    target=_get_qdrant_target(f"/collections/{col}/points/scroll"),
                    stdin=json.dumps(
                        {"filter": project, "with_payload": list(CONST_RAG_LABEL_PAYLOAD_FIELDS)}
                    ),
                ),
                PlannedRequest(
                    method="POST",
                    target=_get_qdrant_target(f"/collections/{col}/points/payload"),
                    stdin=json.dumps(
                        {
                            "payload": {"doc_class": "<class of the section>"},
                            "filter": "<batch of the points with another class>",
                        }
                    ),
                ),
                PlannedRequest(
                    method="PUT",
                    target=_get_qdrant_target(f"/collections/{col}/points"),
                    stdin='{"points": "<vector-points-batch>"}',
                ),
            ]
        )
    return requests


def plan_ai_rag_index(
    path: Path | str = ".",
    project: str | None = None,
    force: bool = False,
    **kwargs: Any,
) -> list[PlannedRequest]:
    """Plan workspace codebase scanning and Qdrant indexing requests."""
    col = _rag_collection_name()
    return [
        PlannedRequest(
            method="POST",
            target=_get_llm_embedding_target(),
            stdin='{"input": "<workspace-chunks-batch>"}',
        ),
        PlannedRequest(
            method="PUT",
            target=_get_qdrant_target(f"/collections/{col}/points"),
            stdin='{"points": "<vector-points-batch>"}',
        ),
    ]


def _rag_query_filter(
    project: str | None, language: str | None, category: str | None, file_filter: str | None
) -> dict[str, Any] | None:
    """The filter of a RAG search in the JSON form that Qdrant takes.

    The plan builds the filter with the code that a search runs, so the plan cannot show another
    filter than the one that a search sends. The task repository is the one of the run, or none.
    """
    from devops_cli.ai.rag.qdrant import build_payload_filter
    from devops_cli.ai.rag.retriever import build_rag_filter_payload
    from devops_cli.ai.rag.scope import task_repository

    payload = build_rag_filter_payload(
        task_repo=task_repository(),
        project=project,
        language=language,
        category=category,
        file_filter=file_filter,
        doc_classes=None,
        include_excluded=False,
    )
    query_filter = build_payload_filter(payload)
    return query_filter.model_dump(exclude_none=True) if query_filter else None


def plan_ai_rag_query(
    query: str,
    project: str | None = None,
    language: str | None = None,
    category: str | None = None,
    top_k: int | None = None,
    file_filter: str | None = None,
    **kwargs: Any,
) -> list[PlannedRequest]:
    """Plan the embedding request and the hybrid search request over the RAG collection.

    The search request has a dense prefetch, a lexical text prefetch on `content`, and an
    identifier text prefetch when the query contains a code identifier, all sharing one filter,
    weighted RRF fusion, the payload include-list, and no score threshold.
    """
    limit = load_settings().ai.rag.top_k if top_k is None else top_k
    query_filter = _rag_query_filter(project, language, category, file_filter)
    lexical_query = query.strip()
    identifier = find_code_identifier(lexical_query)
    prefetches: list[dict[str, Any]] = [
        {
            "query": "<query-vector>",
            "using": "dense",
            "limit": CONST_RAG_PREFETCH_LIMIT,
            "filter": query_filter,
        },
        {
            "query": {"text": lexical_query},
            "using": CONST_RAG_TEXT_INDEX_FIELD,
            "limit": CONST_RAG_PREFETCH_LIMIT,
            "filter": query_filter,
        },
    ]
    weights: list[float] = [1.0, 1.0]
    if identifier is not None:
        prefetches.append(
            {
                "query": {"text": identifier},
                "using": CONST_RAG_TEXT_INDEX_FIELD,
                "limit": CONST_RAG_PREFETCH_LIMIT,
                "filter": query_filter,
            }
        )
        weights.append(CONST_RAG_IDENTIFIER_RRF_WEIGHT)
    search_body: dict[str, Any] = {
        "prefetch": prefetches,
        "query": {"rrf": {"k": CONST_RAG_RRF_K, "weights": weights}},
        "limit": max(1, min(limit, CONST_RAG_MAX_TOP_K)) + CONST_RAG_RRF_TIE_MARGIN,
        "with_payload": {"include": list(CONST_RAG_RESULT_PAYLOAD_FIELDS)},
    }
    return [
        PlannedRequest(
            method="POST",
            target=_get_llm_embedding_target(),
            stdin=json.dumps({"input": query}),
        ),
        PlannedRequest(
            method="POST",
            target=_get_qdrant_target(f"/collections/{_rag_collection_name()}/points/query"),
            stdin=json.dumps(search_body),
        ),
    ]


def plan_ai_rag_status(**kwargs: Any) -> list[PlannedRequest]:
    """Plan RAG vector store and collection status queries."""
    return [
        PlannedRequest(
            method="GET",
            target=_get_qdrant_target("/collections"),
        ),
        PlannedRequest(
            method="GET",
            target=_get_qdrant_target("/"),
        ),
    ]


def plan_ai_research_analogies(
    query: str | None = None,
    domain: str | None = None,
    target_domain: str | None = None,
    min_score: float | None = None,
    limit: int | None = None,
    **kwargs: Any,
) -> list[PlannedRequest]:
    """Plan cross-domain analogies topological retrieval requests."""
    payload: dict[str, Any] = {
        "query": query,
        "domain": domain,
        "target_domain": target_domain,
        "min_score": min_score,
        "limit": limit,
    }
    return [
        PlannedRequest(
            method="GET",
            target="https://kubernetes.default.svc/api/v1/namespaces/default",
            condition="when retrieving cluster topology patterns",
        ),
        PlannedRequest(
            method="POST",
            target=_get_llm_embedding_target(),
            stdin=json.dumps({"input": query or "<analogy-query>"}),
        ),
        PlannedRequest(
            method="POST",
            target=_get_qdrant_target("/collections/knowledge_base/points/scroll"),
            stdin=json.dumps({k: v for k, v in payload.items() if v is not None}),
        ),
    ]


def plan_ai_research_model(
    topic: str,
    observations: str | None = None,
    file: Path | None = None,
    show: bool = False,
    **kwargs: Any,
) -> list[PlannedRequest]:
    """Plan epistemic mental model synthesis requests."""
    return [
        PlannedRequest(
            method="POST",
            target=_get_llm_chat_target(),
            stdin=f'{{"prompt": "Synthesize epistemic mental model for {topic}"}}',
        )
    ]


def plan_ai_research_socratic(
    task: str | None = None,
    context: str | None = None,
    max_probes: int | None = None,
    **kwargs: Any,
) -> list[PlannedRequest]:
    """Plan Socratic inquiry probing requests."""
    return [
        PlannedRequest(
            method="POST",
            target=_get_llm_chat_target(),
            stdin=f'{{"prompt": "Generate Socratic inquiry probes for task: {task or "<task>"}"}}',
        )
    ]


def plan_ai_cost_update_pricing(
    source: str | None = None,
    reset: bool = False,
    timeout: float = 15.0,
    **kwargs: Any,
) -> list[PlannedRequest]:
    """Plan model pricing catalog synchronization requests."""
    if reset:
        return []
    if source and Path(source).is_file():
        return []
    import genai_prices

    target_url = source or genai_prices.UpdatePrices().url
    return [
        PlannedRequest(
            method="GET",
            target=target_url,
        )
    ]


def plan_ai_fetch_page(url: str) -> list[PlannedRequest]:
    """Plan the connect to the browser server and the load of the page.

    The page URL and the setting are checked as the real run checks them.
    """
    from devops_cli.ai.page_text import browser_server, checked_page_url

    page_url = checked_page_url(url)
    return [
        PlannedRequest(method="WebSocket", target=browser_server(load_settings())),
        PlannedRequest(method="load", target=page_url),
    ]


def plan_ai_ask_jev(
    kind: Any,
    question: str | Sequence[str],
    *,
    context: str = "",
    options: Sequence[str] = (),
    levels: Sequence[str] = (),
    yes: str = "",
    no: str = "",
) -> list[PlannedRequest]:
    """Plan the one request that asks Jev a question through the gateway.

    The input is checked as the real run checks it, so a refused input fails here too. The key is
    not read: the request shows a placeholder.
    """
    from devops_cli.ai.jev_ask import build_jev_request, jev_request_body

    request = build_jev_request(
        kind, question, context=context, options=options, levels=levels, yes=yes, no=no
    )
    target = f"{_resolve_gateway_base(None)}/v1/systemone"
    return [
        PlannedRequest(
            method="POST",
            target=target,
            argv=(
                "curl",
                "--request",
                "POST",
                "--header",
                "Authorization: Bearer <ai.api_key>",
                "--json",
                json.dumps(jev_request_body(request)),
                target,
            ),
        )
    ]
