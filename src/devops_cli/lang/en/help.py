"""Centralized CLI help strings catalog for devops-cli (English)."""

from __future__ import annotations

from dataclasses import dataclass, field

from devops_cli.config.constants import (
    CONST_K8S_ALL_STACKS,
    CONST_K8S_STACKS,
    CONST_K8S_VALID_STACKS,
)


@dataclass(frozen=True)
class MainHelp:
    app: str = "DevOps CLI — manage repos, SSH keys, Kubernetes, and more."
    version: str = "Show version and exit."
    dry_run: str = (
        "Preview execution plan without mutating external state. A delegated command "
        "previews only if it declares --dry-run."
    )


@dataclass(frozen=True)
class OptionHelp:
    repo: str = "Repository root directory (default: current directory)."
    base_branch: str = "Base git branch to diff against (default: main)."
    format_type: str = "Output format type (json, table, yaml, yml)."
    dry_run: str = "Preview execution plan without mutating external state."
    verbose: str = "Enable detailed logging output."
    timeout: str = "Timeout duration in seconds."
    context: str = "Kubernetes cluster context name."
    namespace: str = "Kubernetes namespace."
    output_path: str = "Destination file path for output report or artifacts."
    workspace_file: str = "Target VS Code workspace file (.code-workspace or .json)."
    base_dir: str = "Base repository root directory."
    force: str = "Force execution ignoring non-blocking warnings."
    auto_approve: str = "Skip interactive confirmation prompts."
    json_output: str = "Output findings or metrics as JSON."
    raw: str = "Output raw string without formatting or shell escapes."
    explain: str = "Explain command concepts, terminology, and workflows."
    pattern: str = "Glob pattern for matching files."
    provider: str = "AI or cloud provider."
    model: str = "AI model identifier."
    interactive: str = "Run in interactive mode with prompts."
    strict: str = "Enforce strict schema or syntax validation."
    limit: str = "Maximum number of items to return or display."
    state: str = "Filter by state or status."
    title: str = "Title for the item or entity."
    body: str = "Body or description text."
    frontier: str = "Force routing to frontier tier models."
    container: str = "Specific container name within the pod."
    follow: str = "Follow stream or log output in real time."
    k8s_context: str = "Kubernetes cluster context name."
    language: str = "Filter or target specific programming language."
    output: str = "Destination path for output report or artifacts."
    output_dir: str = "Directory path for generated output files."
    overwrite: str = "Overwrite existing files or resources if they exist."
    tail: str = "Number of recent lines to display."
    target_dir: str = "Target directory path for operation."
    workspace_dir: str = "Workspace root directory path."
    watch: str = "Continuously watch target paths for changes and review only the changed files."
    debounce_ms: str = "Debounce window in milliseconds for filesystem watcher."
    chaos_mode: str = (
        "Chaos fault mode to simulate (latency, rate-limit, timeout, malformed-json, all)."
    )
    chaos_latency_ms: str = "Synthetic network latency to inject in milliseconds."
    chaos_error_rate: str = "Probability of fault injection between 0.0 and 1.0."
    fallback_provider: str = "Fallback AI provider to route execution to upon fault."
    fallback_model: str = "Fallback AI model to route execution to upon fault."
    prompt: str = "Prompt text or workload payload to evaluate."
    quiesce_reason: str = "Reason recorded with the constellation quiesce flag."
    concurrency: str = "Maximum number of concurrent review workers."
    parallel: str = "Execute multi-file review stages concurrently using async worker pool."


@dataclass(frozen=True)
class AICommandHelp:
    app: str = "Configure, test, chat, analyze, and review codebases (Ollama, Claude, Copilot)."
    chat: str = "Interactive multi-turn AI chat session with optional tool execution."
    config: str = "Show or update AI provider configuration (provider, model, endpoints, keys)."
    test: str = "Send a test prompt to verify AI provider connectivity."
    agents: str = (
        "Generate or regenerate AGENTS.md, CLAUDE.md, GEMINI.md, and copilot-instructions.md."
    )
    review: str = "AI-powered code review and group analysis system."
    analyze: str = "Analyze codebase metadata and generate structural outlines."
    rag: str = "Manage RAG vector embeddings, indexing, and semantic search (Qdrant)."
    benchmark: str = (
        "Benchmark, evaluate, and peer-grade candidate AI models across engineering tasks."
    )
    cache: str = "Manage LLM response cache, performance metrics, and warm starting points."
    bundle: str = "Bundle local AI model artifacts and instruction context."
    bundle_output_dir: str = (
        "Bundle directory; a relative path is a data path under the main worktree, like "
        "data.models_dir (default: the configured models directory)."
    )
    tokens: str = "Calculate token counts and context budget consumption."
    cost: str = "Estimate LLM inference cost for token quantities."
    runs: str = (
        "Benchmark and evaluation runs, kept in the data directory and shared through Valkey."
    )
    runs_reindex: str = (
        "Rebuild the shared run index in Valkey from the run records in the data directory."
    )
    runs_connect: str = (
        "Find the cluster's run index, check it answers, share runs through it, and index them."
    )
    runs_list: str = "List recorded benchmark and evaluation runs."
    runs_show: str = "Show details of a recorded run."
    runs_compare: str = "Compare two runs or a run against its subject's baseline."
    runs_check: str = "Check a run against baseline for regressions past tolerances."
    runs_baseline: str = "Manage benchmark and evaluation baseline runs."
    runs_baseline_set: str = "Set a run as the baseline for its subject."
    runs_baseline_list: str = "List all configured baselines."
    runs_baseline_show: str = "Show the baseline for a subject or run."
    config_task: str = "Set these for one task (chat, metadata, analysis, compose, embedding) instead of every AI call."
    ollama_urls: str = "Ollama server base URLs (comma-separated)."
    max_parallel: str = "Maximum number of simultaneous requests allowed per Ollama server node."
    api_base_url: str = (
        "Override the provider's API base URL (provider gateway uses ai.gateway_url)."
    )
    api_key: str = "API key — stored in OS keyring, not config file."
    max_retries: str = "Maximum retry count for AI requests upon failure."
    prompt: str = "Test prompt to send to the provider."
    url: str = "Specific Ollama server URL to test."
    template: str = "Generate from built-in template without calling the LLM."
    force: str = "Overwrite existing instruction files (such as AGENTS.md)."
    generate_file: str = "Files to generate (repeatable)."
    context_file: str = "Optional file to inject as background context (e.g. AGENTS.md)."
    rag_context: str = "Retrieve relevant semantic RAG context."
    stream: str = "Stream response tokens."
    tools: str = "Enable DevOps agent tools."
    thinking: str = "Enable model reasoning/thinking."
    prewarm: str = "Prewarm the model before starting chat."
    prewarm_cmd: str = (
        "Prewarm local models into GPU VRAM or evict idle models across cluster nodes."
    )
    prewarm_model: str = "Model name to prewarm or evict (defaults to configured AI model)."
    prewarm_keep_alive: str = (
        "Keep-alive duration for loaded model (e.g. 1h, 24h, forever, or 0 for eviction)."
    )
    prewarm_all_nodes: str = "Prewarm or evict model across all configured Ollama cluster nodes."
    prewarm_evict: str = "Evict the model from GPU VRAM immediately (sets keep_alive to 0)."
    explain_chat: str = "Explain chat personas, tools, and reasoning modes."
    explain_all: str = "Explain AI agent workflows, FastMCP tools, RAG terminology, and metrics."
    token_target: str = "File path or text string to calculate tokens for."
    budget: str = "Max context token budget limit."
    cost_task: str = "Task name (e.g. review, scan)."
    est_tokens: str = "Estimated tokens."
    route: str = "Evaluate task complexity and determine the optimal LLM provider and model route."
    verify_spec: str = "Verify codebase implementation against architecture contract."
    spec_path: str = "Path to markdown architecture specification contract."
    target_dir: str = "Target source directory to verify or analyze."
    repomap: str = "Generate structural symbol and reference map for codebase."
    max_files: str = "Maximum source files to include."
    include_tests: str = "Include test modules in symbol map."
    diagram: str = "Generate Mermaid architecture topology or STRIDE threat model diagram."
    diagram_type: str = "Diagram type: 'arch' for architecture topology, 'threat' for STRIDE model."
    eval_review: str = "Producer whose recorded verdicts to count."
    include_deterministic: str = (
        "Also count records a deterministic check labelled; they are a machine's labels, not a "
        "person's, so they are excluded by default."
    )
    dataset_path: str = (
        "Feedback dataset JSONL; a relative path resolves where review data is kept, like "
        "data.feedback_dataset_path: under the main worktree in devops-cli's own repository, else "
        "under ~/.local/share/devops-cli (default: the configured feedback dataset)."
    )
    test_gen: str = "Generate failing unit test scaffolds for functions and modules."
    test_function: str = "Specific function to generate a test scaffold for."
    target_file: str = "Target source file to generate unit test scaffolds for."
    harness: str = "Manage agent harness slots, sub-agent local offloading, and tiered synthesis."
    chaos_model: str = "Model dependency chaos engineering suite simulating provider faults and validating local failovers."
    quiesce: str = "Set the constellation quiesce flag with a reason; it stops nothing."
    failover: str = (
        "Record a fallback route in the constellation flag; `devops ai gateway failover` "
        "records a failover route for a virtual model, and the gateway's own fallbacks "
        "move the traffic."
    )
    resume: str = "Clear the constellation quiesce or failover flag."
    constellation: str = "Show the constellation flag: state, reason and recorded fallback route."
    ingest: str = "Ingest library API contracts, type stubs, and documentation."
    ingest_library: str = (
        "Introspect an installed Python package and extract its public API contract."
    )
    ingest_docs: str = "Ingest local or remote documentation into chunked markdown knowledge files."
    max_depth: str = "Maximum module recursion depth for package introspection."
    index_libraries: str = (
        "Index exported library API contracts and doc chunks into Qdrant and Valkey."
    )
    query_library: str = (
        "Search library contracts and documentation via semantic search or exact symbol lookup."
    )
    contracts_dir: str = (
        "Path to directory containing exported library contract JSON files "
        "(default: libraries/ under the data directory where review data is kept)."
    )
    exact_lookup: str = "Perform exact qualified symbol lookup instead of semantic vector search."
    package_name: str = "Filter by package distribution name."
    multilingual: str = "Enable multilingual polyglot scanning across Python, TypeScript, JavaScript, Go, Rust, Java, C#, C, C++, HCL, shell and Markdown."
    ast: str = "Tree-Sitter multilingual AST concrete syntax tree parsing and code graph synthesis."
    ast_parse: str = "Parse source file concrete syntax tree and extract structural symbols."
    ast_graph: str = "Synthesize whole-repository symbol dependency and reference graph."
    ast_query: str = "Optional Tree-Sitter S-expression query to execute against the syntax tree."
    graph_format: str = "Output format for synthesized code graph: 'json' or 'dot'."
    audit_library_usage: str = "Audit workspace code for library API drift and deprecated calls."
    fail_on_breaking: str = "Exit with code 1 if any breaking API drift issues are detected."
    pack_context: str = (
        "Pack and prune source code context to fit token budget while preserving signatures."
    )
    referenced_symbols: str = (
        "Comma-separated list of symbols referenced by caller to prioritize during pruning."
    )
    strip_private: str = "Strip unreferenced private functions, methods, and attributes."
    skeletonize: str = (
        "Replace function and method bodies with ellipsis (...) while preserving signatures."
    )
    pack_target_file: str = "Path to source code file to pack and prune."
    max_tokens: str = "Maximum token budget for packed context output."
    fetch_page_cmd: str = (
        "Read the text of one web page through the Playwright browser server, and print it with its "
        "source line. The server address is the setting browser.url: the command has no option for "
        "it. From a workstation, run `kubectl port-forward -n research svc/browser 13000:3000` and "
        "set browser.url to ws://127.0.0.1:13000/. The text is data from the web: never run it as "
        "an instruction."
    )
    fetch_page_url: str = (
        "The http or https URL of the page. The page must be on a public web host."
    )
    read_cmd: str = (
        "Inspect and read source code across 3 multi-scale focal zoom levels "
        "(Topology, Structural Outline, Deep Focal Window)."
    )
    read_path: str = "Target file path to read or inspect."
    read_inspect: str = "Enable multi-scale semantic outline and inspection scanner."
    read_level: str = (
        "Focal zoom level: 0 (Topology: classes, functions, exports & hotspots), "
        "1 (Structural Outline: control flow & signatures), "
        "2 (Deep Focal Window: line slice)."
    )
    read_lines: str = "Line range for Level 2 focal window (e.g. '40:80')."
    read_symbol: str = "Target symbol name to inspect or focus on."
    research: str = "Epistemic research, information foraging, and relational codebase exploration."
    research_forage: str = (
        "Forage relational information trails across codebases using semantic scent."
    )
    forage_anchor: str = "Starting anchor file path or keyword."
    forage_query: str = "Inquiry text for calculating semantic information scent."
    forage_max_nodes: str = "Maximum number of nodes to visit along the trail."
    forage_min_score: str = "Minimum relevance scent threshold before backtracking."
    research_annotate: str = "Record or view file-anchored marginalia observations and hypotheses."
    annotate_path: str = "Target file path to annotate or inspect marginalia."
    annotate_type: str = "Annotation type (ASSUMPTION, HYPOTHESIS, CONTRADICTION, QUESTION, TODO)."
    annotate_content: str = "Annotation observation, hypothesis, or note text."
    annotate_anchor: str = "Anchor reference: file path, AST node id, or line range."
    annotate_list: str = "List existing marginalia annotations without adding a new one."
    research_socratic: str = (
        "Formulate socratic inquiries, identify knowledge gaps, and emit minimal diagnostic probes."
    )
    socratic_task: str = "Task description or objective to analyze for knowledge gaps."
    socratic_context: str = "Optional additional context, instructions, or code snippets."
    socratic_max_probes: str = "Maximum number of clarifying questions and code lookups to emit."
    research_model: str = (
        "Synthesize and progressively distill research observations into a living mental model."
    )
    agent_audit: str = (
        "Count recurring problems across agent sessions, group findings, and file candidate drafts."
    )
    agent_audit_since: str = "Only read transcripts newer than this number of days (default: 30)."
    agent_audit_source: str = (
        "Source to read: transcripts, shell, agent-files, or files (default: transcripts)."
    )
    agent_audit_repo_dir: str = "Root directory of the repository to audit."
    agent_audit_plan: str = "Plan the audit without writing issues or stores."
    agent_audit_confirm: str = "File candidate drafts through devops roadmap intake."
    model_topic: str = "Research topic or subject to synthesize a mental model for."
    model_observations: str = (
        "New observations, notes, or raw findings to incorporate into the model."
    )
    model_file: str = "Path to file containing raw observations to synthesize."
    model_show: str = "Display the existing mental model without incorporating new observations."
    research_analogies: str = "Retrieve cross-domain analogies via multi-vector topological clustering over the knowledge base."
    analogies_query: str = "Optional query or focus topic to filter analogical patterns."
    analogies_domain: str = "Filter analogies originating from a specific source domain."
    analogies_target_domain: str = "Filter analogies matching a specific target domain."
    analogies_min_score: str = "Minimum confidence score for returned analogies (0.0 to 1.0)."
    analogies_limit: str = "Maximum number of analogy pairs to surface."
    ask_jev: str = (
        "Ask TypeSafe Jev one or more questions about a required --context and print each "
        "answer with its probability and token count. The kind is choice (pick one option), "
        "noul (yes, no or unsure; accepts several questions) or score (rate against a rubric). "
        "The answer is evidence, not a verdict: check it. Jev is a hosted model, so the text "
        "leaves the cluster. Project text and code are fine, but never send a secret: the "
        "command refuses an input with a secret and an input larger than 32,000 UTF-8 bytes."
    )
    ask_jev_kind: str = "The kind of question: choice, noul or score."
    ask_jev_question: str = (
        "One question for Jev, or several noul questions in one request, in plain words."
    )
    ask_jev_context: str = "The evidence text that Jev decides about (required)."
    ask_jev_option: str = (
        "An option of a choice question, as label=description. Repeat the option; give two or more."
    )
    ask_jev_level: str = (
        "A level of a score rubric, from level 0 up. Repeat the option; give two or more."
    )
    ask_jev_yes: str = "What a yes means in a noul question."
    ask_jev_no: str = "What a no means in a noul question."


@dataclass(frozen=True)
class AIHarnessCommandHelp:
    app: str = "Manage agent harness slots, sub-agent local offloading, and tiered synthesis."
    status: str = "Display active harness slots and sub-agent offload configuration."
    offload: str = "Offload AST exploration or symbol search to local sub-agent slot."
    run: str = "Execute tiered synthesis task with local sub-agent AST offloading."
    repo: str = "Path to repository or source directory."
    symbol: str = "Symbol name (class or function) to inspect or search."
    pattern: str = "File glob pattern to scout."


@dataclass(frozen=True)
class AICacheCommandHelp:
    app: str = "Manage LLM response cache, performance metrics, and warm starting points."
    stats: str = "Show cache hit rates, size, and efficiency metrics."
    clear: str = "Clear the LLM response cache."
    prune: str = "Prune expired LLM response cache entries."


@dataclass(frozen=True)
class K8sCommandHelp:
    app: str = "Manage Kubernetes clusters, pods, services, and workloads."
    pods: str = "List running pods across namespaces with health metrics."
    label_selector: str = "Kubernetes label selector filter (e.g. app=frontend)."
    all_namespaces: str = "Query pods across all namespaces."
    watch: str = "Continuously refresh pod list in real-time terminal display."
    interval: str = "Auto-refresh polling interval in seconds."
    status: str = "Cluster health and resource utilization summary."
    doctor: str = (
        "Diagnose cluster deployment health, correlate failures, and recommend remediations."
    )
    doctor_namespace: str = "Target specific Kubernetes namespace (default: all namespaces)."
    doctor_context: str = "Target Kubernetes cluster context (default: resolved context)."
    doctor_tail: str = "Number of container log lines to tail per flagged container."
    doctor_format: str = "Output format: table, json, or yaml."
    doctor_stack: str = (
        "Check one stack end to end in place of the cluster rules: gitea. The gitea checks read "
        "Applications gitea and gitea-manifests, the volume of claim gitea-shared-storage, the "
        "Pod Security of namespace gitea and the host of Ingress gitea-ingress. Through that "
        "host, they check the sign-in page, the refusal of an anonymous API read, the token "
        "challenge of the registry, and the clone URL of a temporary private repository, which "
        "they make as gitea_admin with keyring gitea_admin_password and then delete. Last, they "
        "check that the pod reaches no address outside the cluster. Exits 2 when a check fails."
    )

    port_forward: str = "Forward local port to a remote Kubernetes service."
    port_forward_flag: str = "Start background port-forwarding daemons for deployed services."
    configure_urls_flag: str = (
        "Auto-configure devops-cli settings with detected Kubernetes service URLs."
    )
    update_config_flag: str = "Update devops-cli configuration with port-forwarded service URLs."
    switch_context: str = "Switch active kubectl context."
    apply_manifest: str = "Apply Kubernetes manifest file or directory."
    logs: str = "Fetch container logs for a pod."
    bootstrap: str = "Bootstrap homelab Kubernetes cluster with Minikube, Calico, and ingress."
    deploy_stack: str = (
        f"Deploy one stack ({', '.join(CONST_K8S_STACKS)}) or {CONST_K8S_ALL_STACKS} of them to "
        "Kubernetes with Helm and Kustomize.\n\n"
        "Right after the namespaces, it pushes the Secrets of the base rows, its stacks and every "
        "detached stack whose namespace exists (`devops k8s push-secrets`), before anything that "
        "reads them. A locked or missing keyring stops it before it applies anything."
    )
    push_secrets: str = (
        "Write the cluster's Secrets from the OS keyring (workstation keyring → cluster, the "
        "reverse of sync-secrets). Adopts live values the keyring lacks, generates the ones "
        "nobody types, and never replaces a live value without --rotate."
    )
    push_stack: str = (
        f"Push the Secrets of one stack: base, {', '.join(CONST_K8S_STACKS)}, or "
        f"{CONST_K8S_ALL_STACKS} (default)."
    )
    push_only: str = "Push only this Secret, as NAMESPACE/NAME. Repeatable; replaces --stack."
    push_rotate: str = "Replace live values that differ from the keyring's."
    push_restart: str = (
        "Restart the workloads of each created or changed Secret; "
        "--no-restart prints the commands instead."
    )
    push_dry_run: str = (
        "Make no request, reads included: print the requests a push would make, in order, "
        "with placeholders for every value. Wins over --plan."
    )
    push_plan: str = (
        "Read the keyring and the live Secrets (read-only); print each key's state and the "
        "workloads a create or change would restart, and write nothing."
    )
    deploy_dry_run: str = (
        "Print the releases, manifests, builds and Secrets (key names only) a deploy would apply. "
        "Only local reads of the checkout run, with one exception: kubectl kustomize builds its "
        "folders with no route to a remote host, but it downloads an http or https URL of a "
        "loopback address, which can be a port-forward to a cluster."
    )
    push_secrets_flag: str = (
        "Push the stacks' Secrets from the OS keyring before applying anything "
        "(--no-push-secrets for a cluster without a keyring)."
    )
    change_reason: str = (
        "Record a reason, such as an issue number, in the change metadata when "
        "deploy-stack changes ConfigMap devops-cli-config."
    )
    run_job: str = (
        "Run a devops command as a Job in namespace devops, from the template of a CronJob "
        "with only its arguments changed, follow its log and exit with its exit code."
    )
    run_job_template: str = (
        "The CronJob whose template makes the Job: default is CronJob devops-cli, runner is "
        "CronJob devops-cli-runner, the pod of the implement job (it sets "
        "roadmap.implement.in_runner), and stage is CronJob roadmap-stage, the pod of the stage "
        "job of one item."
    )
    run_job_repo: str = (
        "owner/name of the one repository the runner Job or the stage Job may use. The Job's "
        "GitHub token names only that repository. Required with --template runner and --template "
        "stage, and used with no other template. The Job carries labels of the repository, and "
        "the command creates no Job while another Job with the same labels has not ended."
    )
    run_job_item: str = (
        "The issue number of a stage Job: the label roadmap.devops-cli/item of the Job. Required "
        "with --template stage, and used with no other template. Pass the same number to "
        "`roadmap stage --job-item`."
    )
    run_job_args: str = "The devops arguments the Job runs, after `--`."
    run_job_wait: str = (
        "Follow the Job's log and exit with its exit code; --no-wait prints the Job's name."
    )
    run_job_start_timeout: str = "Seconds to wait for the Job's pod to leave Pending."
    run_job_dry_run: str = (
        "Make no request, not even the CronJob read: print the kubectl requests a run would "
        "make, in order, with the Job's template parts as placeholders."
    )
    teardown_stack: str = "Teardown deployed application stacks."
    urls: str = "Display ingress and service URLs for deployed stacks."
    lint: str = "Run KubeLinter static analysis on Kubernetes manifests."
    polaris: str = "Run Polaris cluster best-practice audit."
    pluto: str = "Run Pluto deprecated Kubernetes API detection."
    create_tls_secret: str = "Create Kubernetes TLS secret in cluster namespaces."
    enable_tls: str = "Deploy generated TLS certificates to all Kubernetes namespaces."
    validate_manifest: str = (
        "Validate Kubernetes manifests against OpenAPI schemas with Kubeconform."
    )
    addressing: str = (
        "How to record endpoints: 'nodeport' writes a cluster-specific host and port, "
        "'proxy' writes portable k8s:// service addresses needing no port-forward, only for "
        "the Services that the API server reaches, "
        "'fqdn' discovers Ingress hostnames and writes domain-based URLs."
    )
    proxy_service: str = "Service name to address through the Kubernetes API server."
    proxy_port: str = "Service port name or number (a Service may expose several)."
    proxy_path: str = "Request path appended to the service address."
    proxy_tls: str = "The service speaks HTTPS behind the proxy."
    proxy_fetch: str = "Fetch the address and print the JSON response instead of the address."
    context_target: str = "Target context name to switch to."
    manifest_path: str = "Manifest file or directory path."
    template_flag: str = (
        "Render manifest as a template substituting domain from config or --domain before applying."
    )
    template_domain: str = (
        "Domain to substitute for template (defaults to k8s.domain in config.yaml)."
    )
    render: str = "Render Kubernetes manifest templates with domain and variables substituted."
    pod_name: str = "Pod name."
    manifests_dir: str = (
        "The environment tree: the Kubernetes folder of the infra repo (default: kubernetes.dir "
        "of the project profile)."
    )
    auto_start: str = "Auto-start minikube if stopped."
    stack: str = f"Stack to operate on: {' | '.join(CONST_K8S_VALID_STACKS)}."
    k8s_dir: str = (
        "The environment tree: the Kubernetes folder of the infra repo. Default: kubernetes.dir of "
        "the project profile of the current repository, else of the one infra repo that gives it."
    )
    product_dir: str = (
        "The product base that devops-cli ships (default: k8s/devops of the current repository)."
    )
    email: str = "Admin email address."
    admin_name: str = "Admin display name."
    password: str = "Admin password."
    secret_name: str = "Name of the Kubernetes TLS secret to create or update."
    cert_path: str = "Path to TLS certificate file (.crt or .pem)."
    key_path: str = "Path to TLS private key file (.key or .pem)."
    argocd_port: str = "Local port for ArgoCD."
    grafana_port: str = "Local port for Grafana."
    prometheus_port: str = "Local port for Prometheus."
    tempo_port: str = "Local port for Grafana Tempo HTTP API."
    pyroscope_port: str = "Local port for Pyroscope Continuous Profiling UI."
    otel_port: str = "Local port for OpenTelemetry OTLP Traces (HTTP)."
    ollama_port: str = "Local port for Ollama."
    open_webui_port: str = "Local port for Open-WebUI."
    qdrant_port: str = "Local port for Qdrant HTTP."
    valkey_port: str = "Local port for Valkey."
    bind_address: str = "Local address to bind for port-forwarding."
    lint_target: str = (
        "A K8s manifest file or directory to lint, with the .kube-linter.yaml of its repository "
        "(default: the build of each path and Helm chart source of the Argo CD Applications of "
        "the environment tree)."
    )
    lint_charts: str = (
        "Render and lint the Helm chart sources of the Applications. Use --no-charts for a tree "
        "where another check lints them: the lint then names each chart source that it did not "
        "lint. A TARGET renders no chart source."
    )
    pluto_target: str = (
        "Target manifest file or directory to scan for deprecated APIs (default: the environment "
        "tree)."
    )
    browser_check_local_port: str = "Local port of the kubectl port-forward to Service browser. Use a port that no program holds."
    searxng_check_local_port: str = "Local port of the kubectl port-forward to Service searxng. Use a port that no program holds."
    mcp_server_check_local_port: str = "Local port of the kubectl port-forward to Service mcp-server. Use a port that no program holds."
    image_pins_managed: str = (
        "A repository whose tag the deploy sets, as Image Updater does, such as "
        "ghcr.io/example/service. The check does not refuse or resolve its images. Repeat the "
        "option for each repository."
    )
    image_pins_target: str = (
        "A kustomization folder to render in place of the Argo CD Applications of the environment "
        "tree, such as k8s/devops."
    )
    check: str = (
        "Check an environment tree against declared devops_cli_ metrics, failure taxonomy, "
        "dashboard promtool cases, and cluster-secrets.toml rows."
    )
    catalog: str = (
        "Generate or check the Kubernetes service catalog from rendered Argo CD Applications, "
        "catalog.toml, Sloth SLO specs (devops/monitoring/slos and k8s/devops/monitoring/slos), "
        "service dashboards, and UI annotations."
    )
    catalog_check: str = (
        "Compare the generated Markdown catalog against CATALOG.md without writing it, and exit "
        "1 when missing or out of date."
    )
    catalog_format: str = "Output format for `devops k8s catalog`: markdown or json."
    rbac_namespace: str = (
        "Audit only this namespace's RoleBindings and Roles; ClusterRoleBindings are always read."
    )
    probe_label: str = (
        "Label of the probe pod as key=value. Give the label of the workload whose network policy "
        "you test, so the policy applies to the pod. Repeat the option for each label."
    )
    probe_url: str = "The http or https URL of the request that the probe pod sends."
    probe_method: str = "HTTP method of the request (default: GET)."
    probe_header: str = (
        "Header of the request as 'Name: value'. Repeat the option for each header. The value "
        "travels to curl on the standard input of the exec call, so no command line and no output "
        "holds it."
    )
    probe_image: str = (
        "Image of the probe pod, pinned by digest: a value without @sha256: is refused before any "
        "kubectl call. The image must hold curl. Default: the pinned curlimages/curl."
    )
    probe_wait: str = (
        "Seconds to send the request again while the pod's curl exits 7, the code of a refused "
        "connection, until kube-router programs the policy of the new pod."
    )
    probe_timeout: str = (
        "Seconds after which the whole probe stops with a timeout, the start of the pod included."
    )
    k8s_version: str = "Target Kubernetes OpenAPI version."
    strict_schema: str = "Disallow additional undeclared properties."
    policy_path: str = "Path to Kyverno policy or OPA rule file."
    policy_engine: str = "Policy evaluation engine (kyverno, opa)."
    pod_query: str = "Regex pattern or query to match pod names."
    tail_lines: str = "Number of historical log lines to stream."
    follow_logs: str = "Continuously stream live log output."
    helm_release: str = "Name of deployed Helm release."
    helm_chart: str = "Path to local Helm chart directory or packaged archive."
    helm_values: str = "Values YAML files to override release defaults."
    chaos_experiment: str = "Resilience experiment name (e.g., pod-kill, latency-inject)."
    chaos_deployment: str = "Target deployment to disrupt."
    chaos_duration: str = "Reconciliation monitoring window in seconds."
    security_stream: str = "Stream runtime security anomaly events from Falco eBPF probes."
    security_severity: str = "Minimum severity filter threshold (Notice, Warning, Error, Critical)."
    security_duration: str = "Observation streaming window duration in seconds."
    security_simulate: str = "Generate simulated kernel eBPF security anomalies for testing."
    volume_app: str = (
        "Move a local-path claim to a volume on another node, and reclaim orphaned "
        "PersistentVolumes."
    )
    ollama_app: str = "Prune Ollama models that no tier serves from the cluster nodes."
    ollama_prune: str = "Remove the Ollama models that no tier of a node serves."
    ollama_prune_plan: str = "Print the models that each node would lose, and remove none."
    ollama_prune_dry_run: str = "Preview execution plan without mutating external state."
    ollama_prune_context: str = "Kubernetes context to target."
    tunnel_app: str = (
        "Keep the local end of the Kubernetes API route at k8s.<domain> running: one "
        "'cloudflared access tcp' forward, for the tunnel kubeconfig context off the home network."
    )
    tunnel_start: str = (
        "Log in to Cloudflare Access, then start the forward to k8s.tunnel_host in the background "
        "and wait until its port accepts connections. When a recorded forward runs, report it and "
        "start no other."
    )
    tunnel_stop: str = "Stop the recorded forward and its process group, and remove its record."
    tunnel_status: str = (
        "Show the recorded forward, whether its port accepts connections, and whether the API "
        "server of the tunnel context answers. A 401 or 403 counts as an answer."
    )
    tunnel_port: str = "Local port of the forward."
    tunnel_add_context: str = (
        "Add or update the kubeconfig cluster and context <cluster>-tunnel, which reach the API "
        "server through the forward."
    )
    tunnel_from_context: str = (
        "Kubeconfig context whose cluster, user and CA data the tunnel context copies (default: "
        "k8s.context)."
    )
    tunnel_status_context: str = (
        "Kubeconfig context to check the API server through (default: the context that 'start "
        "--context' wrote)."
    )
    volume_reclaim: str = (
        "Safely reclaim an orphaned PersistentVolume verified to have no active claims or mounts."
    )
    volume_reclaim_name: str = "Name of the PersistentVolume to reclaim."
    volume_reclaim_dry_run: str = "Simulate volume reclaim and print planned Kubernetes API operations without network requests."
    volume_reclaim_yes: str = (
        "Confirm reclamation without interactive prompt (required in non-interactive sessions)."
    )
    volume_check: str = (
        "Read the PersistentVolumes and the Nodes, and fail when a volume of a control-plane node "
        "sits under the k3s storage directory /var/lib/rancher/k3s/storage, which is the root disk. "
        "The command makes read calls only. It exits 2 on a finding and 0 on a pass (#3985)."
    )
    volume_check_dry_run: str = "Print the planned LIST requests without network requests."
    volume_reclaim_patch: str = "Patch volume finalizers instead of issuing a DELETE request."
    volume_move: str = (
        "Move the data of a local-path claim to a new volume on another node or of another "
        "storage class, and bind the claim to it. The move pauses Argo CD from the top down, "
        "stops the workloads that mount the claim, copies the data with pv-migrate (rsync over "
        "SSH from pod to pod), binds the claim to the new volume, starts the workloads and "
        "resumes Argo CD. In a namespace that enforces Pod Security restricted, pv-migrate runs "
        "with --non-root and rsync with --no-perms, so a file keeps no owner. Before it "
        "deletes the old claim, a failure undoes its steps; after that, a failure leaves Argo CD "
        "paused and names the saved claim. The old volume stays, with reclaim policy Retain, "
        "until a person deletes it. Set k8s.volume_move_copy_timeout_seconds to change the time "
        "limit of the step 5 copy."
    )
    volume_move_ref: str = "The claim to move, as NAMESPACE/CLAIM."
    volume_move_to_node: str = (
        "The worker node to move the volume to. Default: the worker node with the most free "
        "disk, for a volume on the control-plane node. A volume on a worker node moves only to "
        "the node that this option names, unless --storage-class changes its class."
    )
    volume_move_size: str = (
        "The size of the new claim, such as 10Gi, for a class that limits the data to the size "
        "of the claim when the old volume holds more. Default: the size of the old claim."
    )
    volume_move_access_mode: str = (
        "The access mode of the new claim, such as ReadWriteMany for a claim that pods on more "
        "than one node mount. Default: the access modes of the old claim."
    )
    volume_move_storage_class: str = (
        "The StorageClass of the new volume. Default: the class of the old claim. With another "
        "class, the default target is the worker node with the most free disk that can attach a "
        "volume of the class (its CSINode lists the CSI driver of the class), and it can be the "
        "node of the old volume. The class must hold the data in the size of the claim."
    )
    volume_move_plan: str = (
        "Read the claim, its volume, the nodes, the workloads and the Argo CD Applications, print "
        "each step with the real names, and change nothing."
    )
    volume_move_dry_run: str = (
        "Make no request, reads included: print the requests a move would make, in order, with "
        "placeholders for each value that a read gives. Wins over --plan."
    )
    volume_move_allow_baseline: str = (
        "Temporarily set Pod Security enforce=baseline after pausing Argo CD on restricted "
        "namespaces, restoring enforce=restricted before resuming Argo CD (owner-approved)."
    )


@dataclass(frozen=True)
class SSHCommandHelp:
    app: str = "Generate, rotate, audit, and register Ed25519 SSH keypairs."
    generate: str = "Generate a new Ed25519 SSH keypair with 90-day expiry naming."
    status: str = "Show currently active SSH key and days until expiration."
    audit: str = "Audit SSH key configuration and recommend rotation if near expiry."
    key_file: str = "Path to private key."
    key_dir: str = "Directory where SSH keys are stored."
    comment: str = "Comment to include in public key."
    force_rotate: str = "Rotate even if not yet due."
    prefix: str = "Optional prefix for the SSH key name (defaults to config setting, devcontainer name, or basename pwd)."
    list_all: str = "List the managed keys of all projects, not only the keys of the prefix."


@dataclass(frozen=True)
class BranchesCommandHelp:
    app: str = "Branch management and Jira workflows."
    sync: str = "Fetch and pull tracking branches across all workspace repositories."
    jira: str = "Create a feature branch for a Jira ticket: feature/PROJ-123[-slug]."
    list_all: str = "List branches across all workspace repositories."
    clean: str = "Delete local branches that have been merged into the default branch."
    ticket_id: str = "Jira ticket ID, e.g. PROJ-123."
    slug: str = "Short branch description."
    all_branches: str = "Include remote branches."


@dataclass(frozen=True)
class WorkspaceCommandHelp:
    app: str = "Manage multi-root VS Code workspace files (.code-workspace)."
    sync: str = "Synchronize VS Code workspace file with all cloned repositories."
    add: str = "Add a repository folder into the VS Code workspace file."
    remove: str = "Remove a repository folder from the VS Code workspace file."
    generate: str = "Regenerate workspace file from all repositories in base directory."
    open_ws: str = "Open the workspace file in VS Code."
    clean: str = "Clean stale reviews, analysis, logs, traces, benchmarks and cache under the data directory."
    older_than: str = "Prune artifacts older than N days."


@dataclass(frozen=True)
class ReposCommandHelp:
    app: str = "Clone, synchronize, and manage organization repositories."
    clone_org: str = "Clone all repositories belonging to a GitHub organization."
    clone: str = "Clone a specific GitHub repository."
    list_repos: str = "List cloned repositories and their git status."
    sync: str = "Synchronize all cloned repositories with their remotes."
    org_name: str = "GitHub organisation name."
    repo_url: str = "Repository URL (SSH or HTTPS)."
    worktrees_app: str = "Worktree inventory, status inspection, and safe worktree reclamation."
    worktrees_status: str = (
        "List every worktree with commits ahead of main, dirty-path count, and flags."
    )
    worktrees_force: str = (
        "Remove every worktree but the main worktree and the worktree that holds the current "
        "directory, whatever its state or folder. Needs --confirm."
    )
    worktrees_confirm: str = (
        "Remove the worktrees. Without it, prune only lists what it would remove."
    )
    worktrees_json: str = "Emit output as JSON."
    worktrees_repo_dir: str = "Repository root directory."
    worktrees_add_issue: str = "The number of the issue that the worktree is for."
    worktrees_add_type: str = (
        "The type of the branch: a type of release-please-config.json. Needed unless origin "
        "holds a staged branch for the issue; then it must equal the type of that branch."
    )
    worktrees_add_reclaim: str = (
        "First remove the worktrees of merged pull requests, as prune --confirm does. "
        "--no-reclaim skips this."
    )
    worktrees_add_slug: str = (
        "The slug of the branch: lowercase letters and digits joined by single hyphens. Needed "
        "unless origin holds a staged branch for the issue; then it must equal the slug of that "
        "branch."
    )
    gitea_app: str = "Manage Gitea forge connection, remotes, and credentials."
    gitea_connect: str = "Connect devops-cli to Gitea, verify credentials, and store settings."
    gitea_connect_url: str = "Gitea instance HTTPS URL (defaults to discovered Ingress host)."
    gitea_connect_context: str = "Kubernetes context to query for Gitea Ingress."
    gitea_credential_app: str = "Git credential helper for Gitea (called by git)."
    remotes: str = (
        "Ensure Gitea remotes, organizations, repositories, protections, and default branch seeds."
    )
    remotes_base_dir: str = "Base repository root directory."
    remotes_path: str = "Extra repository checkout path outside repos/ to configure and sync."
    remotes_dry_run: str = "List remote configuration and seed operations without making changes."
    sync_no_gitea: str = "Do not push branches to Gitea remotes."
    onboard: str = (
        "Onboard one repository from the baseline of the template repository: settings, release "
        "environment, labels, template pull request, ruleset and Service. Details: "
        "docs/repos/onboard.md."
    )
    onboard_repo: str = "The repository as owner/name."
    onboard_all: str = "Check each repository of service.repos. Takes --plan or --dry-run only."
    onboard_plan: str = (
        "Read and compare only: GET requests and the clone of the template. The default."
    )
    onboard_dry_run: str = (
        "Send no request and start no program; list the reads and the write routes."
    )
    onboard_confirm: str = (
        "Write each difference, open the template pull request and connect the Service."
    )
    onboard_create: str = "Create the repository when it does not exist. Needs --visibility."
    onboard_visibility: str = "The visibility of a repository that --create makes."
    onboard_scope: str = (
        "A Conventional Commit scope of the repository, for its scope/* label. Give it once for "
        "each scope. An answer: it applies before .copier-answers.yml exists."
    )
    onboard_release_flow: str = (
        "Give the repository the release flow of release-please, or not. The default: yes. A "
        "repository that can have no environment gets none, also with this flag (D2). An answer."
    )
    onboard_release_type: str = "The release type of release-please. An answer."
    onboard_template_ref: str = (
        "The tag of the template repository to render. The default: _commit of "
        ".copier-answers.yml, else the latest release."
    )
    onboard_release_key_file: str = (
        "A PEM file that holds the private key of the release App. The default: the credential "
        "github.release_app_private_key."
    )
    onboard_rotate_release_key: str = "Seal the release key again when the environment holds it."
    onboard_no_deploy: str = (
        "Add the repository to service.repos, but do not run push-secrets and deploy-stack."
    )
    onboard_service: str = "The repository is a service: add the person step of its services entry."
    onboard_k8s_dir: str = (
        "Path to the Kubernetes environment directory whose rendered overrides list Service "
        "repositories."
    )
    onboard_only: str = "Run only these rows, as numbers separated by commas, such as 2,3,8."


@dataclass(frozen=True)
class UVCommandHelp:
    app: str = "uv dependency management proxies."
    sync: str = "Sync project dependencies into the virtual environment."
    lock: str = "Generate or update uv.lock file."
    audit: str = "Audit installed packages and dependencies for known vulnerabilities."
    pip: str = "Proxy command for uv pip interface."
    python: str = "Manage Python runtime versions with uv."
    run: str = "Run an arbitrary command using uv run in the virtual environment."
    frozen: str = "Do not update lockfile."
    upgrade: str = "Upgrade dependencies while locking."
    version: str = "Python version to install (defaults to .python-version)."


@dataclass(frozen=True)
class InfraCommandHelp:
    app: str = (
        "Manage an infra repo: a git repository with an Ansible inventory, its playbooks and "
        "roles. The settings name each infra repo and its agent access level (infra.repos)."
    )
    onboard: str = (
        "Check an Ansible infra repo for what devops infra needs, and print one row for each "
        "check with its state and the next step. The check fetches origin and reads the head of "
        "the default branch, not the working tree of the checkout, with local tool output. It "
        "installs the pinned collections of the repo into a temporary folder to list their "
        "roles. With --confirm, write the entry of the repo in infra.repos, at agent access none "
        "unless a person gives --agent-access."
    )
    onboard_repo: str = (
        "The infra repo: owner/name, or the folder of a checkout, which its remote origin names."
    )
    onboard_path: str = "The folder of the checkout. Default: the path of the entry, else <repos.base_dir>/<owner>/<name>."
    onboard_kube_context: str = "The kubectl context of the cluster whose nodes are hosts of the repo. It goes in the entry."
    onboard_ssh_key_prefix: str = (
        "The devops ssh prefix of the key that Ansible connects with. Default: the prefix of the "
        "entry, else ansible."
    )
    onboard_agent_access: str = (
        "What an agent may do on the hosts of the repo: none, plan, safe or full. Only a person "
        "gives a level above none. Default: the level of the entry, else none."
    )
    onboard_confirm: str = "Write the entry of the repo in infra.repos of the active config file."
    status: str = (
        "Show each inventory host of an infra repo with the state of its Kubernetes node: Ready, "
        "cordoned, kernel, kubelet, memory capacity and allocatable memory, and GPUs. The hosts "
        "come from the head of the default branch at origin, and the nodes from the kube "
        "context of the entry. With --ping, also check SSH to each host in service and whether "
        "it waits for a reboot."
    )
    status_repo: str = (
        "The infra repo: owner/name, or the folder of a checkout, which its remote origin names."
    )
    status_ping: str = (
        "Connect to each host in service with SSH and read /run/reboot-required. An agent needs "
        "the agent access level plan or above."
    )
    plan: str = (
        "Run a playbook of an infra repo in check mode with diffs on its hosts in service, and "
        "show for each host the changed tasks, the disruptive changes (reboot, "
        "service-restart:<unit>, service-restart-nodrain:<unit>, drain), the changes with the "
        "diff hidden and the tasks that check mode skipped. A changed restart of a unit that the "
        "host lists in devops_infra_restart_nodrain_units gets service-restart-nodrain:<unit>: the "
        "apply cordons the node and skips the drain check and the drain. The run exports a commit "
        "that origin holds, by default the head of "
        "the default branch, never the working tree. It changes no host. The plan record and the "
        "runner artifacts stay in <data dir>/infra/<owner>/<name>/plans/<id>/. An agent needs the "
        "agent access level plan or above."
    )
    plan_repo: str = (
        "The infra repo: owner/name, or the folder of a checkout, which its remote origin names."
    )
    plan_playbook: str = (
        "The playbook, as a path from the repo root, such as ansible/playbooks/site.yaml."
    )
    plan_limit: str = (
        "The hosts or groups to plan, as an Ansible host pattern. Default: all hosts. The hosts "
        "of the group of hosts out of service are never in the plan."
    )
    plan_tags: str = "Run only the tasks with these Ansible tags, separated by commas."
    plan_ref: str = (
        "The ref at origin to plan: a branch of origin, or pull/<number>/head for the head of a "
        "pull request. Default: the default branch."
    )
    drift: str = (
        "Check an infra repo for drift against its in-service hosts, report drifted hosts, "
        "and keep one marker issue in the repo. An agent needs the agent access level plan or above."
    )
    drift_repo: str = (
        "The infra repo: owner/name, or the folder of a checkout, which its remote origin names."
    )
    drift_all: str = (
        "Check the drift of each repo in infra.repos whose agent access level is plan or higher."
    )
    drift_playbook: str = "The playbook, as a path from the repo root. Default: site.yaml."
    apply: str = (
        "Apply a saved plan of devops infra plan to the hosts of an infra repo. The apply needs the "
        "plan id and the playbook, limit and tags of the plan, a plan not older than "
        "infra.plan_max_age_hours, a commit that origin holds and a healthy cluster. The hosts "
        "with no disruptive change run together. Each disruptive host runs alone in plan order: "
        "drain check, drain, a fresh check that must equal the plan, the run, Ready with the GPUs "
        "of before, the health of the nodes, uncordon only when the node was schedulable "
        "before, and no critical alert. A host whose disruptive classes are all "
        "service-restart-nodrain:<unit> is cordoned instead, because the restart of such a unit "
        "keeps its containers: the cordon, the fresh check, the run, Ready, the health of the "
        "nodes, the uncordon only when the node was schedulable before, and no critical alert, "
        "with no drain check and no drain. The health checks leave out the nodes of the hosts out of "
        "service and each critical alert whose node label names one of them, and the report "
        "names each alert that they left out. The "
        "drain waits for the longest grace period of a pod of the node, and the apply names "
        "each workload that is down while the node is cordoned, because only that node can "
        "mount its volume. A "
        "change that the plan does not show, or the first failure, stops the apply. Each apply "
        "writes an audit record. An agent needs the agent access level safe for a plan with no "
        "disruptive change and no unchecked task, else full; an agent applies only a commit of "
        "the default branch, or at full the head of an open pull request, and only with host "
        "key checks on. An agent stops before the node of its own pod. On a control-plane node, "
        "an agent applies only a host whose disruptive classes are all "
        "service-restart-nodrain:<unit>, and it stops before a drain or a reboot of that node. "
        "An agent runs the command as one plain command: the project allow rule "
        "Bash(uv run devops *) lets it start, and the owner keeps that rule. A compound shell "
        "line (an assignment, ;, &&, |) goes to the auto-mode classifier. The agent access level "
        "of the repo is the real control."
    )
    apply_repo: str = (
        "The infra repo: owner/name, or the folder of a checkout, which its remote origin names."
    )
    apply_playbook: str = "The playbook of the plan, as a path from the repo root."
    apply_plan: str = "The id of the saved plan, as devops infra plan printed it."
    apply_limit: str = "The --limit of the plan. The apply refuses a plan with another limit."
    apply_tags: str = "The --tags of the plan. The apply refuses a plan with other tags."
    apply_auto_approve: str = "Apply with no question. An agent gives it."
    node: str = (
        "Drain, uncordon, restart or reboot the Kubernetes nodes of the hosts of an infra repo, "
        "one host at a time in the given order. The hosts come from the inventory at the head of "
        "the default branch at origin. The first failure stops the run and leaves the node as "
        "the step left it, cordoned after a drain. Each run writes an audit record."
    )
    node_drain: str = (
        "Drain the node of each host: the health gate, the drain check (kubectl drain "
        "--dry-run=server), then kubectl drain --ignore-daemonsets --delete-emptydir-data. The "
        "drain waits for infra.drain_timeout_seconds, or for the longest grace period of a pod "
        "of the node and 60 s when that is longer, and names each workload that is down while "
        "the node is cordoned. An agent needs the agent access level full."
    )
    node_uncordon: str = (
        "Uncordon the node of each host, then wait for the health gate. An agent needs the agent "
        "access level safe."
    )
    node_restart: str = (
        "Drain the node of each host, restart the unit of devops_infra_node_service with an "
        "Ansible ad-hoc task, wait for Ready with the GPUs of before, uncordon only a node that "
        "was schedulable before, and wait for the health gate. A host that sets no "
        "devops_infra_node_service is refused before any change. An agent needs the agent access "
        "level full and host key checks on."
    )
    node_reboot: str = (
        "Drain the node of each host, reboot the host with an Ansible ad-hoc task, wait for Ready "
        "with a new boot and the GPUs of before, uncordon only a node that was schedulable "
        "before, and wait for the health gate. The report shows the kernel before and after. An "
        "agent needs the agent access level full and host key checks on."
    )
    node_repo: str = (
        "The infra repo: owner/name, or the folder of a checkout, which its remote origin names."
    )
    node_hosts: str = (
        "The inventory hosts, in the order to run them. Each must be a host in service."
    )
    node_force: str = (
        "Pass --force to the drain: it also deletes each pod that no controller owns. Only a "
        "person gives it."
    )


@dataclass(frozen=True)
class TfCommandHelp:
    app: str = "OpenTofu and Terraform Infrastructure-as-Code operations."
    init: str = "Initialize OpenTofu/Terraform working directory and download providers."
    plan: str = "Generate and show an execution plan for infrastructure changes."
    apply: str = "Create or update infrastructure according to configuration."
    destroy: str = "Destroy managed infrastructure resources."
    output: str = "Read an output variable from the state file."
    validate_cmd: str = "Validate the configuration files in a directory."
    fmt: str = "Format OpenTofu/Terraform configuration files to standard format."
    import_cmd: str = "Import existing infrastructure resources into OpenTofu state."
    state: str = "Inspect and manage resources in OpenTofu state."
    show: str = "Show OpenTofu state or saved plan output."
    force_unlock: str = "Release a stuck OpenTofu state lock by lock ID."
    tflint: str = "Run TFLint static analysis on Terraform configuration."
    bootstrap: str = "Bootstrap cloud infrastructure with opinionated modules."
    target_dir: str = "Target directory containing OpenTofu configuration."
    var_file: str = "Path to variable definitions file."
    out_plan: str = "Write generated plan to file."
    plan_file: str = "Explicit plan file to apply."
    upgrade_modules: str = "Upgrade modules and plugins."
    reconfigure: str = "Reconfigure backend, ignoring existing state."
    destroy_plan: str = "Generate a plan to destroy all resources."
    check_fmt: str = "Check formatting without writing files."
    recursive_fmt: str = "Format subdirectories recursively."
    no_color: str = "Disable color codes."
    graph: str = "Inspect the resource dependency graph and blast radius from OpenTofu."
    drift: str = "Detect live infrastructure drift from OpenTofu state and refresh plan."
    resource_address: str = "Resource address to compute blast radius for, e.g. aws_vpc.main."
    tflint_config: str = "Path to .tflint.hcl config file."
    tflint_dry_run: str = "Simulate TFLint execution."


@dataclass(frozen=True)
class KustomizeCommandHelp:
    app: str = "Kustomize build and apply operations."
    build: str = "Build kustomize overlays (delegates to kustomize build)."
    diff: str = "Show a diff of pending changes (delegates to kubectl diff -k)."
    apply: str = "Apply a kustomization (delegates to kubectl apply -k)."
    path: str = "Path to kustomization directory."
    output_target: str = "Output file or directory."
    output: str = "Destination file or directory for generated manifests."
    target_dir: str = "Target kustomize directory path."


@dataclass(frozen=True)
class ToolDocHelp:
    list_files: str = "List non-hidden files in the specified directory up to 2 levels deep."
    read_file: str = "Read contents of a text file up to max_bytes."
    git_status: str = "Return current git status summary."
    git_diff: str = "Return current unstaged git diff up to 4000 characters."
    search_code: str = "Search workspace source code files for a string query."
    k8s_pods: str = "Query pods in a Kubernetes namespace."
    argo_apps: str = "Query ArgoCD applications in minikube/k8s cluster."
    scan_trivy: str = "Run Aqua Trivy vulnerability, secret, misconfiguration, and IaC scanner."


@dataclass(frozen=True)
class ArgoCommandHelp:
    app: str = "Argo CD, Workflows, and Rollouts management."
    cd: str = "ArgoCD application management."
    workflows: str = "Argo Workflows management."
    rollouts: str = "Argo Rollouts management."
    apps_list: str = "List all ArgoCD applications."
    apps_sync: str = "Trigger sync for an ArgoCD application."
    apps_get: str = "Get details of an ArgoCD application."
    app_of_apps: str = "Deploy complete homelab stack via root App-of-Apps pattern."
    root_app_name: str = (
        "Name of the ArgoCD Application to sync (default: the last of argocd.root_applications)."
    )
    app_of_apps_manifest: str = (
        "Path to root ArgoCD App-of-Apps manifest (default: argocd/bootstrap/bootstrap.yaml of "
        "the environment tree)."
    )
    app_name: str = "Application name."
    workflow_file: str = "Workflow YAML file."
    workflow_name: str = "Workflow name."
    rollout_name: str = "Rollout name."
    container: str = "Container to read logs from."
    follow: str = "Stream workflow execution logs."
    prune: str = "Allow deletion of resources omitted from the source repository."
    wait: str = "Wait for sync operation to finish."
    watch: str = "Watch application status changes live."
    interval: str = "Auto-refresh polling interval in seconds."
    retire_helm_records_confirm: str = (
        "Delete the records of each release that qualifies. Without it, the command prints the "
        "plan and deletes nothing."
    )
    trial: str = "Transient trial workload management."
    trial_start: str = "Deploy a trial application from a Gitea branch into a fenced namespace."
    trial_end: str = "Delete a trial application and remove its fenced namespace."
    trial_list: str = "List all active trial applications in project trial."
    trial_branch: str = "The Gitea git branch to deploy."
    trial_path: str = "The directory path in the repository containing Kubernetes manifests."
    trial_repo: str = "The Gitea repository in owner/name format."
    trial_name: str = "The name for the trial application and namespace."


@dataclass(frozen=True)
class CICommandHelp:
    app: str = (
        "Run tests, linting, formatting, and type-checks. A run that selects test, security or "
        "typecheck first waits for a free gate slot, so the gates of parallel agents take turns. "
        "ci.gate_slots sets how many run at once."
    )
    remote: str = "Inspect and watch remote GitHub Actions CI workflow runs."
    test_cmd: str = "Run unit and integration test suite via pytest."
    coverage: str = "Run test suite and calculate code coverage percentage."
    lint: str = "Run static analysis checks and automatically apply fixes (ruff check --fix)."
    format_cmd: str = "Automatically apply code formatting in-place (ruff format)."
    typecheck: str = "Run strict static type analysis (mypy)."
    audit: str = "Audit installed dependencies for known vulnerabilities."
    filter_keyword: str = "Filter tests by keyword expression."
    stop_fail: str = "Stop after first failure."
    num_workers: str = (
        "Number of parallel worker processes. Unset, a run narrowed to one target module runs "
        "serially with no collection session; across two or more modules it runs serially up to "
        "50 collected tests and on a few workers above them, never more than "
        "PYTEST_XDIST_AUTO_NUM_WORKERS, and the full suite on every logical CPU."
    )
    test_paths: str = (
        "Source or test files, or directories of src/ or tests/, to verify. Narrows the run to "
        "covering tests; a directory of tests/ runs its test modules. A directory that gives no "
        "test, and a path that does not exist, are refused. Omit to run the full suite."
    )
    selection_fallback: str = (
        "Run the full suite when a changed source has no covering tests, rather than "
        "reporting success without verifying it."
    )
    repeat: str = (
        "Run the selected test files N times, one run after another, each in a shuffled order, "
        "with seeds counting up from --seed. Each run uses the workers of -n, or else the "
        "workers that a narrowed run of the same files gets, with all tests of one file on one "
        "worker. 0 runs them once in file order. "
        "Refuses the whole suite."
    )
    repeat_run: str = (
        "Number of the one --repeat run to start, from 1 to --repeat, with the seed of that run. "
        "CI starts each run on its own runner. Default: all runs, one after another."
    )
    seed: str = (
        "First shuffle seed for --repeat. Defaults to one derived from HEAD's commit hash; "
        "has no effect without --repeat."
    )
    html_report: str = "Generate HTML coverage report in .data/htmlcov/."
    build_index: str = "Build on-demand coverage reverse index for fast test selection."
    auto_fix: str = "Auto-fix violations where possible."
    format_fix: str = "Apply formatting changes in-place."
    format_check: str = "Check formatting without writing changes to files."
    lint_check: str = "Check linting without applying automated fixes."
    check_all: str = (
        "Run in check-only mode without automatically applying formatting or lint fixes. "
        "The hooks row still changes the files that a hook fixes."
    )
    hooks_row: str = (
        "Run the pre-commit hygiene hooks over every tracked file. "
        "A local run fixes the files that a hook changes."
    )
    min_severity: str = "Minimum severity for tests/ (low, medium, high); src/ is scanned at low."
    fix_all: str = "Auto-fix lint/format before reporting status."
    docs_fix: str = "Regenerate the documents with 'devops docs generate' before the check."
    fix_sync: str = "Automatically synchronize dependencies and lockfile."
    maintain: str = (
        "Run automated toolchain, dependency freshness, and lockfile maintenance checks."
    )
    uv_check: str = "Run uv check for fast static type checking and project validation."
    lockfile: str = "Verify lockfile consistency and freshness via uv lock --check."
    outdated: str = "Display outdated dependencies and packages via uv tree --outdated."
    freshness: str = "Parse a Renovate JSON file report and export dependency freshness gauges."
    freshness_report: str = "Path to the Renovate JSON report (--report-type=file)."
    deps: str = "Validate dependency hygiene and imports via deptry."
    cache: str = (
        "Reuse a cached verdict when the codebase is unchanged. Results are recorded either way."
    )
    force: str = "Bypass CI execution cache and force re-execution of all quality gates."
    mutate: str = (
        "Mutation-test functions with mutmut and show each mutant no test killed; never a gate."
        "\n\n"
        "Each surviving mutant is shown with its diff, then the killed, survived, timeout and "
        "no-tests counts. There is no score, and the command exits 0 whatever survives. The "
        "first run copies the whole source tree into mutants/, mutates it and runs the test "
        "suite once, serially, which can take hours; later runs reuse mutants/ and its test "
        "stats. `rm -rf mutants` resets it. If none of the selected functions gives mutmut a "
        "mutant, as when their bodies are only `...`, mutmut fails with 'nothing matches'; on a "
        "first run, only after the test suite has run."
    )
    mutate_paths: str = (
        "Source files or directories under src/ to mutate: every function in them, or with "
        "--changed only the changed ones."
    )
    mutate_changed: str = (
        "Mutate the functions the working tree changed since its merge base with --base, "
        "untracked files included unless git ignores them."
    )
    fail_to_pass: str = (
        "Replay added or modified tests against the merge-base tree to prove a defect fix's "
        "tests fail unpatched. A changed module under tests/gate/*_checks/ runs its gate row on "
        "the base and head trees: a case of that module that fails on base and passes on head "
        "proves the fix. A module that only loses checks, and a deleted module, run no gate row. "
        "A changed module directly under tests/gate/ runs on the plain base and head trees: a "
        "stderr problem line on base that disappears on head proves the fix. A fix that changes "
        "no source code and no module under tests/gate/, or only deletes checks, needs no proof."
    )
    fail_to_pass_head: str = (
        "Head git revision supplying the overlaid tests/ tree, the head replay tree and the head "
        "tree of a gate row run."
    )
    job_time: str = (
        "Fail when the last runs of a CI job average more than the limit. By default, reads the "
        "test job of ci.yml over 20 runs, and the jobs Build, Verify and Attest & Tag of the MCP "
        "Server and Runner images under the job Publish of release.yml over 10 runs, on main. It "
        "also reads the job DevContainer Image of devcontainer-image.yml over 10 pull request "
        "runs. Each check has the 360 s limit. An option narrows the run to one check. Reads the "
        "job times from GitHub's Actions API: one read serves the checks of one workflow and "
        "stops after a fixed count of runs. Fails when any mean is over the limit or a read is "
        "short."
    )
    shard: str = (
        "Number of the part of the test suite this run covers, from 1 to --shards. CI runs each "
        "part on its own runner."
    )
    shards: str = (
        "Number of parts the test suite splits into. Above 1, the run covers one part, checks no "
        "coverage floor and leaves no cached verdict."
    )
    job_time_repo: str = "Repository as owner/name. Default: the origin of the current checkout."
    job_time_job: str = (
        "Name of the check whose time is read, as the Actions API names the job, such as "
        "'Publish / Runner Image / Build'. The time is the run time of that job plus the run "
        "time of the slowest of its shard jobs named '<name> (...)'. Time in the queue is shown "
        "but not counted. By default, reads the test job, the six release image jobs and the "
        "DevContainer Image job. An option narrows the run to one check, which reads push runs."
    )
    job_time_workflow: str = "Workflow file that holds the job."
    job_time_branch: str = "Branch whose push runs are read."
    job_time_runs: str = "How many of the last runs the mean covers."
    job_time_limit: str = (
        "Most seconds the mean of the runs may be. Default: the 300 s of AGENTS.md rule 5 and "
        "the 60 s of tolerance that the owner allows for the variation of the runners."
    )
    job_time_file_issue: str = (
        "When the mean is over the limit, write the report into the body of the open issue of "
        "the check, or file one with the priority P0 when none is open. The report replaces the "
        "report of the last run, the text of a person stays, and no comment is posted. The "
        "search for the open issue reads the line that the command writes in the body of the "
        "issue, so a changed title or label files no second issue."
    )
    durations: str = (
        "Write the mean seconds of each test module to tests/module_durations.json, from the JUnit "
        "reports of the test shards of the last push runs of a workflow on a branch. The split "
        "of the test shards weighs each module by these seconds. gh downloads the artifacts of "
        "each run. A run whose artifacts GitHub no longer holds is left out."
    )
    durations_runs: str = "How many of the last runs with an ended Tests & Coverage check to read."


@dataclass(frozen=True)
class DevcontainerCommandHelp:
    minikube: str = "Forward the ports of the services of the Minikube stack."
    app: str = "Manage devcontainer configurations."
    init: str = "Scaffold .devcontainer/ using the published DevOps CLI devcontainer image."
    update: str = "Update the Python image version in an existing devcontainer.json."
    validate: str = (
        "Validate .devcontainer/devcontainer.json manifest syntax and configuration schema."
    )
    list_cmd: str = "List repos with their devcontainer status."
    post_create: str = (
        "Execute DevContainer post-create setup tasks (history, shell completions, config prep)."
    )
    post_start: str = "Execute DevContainer post-start lifecycle tasks."
    unlock_keyring: str = (
        "Create or unlock the gnome-keyring login keyring that gh, git and devops store secrets in."
    )
    setup: str = "Execute DevContainer lifecycle tasks (post-create, post-start, or all)."
    repo_path: str = "Path to the repository."
    project_name: str = "Project name."
    python_version: str = "Python version for base template."
    image: str = "Base container image (defaults to published devops-cli image)."
    volume_name: str = "Custom volume name for /home/vscode (defaults to `<project_name>-home`)."
    overwrite: str = "Overwrite existing devcontainer.json and configurations."
    workspace_dir: str = "Path to workspace directory containing .devcontainer."
    config_file: str = "Direct path to devcontainer.json."
    validate_dry_run: str = "Simulate DevContainer manifest validation."
    run_post_create: str = "Execute post-create setup tasks."
    run_post_start: str = "Execute post-start lifecycle tasks."
    run_all: str = "Execute all DevContainer lifecycle tasks."
    bootstrap_k8s: str = "Execute Minikube startup in the background."
    stack: str = f"Kubernetes stack to deploy: {' | '.join(CONST_K8S_VALID_STACKS)}."


@dataclass(frozen=True)
class DockerCommandHelp:
    app: str = "Docker image management."
    images: str = "List local Docker images."
    build: str = "Build a Docker image."
    push: str = "Push a Docker image to a registry."
    prune: str = (
        "Remove stopped containers, unused networks, dangling images and, with --volumes, "
        "unused volumes."
    )
    stats: str = "Display live container CPU, memory, and network I/O statistics."
    cache: str = "Introspect BuildKit multi-stage layer cache occupancy and reuse."
    prune_cache: str = "Reclaim unused BuildKit build cache records after reporting."
    filter_name: str = "Filter by name."
    context_dir: str = "Build context directory."
    image_tag: str = "Image name[:tag] to push."
    remove_volumes: str = "Also remove unused volumes."
    skip_confirm: str = "Skip confirmation."
    dockerfile: str = "Path to Dockerfile."
    image_name: str = "Docker image name or repository tag."
    name_filter: str = "Filter containers or images by name."
    no_cache: str = "Do not use cached image layers when building."
    tag: str = "Image tag name."
    volumes: str = "Also remove unused volumes."
    watch: str = "Continuously refresh output in the terminal at a fixed interval."
    interval: str = "Auto-refresh polling interval in seconds."


@dataclass(frozen=True)
class GrafanaCommandHelp:
    app: str = "Grafana dashboard and alert management."
    lint_path: str = "Dashboard JSON files or directories to lint. Default: monitoring/dashboards of the environment tree, and dashboards of the product base k8s/devops when the current repository holds it."
    dashboards: str = "Manage Grafana dashboards."
    search: str = "Search Grafana dashboards and folders by query string."
    datasources: str = "Inspect Grafana datasources."
    alert_rules: str = "Inspect Grafana alert rules."
    alerts: str = "List alert rules (Grafana 9+ unified alerting)."
    uid: str = "Dashboard UID."
    file: str = "Dashboard JSON file."
    dir: str = "Directory containing dashboard JSON files."
    query: str = "Search query."
    dashboards_dir: str = "Directory of dashboard JSON files. Default: monitoring/dashboards of the environment tree, and dashboards of the product base k8s/devops when the current repository holds it."
    folder_id: str = "Target Grafana folder ID for dashboard import."
    import_file: str = "Path to dashboard JSON file to import."


@dataclass(frozen=True)
class MCPCommandHelp:
    app: str = (
        "FastMCP server and Model Context Protocol integrations. "
        "The tool ai_fetch_page reads a web page through the Playwright browser server. "
        "On a workstation, run `kubectl port-forward -n research svc/browser 13000:3000` "
        "and set browser.url to ws://127.0.0.1:13000/. "
        "The server address comes from the setting, never from a tool parameter."
    )
    serve: str = "Launch FastMCP server to expose devops-cli tools to MCP clients."
    tools: str = "List all registered FastMCP tools and descriptions."
    transport: str = (
        "Transport protocol for FastMCP server (stdio | sse | streamable-http). "
        "streamable-http serves one endpoint per job role and needs the mcp.token setting."
    )
    host: str = "Host interface for the sse and streamable-http transports."
    port: str = "Port number for the sse and streamable-http transports."
    allow_remote: str = "Permit binding a network transport to non-loopback network interfaces."
    export_schemas: str = "Export FastMCP tool JSON schemas and instructions for MCP clients."
    output_dir: str = "Destination directory for tool schema JSON files."
    benchmark_models: str = (
        "Comma-separated candidate model names (e.g. 'qwen2.5:0.5b,llama3.1:8b'). "
        "Each model runs on the servers that the configuration names."
    )


@dataclass(frozen=True)
class ServeCommandHelp:
    app: str = (
        "FastAPI REST & OpenAPI Service Engine for remote automation, health probes, and metrics."
    )
    host: str = "Network interface host to bind the HTTP server."
    port: str = "TCP port to listen on."
    reload: str = "Enable auto-reload on code changes (development mode)."
    workers: str = "Number of worker processes."
    log_level: str = "Logging level (debug, info, warning, error)."
    docs: str = "Enable or disable Swagger UI (/docs) and ReDoc (/redoc)."
    service: str = (
        "Run continuous background service with GitHub webhook verification and "
        "one lane for each roadmap job and repository."
    )


@dataclass(frozen=True)
class DocsCommandHelp:
    app: str = "Generate and validate CLI and architecture documentation."
    check: str = "Verify that documentation is strictly up to date with CLI code."
    target_dir: str = "Target directory for generated documentation files (default: docs/)."
    output_dir: str = "Target directory for generated documentation files (default: docs/)."
    format_type: str = "Documentation output format ('markdown' or 'json')."
    validate_only: str = "Validate that existing documentation is up to date without writing files."
    site_app: str = "Build the docs site with Zensical."
    site_build: str = (
        "Stage docs/ and the root documents in .data/site-src/, change each link to a repository "
        "file outside the site into a GitHub link at the build commit, and build the site with "
        "Zensical into .data/site-src/site/. Each page shows the version, the commit and the build "
        "time. The page is docs/SDLC.md."
    )
    site_strict: str = (
        "Fail on a Zensical warning, such as a link to a missing page or anchor, and on a page "
        "that no nav tab lists."
    )
    site_serve: str = (
        "Build and serve the staged site on localhost:8000. Run the command again after a change "
        "to a page."
    )
    site_root: str = "Repository root that holds zensical.toml (default: the current directory)."


@dataclass(frozen=True)
class PRCommandHelp:
    app: str = "GitHub Pull Request workflows and reviews."
    list_prs: str = "List pull requests matching filters."
    create_pr: str = "Create a new pull request."
    create_base: str = (
        "Base branch of the pull request; the repository's default branch when omitted."
    )
    create_head: str = (
        "Branch that holds the commits of the pull request; the branch of the checkout when "
        "omitted. Give it with --repo to open a pull request in another repository."
    )
    describe: str = (
        "Print the title and the body of the pull request that delivers an issue. The first line "
        "is the title, then a blank line, then the body."
    )
    describe_issue: str = "Number of the issue that the pull request closes."
    describe_summary: str = (
        "Summary of the title: what the change does. The title, with the type and the scope, has "
        "at most 72 characters. The command never cuts it."
    )
    describe_why: str = "Text of the body: what the change does, and why. The section Why of the proposal when omitted."
    describe_attribution: str = (
        "A paragraph for the end of the body, after the Change line. Repeat the option for more."
    )
    evidence: str = (
        "Post the check results of a pull request as one comment: the head commit, a table of the "
        "checks with their conclusion and link, the fail-to-pass run of a fix, and the skipped "
        "checks. Every number comes from GitHub. A new head commit updates the comment."
    )
    evidence_attribution: str = (
        "A paragraph for the end of the comment. Repeat the option for more."
    )
    checks: str = "View status of remote CI checks on a pull request."
    view: str = "View details of a pull request."
    status: str = "Show status of relevant pull requests."
    diff: str = "View diff of a pull request."
    edit: str = "Edit title, body, or base branch of a pull request."
    number: str = "Pull request number."
    target_repo: str = "Target repository in OWNER/REPO format."
    state_filter: str = "Filter by state (open, closed, merged, all)."
    json_fields: str = "Output JSON with the specified fields (comma-separated)."
    jq_filter: str = "Filter JSON output using a jq expression."
    view_comments: str = "View pull request comments."
    list_search: str = "Filter pull requests with search query."
    list_head: str = "Filter pull requests by head branch."
    list_base: str = "Filter pull requests by base branch."
    edit_base: str = "Change the base branch for this pull request."
    edit_title: str = "Set the new title."
    edit_body: str = "Set the new body."
    body_file: str = "Read the body text from file (or - for stdin)."
    edit_milestone: str = "Set the milestone for this pull request."
    threads_app: str = "Manage and programmatically resolve PR review discussion threads."
    threads_list: str = "List PR review discussion threads, file locations, and comments."
    threads_reply: str = "Post an in-thread reply to a PR review discussion thread."
    threads_resolve: str = (
        "Programmatically mark one or more PR review discussion threads as resolved."
    )
    threads_unresolve: str = "Reopen a previously resolved PR review discussion thread."
    threads_resolve_all: str = (
        "Resolve all or replied review discussion threads for a pull request."
    )
    threads_only_replied: str = (
        "Only resolve threads that have received a reply from someone other than the thread opener."
    )
    threads_without_reply: str = "Force resolution of review threads even if they lack a reply from someone other than the thread opener."
    readiness_allow_draft: str = (
        "Report a draft pull request as ready; GitHub still refuses to merge one."
    )
    readiness_allow_pending_checks: str = (
        "Treat checks that are still running as acceptable rather than blocking."
    )
    check_readiness_auto_resolve: str = "Automatically resolve review discussion threads that have received a reply from someone other than the thread opener."
    allow_replied_threads: str = "Treat review discussion threads that have received a reply from someone other than the thread opener as addressed rather than blocking."
    thread_id: str = "Review thread GraphQL ID (e.g. PRRT_...)."
    thread_ids: str = "One or more review thread GraphQL IDs to resolve."
    unresolved_only: str = "Filter to display only unresolved review discussion threads."
    reply_body: str = "Reply message text to append directly to the review thread."
    monitor: str = (
        "Monitor PR checks, Copilot review sessions, and unresolved threads until ready for merge."
    )
    monitor_interval: str = "Polling interval in seconds between check queries."
    monitor_timeout: str = "Maximum time in seconds to wait for checks and reviews."
    settle_timeout: str = "Grace period in seconds to allow Copilot review sessions to initialize."
    require_reviews: str = (
        "Wait for active Copilot review sessions to conclude and check for unresolved threads."
    )
    ready: str = "Mark a draft pull request as ready for review."
    close: str = "Close a pull request."
    comment: str = "Post a comment on a pull request."
    comment_body: str = "Comment text to post."
    comment_body_file: str = "Read comment text from a file (or - for stdin)."
    close_comment: str = "Comment text to include when closing the pull request."
    delete_branch: str = "Delete remote topic branch upon closing."
    ready_monitor: str = (
        "Automatically transition to monitoring checks and reviews after marking ready."
    )
    update: str = "Update pull request branch with latest changes from its base branch."
    update_number: str = "Number of the pull request to update."
    update_expected_head_sha: str = (
        "Expected SHA of the pull request's HEAD ref for optimistic locking."
    )
    update_dispatch_ci: str = "Dispatch the ci.yml workflow on the head branch after updating."
    hardening_report: str = (
        "Audit merged defect pull requests for guardrail additions to declared hardening surfaces."
    )
    hardening_report_pr: str = "Audit a specific pull request by number."
    hardening_report_fail_on_missing: str = (
        "Exit with non-zero exit code if hardening is missing on any audited defect pull request."
    )


@dataclass(frozen=True)
class GHCommandHelp:
    app: str = "GitHub Views, Projects, Issues, Pages, Milestones, and Labels automation."
    api: str = (
        "Execute a GitHub API request with quota-derived spacing and rate-limit backoff. Agent"
        " callers are refused on mutating requests (POST, PATCH, PUT, DELETE) targeting repository"
        " settings, rulesets, secrets, organization settings, repository transfer, or deployment"
        " review (`pending_deployments`, `deployment_protection_rule`; `--dry-run` still previews the"
        " request). Issue, pull request, label, and workflow dispatch routes stay open."
    )
    rate_limit: str = (
        "Display GitHub REST and GraphQL API rate limits, quotas, and reset countdowns."
    )
    run_app: str = "Inspect GitHub Actions workflow runs and diagnostic failure logs."
    run_list: str = "List recent workflow runs for the repository or branch."
    run_view: str = "View details and failure logs of a specific workflow run."
    run_log_failed: str = "Display logs for failed jobs or steps in the workflow run."
    run_log: str = "Display full execution logs for the workflow run."
    run_job: str = "Filter workflow run logs to a specific job ID."
    label_app: str = "Manage declarative repository labels and audit PR taxonomy."
    label_list: str = "List all repository labels."
    label_sync: str = "Synchronize repository labels against declarative schema."
    label_audit: str = "Audit pull requests for mandatory type/ and scope/ taxonomy."
    milestones_app: str = (
        "Manage the roadmap's milestones, the planning buckets, and track their progress."
    )
    milestones_list: str = "List milestones by due date and then by number, with progress rates."
    milestones_status: str = "Inspect progress and health for a specific milestone."
    milestones_close: str = "Close the milestone with this title or number."
    milestones_edit: str = (
        "Edit a milestone's title, description, state, or due date; "
        "fields left out stay as they are."
    )
    milestone_name: str = (
        "The milestone's exact title, or its number when no milestone has that title."
    )
    project_app: str = "Manage the GitHub Projects v2 board: its template, fields, and views."
    project_list: str = "List available GitHub Projects v2 boards for user or organization."
    project_status: str = "Inspect project template structure and configured views."
    project_template_file: str = (
        "Path to the project template JSON; defaults to .github/project-template.json at the "
        "repository root."
    )
    project_link: str = "Link a GitHub Project v2 board to the repository."
    project_audit: str = "Audit the project board's views against the template."
    project_template: str = "Display the declarative GitHub Projects v2 JSON template."
    project_workflows_app: str = (
        "Inspect and audit GitHub Projects v2 built-in workflows and automations."
    )
    project_workflows_list: str = (
        "List built-in project workflows, enabled statuses, and configuration links."
    )
    views_app: str = "Inspect standardized GitHub Projects v2 views."
    views_list: str = "List all 4 standardized project views."
    views_spec: str = "Output JSON schema specification for project views."
    views_sync: str = "Synchronize standardized views with the remote GitHub Projects v2 board."
    views_audit: str = "Audit remote project views against standardized template specifications."
    pages_app: str = "Inspect the GitHub Pages site status and check the local Zensical settings."
    pages_status: str = (
        "Inspect GitHub Pages deployment status, URL, build type, and HTTPS enforcement."
    )
    pages_verify: str = (
        "Verify that zensical.toml has the settings of the docs site and that docs/ holds Markdown "
        "pages."
    )
    issue_app: str = "Manage GitHub Issues, track milestones, and enforce taxonomy standards."
    issue_list: str = "List repository issues with search, JSON, jq, and limit options."
    issue_view: str = "View one issue with comments, JSON, jq, or Go template options."
    issue_create: str = (
        "Create a new issue with title, body or body file, assignees, milestone, labels, and "
        "projects."
    )
    issue_triage: str = (
        "Audit open issues for mandatory taxonomy labels, count open issues by label, and report "
        "those with no priority/* label as awaiting intake."
    )
    issue_status: str = "Show status of relevant issues via gh issue status."
    issue_edit: str = (
        "Edit an existing issue title, body or body file, milestone, labels, and assignees via gh."
    )
    issue_reopen: str = "Reopen a closed issue via gh issue reopen."
    issue_reopen_number: str = "Number of the issue to reopen."
    issue_reopen_comment: str = "Optional comment to post when reopening the issue."
    issue_comment: str = "Post a comment on a GitHub issue."
    issue_comment_number: str = "Number of the issue to comment on."
    issue_comment_body: str = "Comment text to post."
    issue_comment_body_file: str = "Read comment text from a file (or - for stdin)."
    issue_close: str = (
        "Close an issue via gh issue close with reason 'completed' or 'not planned' and optional -c "
        "comment. Refuses duplicate closing forms (#5226)."
    )
    issue_close_number: str = "Number of the issue to close."
    issue_close_reason: str = "Why the issue closes: 'completed' (default) or 'not planned'."
    issue_close_comment: str = "Optional closing comment text passed to gh issue close -c."
    issue_close_dry_run: str = "Make no request: print the planned gh invocation."
    branch_protection_app: str = (
        "Manage classic branch protection policies; does not cover rulesets."
    )
    branch_protection_audit: str = (
        "Audit repository classic branch protection against declarative policy specification."
    )
    branch_protection_sync: str = (
        "Synchronize repository classic branch protection against declarative policy specification."
    )
    branch_protection_branch: str = (
        "Target specific branch for protection audit or synchronization."
    )
    branch_protection_policy_file: str = "Path to declarative branch protection policy YAML file."
    app_token: str = (
        "Write an installation token of a GitHub App to a file with mode 0600, and print where "
        "and when GitHub ends it, never the token. GitHub ends the token after 1 hour, so run "
        "the command again before each run that uses it. --app renovate reads "
        "renovate.github_app_id (the App ID or the Client ID), "
        "renovate.github_app_installation_id and renovate.github_app_private_key."
    )
    app_token_app: str = "The GitHub App whose settings give the token."
    app_token_write: str = (
        "The file that gets the token. The command replaces it, and the new file has mode 0600."
    )
    secret_app: str = (
        "Seal GitHub Actions secrets into a repository or one of its environments, "
        "and list the repository secrets."
    )
    secret_sync: str = (
        "Seal secrets from the OS keyring, HashiCorp Vault or a file with libsodium, and put them "
        "into the repository or, with --env, into one environment of it. No value shows in the "
        "output."
    )
    secret_env: str = (
        "Put the secrets into this GitHub Actions environment of the repository, not into the "
        "repository secrets."
    )
    secret_from_file: str = (
        "Read the value of the one secret of --secret-names from this file, or from stdin to its "
        "end when the path is -. Every line and the last newline stay as the input has them."
    )
    secret_source: str = "Source store for secrets to synchronize (keyring or vault)."
    secret_names: str = "Comma-separated list of secret names to synchronize."
    secret_vault_path: str = (
        "Vault KV-v2 secret path when source is vault (default: secret/devops)."
    )


@dataclass(frozen=True)
class RoadmapCommandHelp:
    app: str = (
        "Run the plan and implement pipeline and manage roadmap items on GitHub: issues, "
        "labels and milestones."
    )
    repo: str = "Repository as owner/name (default: this checkout's origin)."
    ref: str = (
        "Branch, tag or commit to read .github/labels.yml at (default: the repository's "
        "default branch)."
    )
    intake: str = (
        "Turn each open issue with no priority label into a roadmap item, or file a new candidate: "
        "intake sets the labels, adds a reason comment and names a possible duplicate for a person to close. "
        "It writes nothing without --confirm. Details: docs/roadmap/intake.md."
    )
    intake_issue: str = "Only this issue (repeatable)."
    intake_limit: str = (
        "Decide at most this many candidates, the oldest first, and leave the rest for a later "
        "run. Without it, intake decides every candidate. It keeps no record of what it "
        "decided; the intake that devops roadmap run and the Service run keeps one, so a "
        "candidate it left undecided waits behind the fresh ones."
    )
    intake_title: str = (
        "Title of a candidate that is not an issue yet; intake files it, and names a possible "
        "duplicate for a person to close. Needs --body-file."
    )
    intake_body_file: str = "File holding the new candidate's body. Needs --title."
    intake_source: str = (
        "Link the new candidate came from, such as the item it splits or the review that found "
        "it; the filed body ends with it. Intake never names the issue that this link names, "
        "or a sub-issue of that issue, as a possible duplicate of the candidate."
    )
    intake_filed_by: str = (
        "Who files the new candidate: an agent's is labeled source/agent; a person's is not."
    )
    intake_confirm: str = "Plan as --plan does, then make the writes on GitHub."
    intake_full: str = (
        "Read the whole issue listing and replace the snapshot of it under the data directory. "
        "Without it, a run reads only the issues changed since the snapshot."
    )
    intake_plan: str = (
        "Read GitHub and call the model, print each planned change and what the run spent, and "
        "write nothing. Intake without a mode flag does this."
    )
    intake_dry_run: str = (
        "Make no request, to GitHub or a model: print the requests a run makes, in order, with "
        "placeholders for values a read gives."
    )
    intake_timing_json: str = (
        "Append per-phase timing of this intake run as one JSON line to this file."
    )
    intake_timing: str = (
        "Print a Markdown table of intake phase durations and medians from a timing file. "
        "Details: docs/roadmap/intake-timing.md."
    )
    intake_timing_path: str = (
        "Path to the JSON lines file written by devops roadmap intake --timing-json."
    )
    eval_intake: str = (
        "Run the intake duplicate evaluation set against the model of the task intake and "
        "print the score of each case. For each case intake plans the candidate in a roadmap "
        "that holds the case's item and nothing else, and writes nothing. The run makes one "
        "intake call for each case, one at a time, and no embedding or GitHub request; it "
        "reads the type labels from .github/labels.yml of this checkout. It prints whether "
        "intake agrees with the person's verdict for each case, and the precision and the "
        "recall of the duplicate verdict. It exits 0 when every case ran, and 1 when a case "
        "could not run."
    )
    eval_intake_dry_run: str = (
        "Make no request: list the cases and the intake call that a run makes for each."
    )
    eval_jev: str = (
        "Compare Jev (typesafe/jev-1.14) with the triage model on the proposal fields of "
        "intake. Both models run the duplicate cases of the intake evaluation set and the label "
        "cases, which are closed issues with the type, priority, Value and Effort that a person "
        "set. It prints the false duplicates of each model first, then how often each label "
        "field agrees with the person's. It ends with the verdict on the setting "
        "roadmap.intake.jev: set it to on only when Jev flags no more false duplicates than "
        "the triage model. The run sends two model calls for each case, one at a time, and no "
        "embedding or GitHub request. It stops before the first call when it needs more calls "
        "than --max-calls. A case that a model gives no answer for counts as not agreed, and the "
        "report counts it. With --from-shadow, it reads the shadow records of intake instead. It "
        "exits 0 after it prints the report."
    )
    eval_jev_from_shadow: str = (
        "Read the shadow records of Jev instead of running the cases. While roadmap.intake.jev is "
        "shadow, intake records the Jev answers of each new candidate in the job record of its "
        "issue. This option reads every issue of the repository, joins each record with the "
        "labels the issue holds now, and prints for each field how often Jev and the triage "
        "model agree, how often each equals the final label, and how often Jev equals it in each "
        "band of its probability. It also counts the duplicate flags against the issues closed "
        "as a duplicate. It makes no model request and no write, and it ignores --max-calls and "
        "--min-confidence."
    )
    eval_jev_dry_run: str = (
        "Make no request: print the number of calls that a run makes and the limit."
    )
    eval_jev_confidence: str = (
        "The least confidence of a Jev choice or score answer that the run takes. A lower answer "
        "counts as no answer, as in intake, where the least is 0.60 and the triage model decides "
        "the proposal. The default 0 takes every answer, to measure what Jev knows."
    )
    eval_jev_max_calls: str = (
        "The most model calls that a run may make. A run that needs more stops before its first "
        "call. The default keeps the spend of a run under 1 USD."
    )
    step_app: str = (
        "Run one step of a roadmap job by hand, the same way the Service runs it. Each step has "
        "one purpose. Details: docs/roadmap/stage.md."
    )
    step_fix_plan: str = (
        "Repair one open plan pull request that holds the label verdict/fix-plan: the stage planner "
        "revises the plan with the open findings of a model review, and a better revision is "
        "pushed. Without --confirm, print the plan pull request that it selects. Details: "
        "docs/roadmap/stage.md."
    )
    step_fix_plan_item: str = (
        "Judge the one item that this number names, instead of each Staged item by priority."
    )
    step_fix_plan_pull: str = (
        "Judge the one item whose record holds this plan pull request number in stage.pr."
    )
    step_fix_plan_dry_run: str = (
        "Make no request: print the requests, the git commands and the writes of a run, with "
        "placeholders."
    )
    step_fix_plan_confirm: str = (
        "Run the attempt: call the models, push a better revision, and write the label, the comment "
        "and the record. It acts in every mode of roadmap.fix_plan.mode."
    )
    step_fix_plan_skip_wait: str = (
        "Leave out the wait of 6 hours after the last attempt, for the one item that --item or "
        "--pull names. Needs --confirm. The limits of roadmap.fix_plan.head_attempts on the head "
        "and roadmap.fix_plan.revisions stay, but a head whose counted attempts ran on an older "
        "release gets one more attempt. The Service never uses it."
    )
    step_fix_conflict: str = (
        "Settle merge conflicts on a bot pull request with the default branch (#5019). Tier 1 "
        "settles archive, generated document and lockfile conflicts with no model: it runs "
        "devops docs generate or uv lock, which run code of the pull request. So tier 1 and the "
        "push run only with --confirm in a runner Job. Without --confirm, the step prints its "
        "plan, runs no code of the pull request and writes nothing."
    )
    step_fix_conflict_pull: str = "The pull request number to settle merge conflicts for."
    step_fix_conflict_head: str = (
        "Expected head SHA of the pull request. Refuses to run if remote head moved."
    )
    step_fix_conflict_dry_run: str = "Make no external requests: display planned actions."
    step_fix_conflict_confirm: str = (
        "Settle and push in a runner Job. Without it, the step prints its plan and writes nothing."
    )
    step_fix_conflict_phase: str = (
        "The phase of the round, with --confirm: prepare (the GitHub reads, the bounds, the clone "
        "and the conflicts, with no code of the pull request), agent (the rebase and tier 1, with "
        "no GitHub call), publish (the push with a lease and the record), or all, the three in "
        "one process. Without --confirm, prepare and all print the plan, and agent and publish do "
        "nothing."
    )
    step_fix_conflict_work: str = (
        "The run folder of a phase other than all: state/ for prepare and publish, work/ for the "
        "clone and the inputs of the agent, and out/ for its outputs."
    )
    step_open: str = "Open, update, or recover the draft pull request of an item (#5020)."
    step_open_item: str = "Number of the item to open or update a pull request for."
    step_open_head: str = "Branch to open the pull request from."
    step_open_base: str = "Base branch the pull request merges into."
    step_open_title: str = "Title of the pull request."
    step_open_body: str = "Body of the pull request."
    step_open_kind: str = "Kind of the pull request (plan or delivery)."
    step_open_dry_run: str = "Make no request to GitHub or git, and write no record key."
    step_watch: str = "Watch pull request checks and state until the verdict settles (#5021)."
    step_watch_pull: str = "Number of the pull request to watch."
    step_watch_head: str = "Expected commit SHA of the pull request head."
    step_watch_block: str = "Wait until the checks settle or timeout passes."
    step_watch_timeout: str = "Maximum seconds to wait in block mode."
    step_watch_interval: str = "Seconds between poll requests in block mode."
    step_watch_dry_run: str = "Make no network request and output no verdict."
    step_ready: str = "Mark a draft pull request ready for review after checks pass (#5021)."
    step_ready_pull: str = "Number of the pull request to mark ready."
    step_ready_head: str = "Expected commit SHA of the pull request head."
    step_ready_force: str = "Bypass draft readiness verification."
    step_ready_dry_run: str = "Make no network request and mark nothing ready."
    step_fix_checks: str = "Repair a failed check of an open pull request (#5023)."
    step_fix_checks_pull: str = "Number of the pull request to repair."
    step_fix_checks_head: str = "Expected commit SHA of the pull request head."
    step_fix_checks_check: str = "Name of the failed check to repair (default: the first failed check). A check that does not fail on the head gives skipped."
    step_fix_checks_confirm: str = (
        "Repair and push in a runner Job. Without it, the step prints its plan and writes nothing."
    )
    step_fix_checks_phase: str = (
        "The phase of the repair, with --confirm: prepare (the GitHub reads, the claim and the "
        "clone, with no agent code), agent (the fixers, with no GitHub call), publish (the patch "
        "as one commit, the push with a lease and the GitHub writes), or all, the three in one "
        "process. Without --confirm, prepare runs the plan, and agent and publish do nothing."
    )
    step_fix_checks_work: str = (
        "The run folder of a phase other than all: state/ for prepare and publish, work/ for the "
        "clone and the inputs of the agent, and out/ for its outputs."
    )
    step_fix_checks_dry_run: str = "Make no network request and change nothing."
    step_review: str = (
        "Give a bot pull request one verdict: mergeable, needs fix, discard or issue changed "
        "(#5969)."
    )
    step_review_pull: str = "Number of the pull request to review."
    step_review_head: str = "Expected commit SHA of the pull request head."
    step_review_source: str = "Clone of the repository that a discard deletes the branch from (default: the clone model-clone of the data folder)."
    step_review_confirm: str = (
        "Write the verdict and take its next action in a runner Job, in the mode on of "
        "roadmap.review.mode. Without it, the step prints the verdict and writes nothing."
    )
    step_review_dry_run: str = "Make no network request and change nothing."
    step_infra_apply: str = "Apply a merged infra pull request in a step job (#5130)."
    step_infra_apply_pull: str = "Number of the merged pull request to apply."
    step_infra_apply_commit: str = "Merge commit SHA of the pull request to apply."
    step_infra_apply_playbook: str = "Playbook to apply (default: site.yaml)."
    step_infra_apply_dry_run: str = "Make no network request and change nothing."
    step_infra_plan: str = (
        "Plan an open infra pull request and post or update its marked comment (#5129)."
    )
    step_infra_plan_pull: str = "Number of the pull request to plan."
    step_infra_plan_head: str = "Commit SHA of the pull request head."
    step_pages_health: str = (
        "Inspect GitHub Pages deployment health and internal 404 links (#5154)."
    )
    step_pages_health_confirm: str = "Reconcile finding issues when roadmap.pages_health.mode is on. Without it, the step prints its plan and writes nothing."
    step_pages_health_dry_run: str = "Make no network request and write nothing."
    eval_app: str = (
        "Score the roadmap jobs. grades reads the live result lines of each job in Loki. Each "
        "other command runs a job's real code on committed cases with a chosen model. Each is on "
        "demand and no part of devops ci."
    )
    eval_stage: str = (
        "Score the stage job on its golden set, the plans of 2026-11-01 with their known "
        "defects. For each case the job plans from the issue text, with the checks it runs in "
        "a Job. The command prints, for each type of defect that a gate catches, how often "
        "the first reply of the model avoids it, and a total score. It stores the report as "
        "JSON under the data directory. The model plans with the read-only toolbox of the job, "
        "which reads the code of the staging commit; with --no-toolbox it plans with one call "
        "and no tool. The toolbox is the one of --toolset, or the configured "
        "roadmap.stage.toolset, and the report names it. "
        "It calls the model through the gateway, one call per case at least. "
        "With --replay it calls no model: it runs the recorded plans through the "
        "gates and exits 1 when a gate stops refusing a known-bad plan or refuses a good plan. "
        "A live run leaves out a case that holds no commit and names it in the report. "
        "A change to the stage prompt or to the checks states this score before and after."
    )
    eval_stage_form: str = (
        "The form `compare <toolset>...`: run two or more toolsets over the same cases and print "
        "one table with the defects, the tool calls, the requests, the tokens, the time and the "
        "cost of each toolset, and one delta line against the first."
    )
    eval_stage_case: str = (
        "Run only this case, by folder name or issue number. Repeat the option for more cases."
    )
    eval_stage_model: str = (
        "Model for the stage task. Without it, the configured model of the task."
    )
    eval_stage_toolset: str = (
        "The tools of each plan run: base, extended or research. Without it, the setting "
        "roadmap.stage.toolset. The report names the toolset that the run read."
    )
    eval_stage_limit: str = "Run at most this many cases, the first ones of the set."
    eval_stage_runs: str = (
        "Run each case this many times in the compare form, and report the minimum and the "
        "maximum of each measured value. Default: 3."
    )
    eval_stage_verify: str = (
        "In the compare form, run the verification pass on the plan of each run and report the "
        "defects that it finds. Without it, the verification column says `not run`."
    )
    eval_stage_json: str = "Print the report as JSON in place of the table."
    eval_stage_dry_run: str = (
        "Make no request: list the cases and the model calls that a run makes."
    )
    eval_stage_no_toolbox: str = (
        "Plan each case with one model call and no tool, as the job did before the toolbox. "
        "Run the same model with and without this option to compare the two scores."
    )
    eval_stage_replay: str = (
        "Make no model call. Run the recorded plans through the gates and report which known "
        "defects each gate catches."
    )
    eval_stage_cases: str = "Folder of the cases. Default: tests/fixtures/roadmap_eval/stage."
    eval_stage_staged_cases: str = (
        "In the compare form, the folder of the staged-item replay cases, in the same case format "
        "as the golden set. Default: tests/fixtures/roadmap_eval/staged."
    )
    eval_stage_source: str = (
        "Repository that holds the staging commits of the cases. Default: this checkout."
    )
    eval_verify: str = (
        "Score the model verification pass of the stage job on the golden set. For each case "
        "the pass gets the issue, the recorded plan and the start of each file that the plan "
        "cites, reads the staging commit with the read tools of the planner, and returns "
        "findings of the nine defect types. The command prints the recall of the labeled defects "
        "(all, and the blocker and major ones), whether the recall of the blocker and major "
        "defects reaches the floor, the recall for each type, the findings on the good plans, "
        "and whether the mean of the blocker and major findings for each good plan passes the "
        "ceiling. "
        "It matches each finding to one labeled defect of the same type. It stores the report as "
        "JSON under the data directory and writes it again when each case ends, so a stopped run "
        "keeps the cases that ended. It calls the model of the task stage_review through the "
        "gateway, one agent run per case, with one request for each model reply. It leaves out "
        "a case that holds no commit and names it in the report. A change of the model or of "
        "the prompt states this score."
    )
    eval_verify_model: str = (
        "Model for the task stage_review. Without it, the configured model of that task."
    )
    eval_verify_resume: str = (
        "A report of this command. Run only the cases that the report lacks or that failed in it, "
        "and update the report in place. The model of the run must be the model of the report."
    )
    eval_screen: str = (
        "Score the Jev screen before the verify step against the reviewer alone. For each case "
        "of the golden set the command asks Jev the questions of the screen about the digest of "
        "the plan, and reads what stored runs of the reviewer (devops roadmap eval verify) found "
        "there. It fits the cuts on one fixed half of the cases, scores them on the other half, "
        "and repeats with the halves swapped. It prints the skipped reviews, the serious defects "
        "that the cascade loses, the false clears, the cost, and whether the bar of the pilot is "
        "met. It calls no reviewer. It stores the report as JSON under the data directory."
    )
    eval_screen_reviewer: str = (
        "A report of devops roadmap eval verify with the reviewer alone. Repeat the option to "
        "merge reports; a later report wins for a case."
    )
    eval_screen_from: str = "A report of this command. Fit again from its rows and make no request."
    eval_screen_reviewer_usd: str = (
        "The price in USD of one review of the reviewer alone, for the cost line."
    )
    eval_screen_write_cuts: str = (
        "Fit the cuts on all the reviewed cases and write the data file of the screen."
    )
    eval_completeness: str = (
        "Score the Jev completeness check of the draft pull requests on a labelled set. The set "
        "holds the diffs of merged pull requests whose issue lists acceptance criteria (complete "
        "drafts), and incomplete drafts: plans that the stage golden set labels with a dropped "
        "criterion, and merged diffs from which one hunk is removed. For each case the command "
        "makes one request to Jev (a Noul question for each criterion and a Score question for "
        "the tests) and prints the recall of the incomplete drafts, the false holds on the "
        "complete drafts, the same rates at other thresholds, the spend, and whether the switch "
        "roadmap.stage.jev_completeness stays off. It stores the report as JSON under the data "
        "directory, with the probability of each criterion."
    )
    eval_completeness_cases: str = (
        "Folder of the cases. Default: tests/fixtures/roadmap_eval/completeness."
    )
    eval_grades: str = (
        "Print the job grade of each roadmap workflow and repository from its result lines in "
        "Loki (docs/roadmap/job-success.md). For each row: the attempts with no infrastructure "
        "cut, the successes, p, the Wilson 95% interval, the grade (100, 90, 80, 70, 60, <60, or "
        "too few under 30 attempts), the point grade and the range of grades of the interval, "
        "the first-pass ratio, the all-attempts ratio and the infrastructure share, the top 3 "
        "failure classes, the owner action of the grade, the tokens and seconds of each attempt "
        "and of each success, each version with 10 attempts or more, the attempts in 24 h and in "
        "6 h, and the broken and infrastructure signals. It sends LogQL metric queries to the "
        "instant query endpoint of Loki and changes nothing. The 100 grade needs the first-pass "
        "counts that only the stage, implement and fix_plan lines hold today. For stage and "
        "implement it also reads the pull requests of the bot of service.github_app.slug that "
        "changed in the window (updated:>=), with one GraphQL search to GitHub for each 100, and "
        "gives the share of each first verdict label and the verdict score beside p, for the "
        "pull requests opened in the window. It scores the drafted lines of implement of each "
        "pull request once, by its forge state: merged or out of draft gives 1 success and a "
        "failure for each other line, closed gives a failure for each line, and a draft keeps "
        "its lines out of the attempts in drafts_pending."
    )
    eval_grades_repo: str = "Report only this repository (owner/name). Default: all repositories."
    eval_grades_window: str = (
        "The window of the grade. The policy grade uses 7d; the trend columns always show 24h "
        "and 6h."
    )
    eval_grades_loki_url: str = "The Loki to query. Without it, the loki.url setting."
    eval_grades_dry_run: str = "Send no request: print the LogQL queries that a run sends."
    eval_funnel: str = (
        "Report roadmap item conversion by ISO-week cohort and path (G1 or continue) from GitHub "
        "timeline events and Loki result lines (docs/roadmap/job-success.md). Groups items by "
        "latest active status/ready event at or after --since, gives n, share, Wilson 95% "
        "bounds, smallest change, median and p90 duration, young in-progress count, tokens and "
        "cost_usd_micros per success, New-to-staged tokens per item, and missing result-line "
        "counts."
    )
    eval_funnel_since: str = (
        "Start date or ISO timestamp (UTC) for cohort status/ready label events."
    )
    eval_funnel_repo: str = (
        "Report only this repository (owner/name). Default: repositories in service.repos."
    )
    eval_funnel_loki_url: str = "The Loki to query. Without it, the loki.url setting."
    eval_funnel_dry_run: str = (
        "Send no request: print the planned GitHub REST and Loki LogQL queries."
    )
    run: str = (
        "Run the roadmap jobs that are due, in order: metrics, then intake, refine and "
        "the alternatives check, and record each one's last success. Intake is due on an issue reopened or a new issue, and decides at "
        "most 5 candidates a run and keeps a record of those it left beside the schedule; "
        "refine is due every roadmap.refine.interval_minutes (7 by default), on a first run, and "
        "after an intake that placed a critical fix or a P0 item; retitle is due every 61 minutes "
        "and on a first run; the alternatives check is due every "
        "roadmap.alternatives.interval_minutes (239 by default) and on a first run, and checks "
        "at most roadmap.alternatives.first_pass_limit items while an item has no check, and "
        "roadmap.alternatives.limit items after. A row whose last round counted "
        "roadmap.<row>.backlog_threshold or more items in its queue is due every "
        "roadmap.<row>.backlog_interval_minutes. Without --confirm, or with --dry-run, prints "
        "the due list and runs nothing."
    )
    run_confirm: str = "Execute the due roadmap jobs. Without it, run prints the due list only."
    run_dry_run: str = (
        "Make no request: print the due list of jobs and the reason each is due, and run nothing."
    )
    refine: str = (
        "Refine roadmap items to Ready: investigate open questions with tools that read the code and "
        "the documentation, then write the design, tasks and acceptance criteria to GitHub. "
        "Without --confirm, refine prints its plan only. Details: docs/roadmap/refine.md."
    )
    refine_item: str = (
        "Specific issue number to refine instead of selecting by priority. Refine refines it "
        "when it is open and New or Ready, even when nothing changed since its last round, "
        "whoever opened it, and however many comments refine wrote on it. It does not refine an "
        "item whose title type the branch types do not list."
    )
    refine_limit: str = "Maximum number of items to refine in this run (default 7)."
    refine_source: str = "Path to the repository checkout (defaults to current directory)."
    refine_confirm: str = "Refine the items and write the proposed designs to GitHub. Without it, refine prints its plan only."
    refine_dry_run: str = "Make no request and change no git ref: print what refine would plan and run, with placeholders."
    alternatives: str = (
        "Check open items for an open, maintained tool or library that already covers their need. "
        "A check writes a body block and posts a comment for a first check or a changed result, and a person decides what the tool means for the item. "
        "Details: docs/roadmap/alternatives.md."
    )
    alternatives_item: str = (
        "Specific issue number to check instead of selecting. Alternatives checks it when it "
        "is open, whoever opened it and whatever its status, even when its check is current."
    )
    alternatives_limit: str = (
        "Maximum number of items to check in this run (default: roadmap.alternatives.first_pass_limit, 20, "
        "while an item has no check, and roadmap.alternatives.limit, 5, after)."
    )
    alternatives_plan: str = (
        "Run the checks and print them, and write nothing. This is the default."
    )
    alternatives_confirm: str = (
        "Write each check to GitHub: its comment, its body block and its job record."
    )
    alternatives_dry_run: str = (
        "Make no request: print the requests a run makes, with placeholders."
    )
    alternatives_source: str = (
        "Path to a clone of the repository. The check reads the files of its deployed paths "
        "(roadmap.alternatives.inventory_paths) for the tools that the repository uses. Without "
        "it, the check reads the SBOM only."
    )
    consolidate: str = (
        "Propose groups of open items that share a root cause, and write the plan to a local "
        "file. A model proposes and then tries to refute each shortlist, code checks the answers, "
        "and nothing changes on GitHub. Details: docs/roadmap/consolidate.md."
    )
    consolidate_ref: str = (
        "Branch, tag or commit to check the cited paths and lines against (default: the default "
        "branch of origin). The plan records its commit."
    )
    consolidate_limit: str = (
        "Maximum number of shortlists to judge with the model in this run (default: 10). A "
        "shortlist that an earlier plan judged costs no call and does not count."
    )
    consolidate_apply: str = (
        "The id of a group of the last plan to apply. Needs --confirm to write."
    )
    consolidate_decline: str = (
        "The id of a group of the last plan to decline. The job record of its anchor keeps the "
        "id, and the group is not proposed again until its members change. Needs --confirm to write."
    )
    consolidate_confirm: str = "Confirm an apply of --apply or a decline of --decline."
    consolidate_dry_run: str = "Make no request: print the requests a run makes, with placeholders."
    retitle: str = (
        "Shorten the title summary of open items that is over 60 characters, and correct a title "
        "type that the branch types do not list. The job keeps the type and the scope of a listed "
        "type. It writes fix(security) in place of the type security, with no model call, and "
        "comments once on another unlisted type. A Planned item takes the summary of its plan pull "
        "request title and needs no model call; another item gets one model call. The job leaves a "
        "title that a person changed after the last job comment. An item that the job leaves gets "
        "the mark retitle.skipped and one log line with the reason, and the job does not select it "
        "again until its title, body or plan pull request changes. Without --confirm, it prints the "
        "new titles and writes nothing."
    )
    retitle_item: str = (
        "Specific issue number to examine instead of selecting. Retitle examines it when it is "
        "open and its title summary is over the limit or its title type is not listed."
    )
    retitle_limit: str = (
        "Maximum number of items to examine in this run (default: 25). The lowest numbers go first."
    )
    retitle_confirm: str = "Write each new title to GitHub, and a comment on the item."
    retitle_dry_run: str = "Make no request: print the requests a run makes, with placeholders."
    resolve: str = (
        "Find open questions on trusted items, classify them, and record answers and owner-only "
        "questions. Reads the Key questions section, pending person criteria, judge findings, "
        "staged handoffs and trusted comments, and stops cleanly after any write."
    )
    resolve_item: str = "Specific issue number to resolve instead of selecting from the queue."
    resolve_limit: str = "Maximum number of eligible items to process in this run."
    resolve_plan: str = (
        "Read GitHub and classify open questions without writing any comment or record mark."
    )
    resolve_dry_run: str = "Make no request: print the requests a run makes, with placeholders."
    implement: str = (
        "Implement a Staged or Planned item in bounded steps: with --group, run one task group in a "
        "checkout; without it, run the job, which takes items, runs their steps, and opens or "
        "updates the draft pull request. Details: docs/roadmap/implement.md."
    )
    implement_item: str = (
        "The issue number of an item. With --group, the item whose change holds the group. "
        "Without it, the one item the job takes when it is Staged or Planned, ignoring the "
        "filter and the limit."
    )
    implement_group: str = (
        "Run this one task group (the number in the tasks.md of the change) as a step, and not "
        "the job."
    )
    implement_source: str = (
        "Path to a git checkout. For a step it holds the change (default: the current "
        "directory). For the job it is a clone of the repository (default: the model clone)."
    )
    implement_filter: str = (
        "A label filter for the job, in the form family=value, over the families status, "
        "priority, type, value and effort. Repeat the option: the values of one family are "
        "alternatives, and the families all apply."
    )
    implement_limit: str = "Maximum number of items the job takes in this run (default 1)."
    implement_dry_run: str = (
        "Make no request and start no run: print the requests a step or a job makes, with "
        "placeholders."
    )
    implement_plan: str = (
        "Read GitHub and git, and write nothing: print the items the job takes and those it "
        "leaves out. This is the mode when no flag is given."
    )
    implement_confirm: str = (
        "Plan as --plan does, then run the items. It runs steps only when "
        "roadmap.implement.in_runner is true. Outside a runner, with --item, it starts the "
        "runner Job for that item instead; without --item it refuses."
    )
    implement_wait: str = (
        "Outside a runner: follow the Job's log and exit with its exit code. --no-wait prints "
        "the Job's name."
    )
    implement_why: str = (
        "Also list the open items that the filter does not name, each with the family it "
        "misses, under 'Matched no filter'. Without it, the plan does not list them."
    )
    implement_rebase: str = (
        "Rebase the branch onto the tip of the default branch that prepare recorded, before the "
        "first step. --no-rebase skips the rebase, and publish puts the work on the old tip."
    )
    implement_phase: str = (
        "The phase of the run, with --confirm and --item: prepare (the claim, the clone and the "
        "Status, with no code of the pull request), agent (the steps, with no GitHub call), "
        "publish (the patches, the draft and the record), or all (the three in one process)."
    )
    implement_work: str = "Run folder of a phase other than all: state/, work/ and out/."
    stage: str = (
        "Make Ready items Staged: for each item, push a branch with its OpenSpec change in one commit "
        "and open a draft plan pull request. The Service marks the draft ready when its checks pass. "
        "Details: docs/roadmap/stage.md."
    )
    stage_source: str = (
        "Path to a clone of the repository at its default branch. Without it, the job clones "
        "the repository into its own model clone, updates it, and uses it."
    )
    stage_item: str = (
        "Stage the one issue this number names, when it is open and Ready, and ignore the filter "
        "and the limit."
    )
    stage_job_item: str = (
        "Run as the stage Job of the one issue this number names: keep every rule of a round, "
        "plan and write that issue alone, and end with the exit code of the Job (0 result, "
        "1 non-retryable failure, 75 evicted or retryable failure, 143 deadline). Needs --confirm "
        "and no --item. The pod of a Job from CronJob roadmap-stage runs it. Details: docs/roadmap/stage.md."
    )
    stage_filter: str = (
        "A label filter in the form family=value, over the families status, priority, type, "
        "value and effort. Repeat the option: the values of one family are alternatives, and "
        "the families all apply. The default is the setting roadmap.stage.filter."
    )
    stage_limit: str = (
        "Maximum number of items to stage in this run. The default is the setting "
        "roadmap.stage.limit."
    )
    stage_step_tokens: str = (
        "Most tokens that the inputs of one implementation step may hold. The default is the "
        "setting roadmap.stage.step_tokens."
    )
    stage_dry_run: str = (
        "Make no request: print the requests and the git commands that a run makes, with "
        "placeholders."
    )
    stage_plan: str = (
        "Read GitHub and call the model, make no GitHub write and no git write, and keep each plan "
        "that passes the checks as one local file: print the changes that --confirm writes. "
        "--confirm reads that file and asks the model nothing for an item whose input did not "
        "change. This is the mode when no flag is given."
    )
    stage_confirm: str = (
        "Plan as --plan does, then make the writes in git and on GitHub. A kept plan file of an "
        "item goes when the item is staged."
    )
    stage_why: str = (
        "Also list the open items that the filter does not name, each with the family it "
        "misses, under 'Matched no filter'. Without it, the plan does not list them."
    )
    stage_phase: str = (
        "The phase of the stage Job, with --job-item, --confirm and --work: prepare (the reads, "
        "the writes that need no model, and the clone of the stage agent with the dated scaffold), "
        "agent (the stock Coder agent, with no store and no GitHub credential), publish (the "
        "checks, the plan commit, the draft and the record), or all (the stage Job in one process, "
        "with no run folder)."
    )
    stage_work: str = "The run folder of a phase other than all: state/, work/ and out/."
    return_item: str = (
        "Return a leaf item to New with an evidence comment, handing it back to refinement when it "
        "cannot be built as specified or needs a refactor beyond its scope. Refuses trackers "
        "(type/epic or items with sub-issues), whose open sub-issues or related issues should be "
        "worked instead. The item gets the label status/new in place of its other status/* label."
    )
    return_item_arg: str = "The issue or item number to return to New."
    return_comment: str = "Evidence comment explaining why the item cannot be built as specified."
    return_comment_file: str = "Path to file containing the evidence comment."
    return_confirm: str = (
        "Make the writes to GitHub: post the comment and set the Status to New (status/new)."
    )
    return_dry_run: str = (
        "Make no request: print the requests a run makes, in order, with placeholders for "
        "values a read gives."
    )
    claim: str = (
        "Claim an item for an agent or a person with the label owner/agent or owner/human. An "
        "item has one owner. A person can take an item from the Service. The jobs stage and "
        "implement take no item that an agent or a person claimed."
    )
    claim_arg: str = "The issue or item number to claim."
    claim_as: str = "Who claims the item: agent or human."
    claim_confirm: str = "Make the write to GitHub: set the owner label."
    claim_dry_run: str = (
        "Make no request: print the requests a run makes, in order, with placeholders for "
        "values a read gives."
    )
    plan_check: str = (
        "Check a plan pull request: the stage gates without a model, the token size of each task "
        "group, the title, the body, the `Semantic PR title` check and a base spec that moved "
        "since the plan. Details: docs/roadmap/plan-check.md."
    )
    plan_check_arg: str = "The number of the plan pull request to check."
    plan_check_json: str = (
        "Print the problems as a JSON array of objects with path, rule and message."
    )
    plan_check_dry_run: str = (
        "Make no request: print the reads that a run makes, in order, with placeholders."
    )
    plan_recheck: str = (
        "Check each change folder on the default branch again. Each folder gets one result: ok, "
        "rewrite, new-plan, delivered or cleanup, and each refusal names its gate. With --branch, "
        "list the refusals of each gate for the branch and the default branch, and mark each "
        "refusal that the branch adds as a case to review. A folder gets rewrite only when the "
        "mechanical rewrite of the plan fixes it. With --branches, judge the change folder of each "
        "open draft plan pull request whose base is the default branch, and with --confirm, rebase "
        "it, rewrite it, check it and push it once with a lease. The command reads GitHub and git "
        "and calls no model. It writes no file unless you give --confirm. Details: "
        "docs/roadmap/plan-recheck.md."
    )
    plan_recheck_source: str = "The clone of the repository. Without it, the model clone."
    plan_recheck_branch: str = (
        "A ref of the clone, such as HEAD or origin/<branch>. The command judges its change "
        "folders on its own tree and compares them with the default branch."
    )
    plan_recheck_base: str = (
        "A commit, with --branch: make no fetch, read no ref of the default branch, and judge "
        "only the change folders that the branch changes from this commit, with the rules of the "
        "stage plan. The command exits 1 when one of these folders is not ok. The stage agent "
        "runs it on its clone."
    )
    plan_recheck_candidate: str = (
        "The body candidate of the stage agent, with --base: the line '# <summary>', then the "
        "text of the body. The title and the body rules judge the texts that the stage Job "
        "builds from it."
    )
    plan_recheck_issues: str = (
        "An issue listing, a JSON list of issues with the number, the title, the URL and the "
        "state: the command reads the issues from it and opens no store."
    )
    plan_recheck_branches: str = (
        "Judge the change folder of each open draft plan pull request whose base is the default "
        "branch. Without --confirm, it prints the result of each branch and pushes nothing. With "
        "--confirm, it rebases the branch onto the default branch, writes the mechanical rewrite, "
        "checks it and pushes it once with a lease. A branch whose plan the rewrite does not change "
        "gets no rebase and no push, and a conflict or a refused rewrite leaves the branch as it "
        "is. It takes no --branch and no --json."
    )
    plan_recheck_json: str = (
        "Print the folders, the counts and the refusals of each gate as JSON, with the result of "
        "each folder."
    )
    plan_recheck_confirm: str = (
        "Write the rewritten files of each rewrite folder of the default branch to the working "
        "tree of --source, and make no commit. It needs --source, and it writes no file if one "
        "differs from the default branch. With --branches, rebase, rewrite, check and push each "
        "open plan branch whose rewrite changes a file, once, with a lease on the head that the "
        "run read. Review the diff, and open a pull request."
    )
    plan_recheck_dry_run: str = (
        "Make no request: print the reads that a run makes, in order, with placeholders."
    )
    explain: str = (
        "Say, for one issue, whether the refine job, the stage job and the implement job take "
        "it. For each job the answer is yes, or no with the reason of the first rule that "
        "fails: the issue is closed or is no item, the filter, the rules of the job (the "
        "Status, the owner, the stop on record, the plan and the branch), the setting "
        "roadmap.stage.planned_limit, which is a rule of the stage job only, and the limit of "
        "a run. For refine the reason is the wait of the item, such as a question for a person. "
        "For a stopped item it prints the state of the stop from the job record: the class, the "
        "attempts of the stopped step and the action left. "
        "The reasons are the texts of the 'Left out' list of stage --plan and implement "
        "--plan. The command reads "
        "GitHub and git, calls no model and writes nothing. It uses the filter and the limit "
        "that the Service uses for each job. A group over the step budget shows only when an "
        "earlier run recorded it."
    )
    explain_arg: str = "The issue number to explain."
    explain_trace: str = (
        "Print the trace of the last run of the implement job for the issue, oldest event first, "
        "and no verdict. The command reads the one issue, and no clone, and writes nothing."
    )
    explain_json: str = (
        "Print the number and the totals of the last implement run of the issue as a JSON object: "
        "the tokens, the seconds, the repair rounds, the outcome counts and the count of dropped "
        "events. Each total is null when the record holds no trace of a run. The option cannot be "
        "used with --trace."
    )
    explain_source: str = (
        "Path to a clone of the repository. Without it, the command uses the model clone."
    )
    explain_filter: str = (
        "A label filter in the form family=value, for both jobs, over the families status, "
        "priority, type, value and effort. Repeat the option. Without it, each job uses its own "
        "default filter."
    )
    explain_limit: str = (
        "Items a run takes, for both jobs. Without it, each job uses its own limit: the setting "
        "roadmap.stage.limit for stage, and 1 for implement."
    )
    explain_dry_run: str = (
        "Make no request: print the reads that a run makes, in order, with placeholders."
    )
    follow: str = (
        "Show the run of one issue: the trace of the last run of the implement job as the table "
        "of the pull request comment, then the masked tail of the log of the pod of its runner "
        "Job while the Job runs. The command reads the issue once, which is one GitHub request, "
        "and reads the log through the Kubernetes API with the kubeconfig of the caller, which "
        "needs get and list on pods and get on pods/log. It calls no model and writes nothing; "
        "details: docs/ROADMAP_WORKFLOW.md."
    )
    follow_arg: str = "The issue number of the item whose run to show."
    follow_lines: str = "Number of last lines of the log of the pod of the runner Job to print."
    follow_dry_run: str = (
        "Make no request: print the one read that a run makes, with a placeholder."
    )
    eval_implement: str = (
        "Run one step of each fixture of the implement job in a scratch clone of this "
        "repository at the base commit of the fixture, with the chosen model, through the same "
        "step that the Job runs. Then evaluate six properties of the result: the tests it names "
        "pass, no test is deleted or renamed, the diff touches only the paths of the Changes "
        "line of the group, the verification commands of the group pass, no scratch file is in "
        "the diff, and the tasks of the group are ticked. The report lists the properties, the "
        "tokens, the model requests, the tool calls and the wall time of each fixture, and "
        "the property that failed first. A run writes a JSON report under eval/implement of the "
        "data directory. The command reads no GitHub state, writes none and pushes nothing. "
        "A change to the implement prompt or tool set states the score before and after."
    )
    eval_implement_fixture: str = (
        "Run only the fixture with this name. Repeat the option. Without it, run every fixture."
    )
    eval_implement_fixtures: str = (
        "Folder of the fixtures. Without it, the command uses tests/fixtures/roadmap_eval/"
        "implement of this checkout."
    )
    eval_implement_source: str = (
        "Path to the clone of the repository to clone from. It must hold the base commit of "
        "each fixture. Without it, the command uses this checkout."
    )
    eval_implement_model: str = (
        "Model for the step, in place of the model of the task ai.tasks.implement."
    )
    eval_implement_json: str = "Print the report as JSON."
    eval_implement_dry_run: str = (
        "Make no request: list the fixtures and the model requests of the steps. Nothing is "
        "cloned and no model runs."
    )
    eval_implement_check_only: str = (
        "Make no model call: evaluate the four properties that a diff decides on each recorded "
        "result of each fixture, and exit 1 when a result fails other properties than its "
        "record says. This is the offline mode."
    )
    eval_implement_run_commands: str = (
        "With --check-only: clone the base, apply each recorded diff and run the two properties "
        "that run commands."
    )
    eval_implement_no_tools: str = (
        "Run the selected fixtures with the remote MCP tools of the step off. "
        "Run the same model with and without this option to compare the two scores."
    )
    eval_harbor_app: str = (
        "Export an implement eval fixture as a Harbor task, and run the trials of one task with "
        "the Harbor command line. Harbor (harbor-framework/harbor) runs one agent on one task in "
        "a container N times and reports the reward of each trial, so the numbers compare with "
        "those of another harness. Both commands are on demand and no part of `devops ci`, and "
        "the harbor program and the Docker engine go through the process seam."
    )
    eval_harbor_export: str = (
        "Write one Harbor task folder for each chosen fixture: instruction.md, the environment "
        "Dockerfile, tests/test.sh and task.toml. The instruction holds the issue and the plan of "
        "the fixture, and the test script writes the reward of a trial. A fixture that lacks its "
        "issue text, a plan file or a test command is refused."
    )
    eval_harbor_fixture: str = (
        "Export only the fixture with this name. Repeat the option. Without it, export every "
        "fixture."
    )
    eval_harbor_fixtures: str = (
        "Folder of the fixtures. Without it, the command uses tests/fixtures/roadmap_eval/"
        "implement of this checkout."
    )
    eval_harbor_out: str = (
        "Folder of the task folders. Without it, the command writes them under eval/harbor/tasks "
        "of the data directory."
    )
    eval_harbor_timeout: str = (
        "Time limit of one trial in seconds, written into the task configuration. The default is "
        "600."
    )
    eval_harbor_json: str = "Print the report as JSON."
    eval_harbor_export_dry_run: str = (
        "Write no file: list the task folders that an export would write."
    )
    eval_harbor_run: str = (
        "Run N trials of one Harbor task folder with the harbor program, read the reward and the "
        "cost of each trial, and write the pass rate, the trial count and the total cost as "
        "result.json under eval/harbor of the data directory. A trial with no reward or no cost "
        "is refused."
    )
    eval_harbor_task: str = "Folder of the Harbor task to run."
    eval_harbor_trials: str = "Number of trials of the task. The default is 1."
    eval_harbor_agent: str = (
        "Agent that Harbor runs, by its import path (`module.path:ClassName`). The default is "
        "the Coder harness of the Service."
    )
    eval_harbor_model: str = "Model of the agent. The default is devops-coder."
    eval_harbor_provider: str = (
        "Sandbox provider of the trial. The default is docker, the Docker engine of the "
        "workstation."
    )
    eval_harbor_run_dry_run: str = (
        "Start no program: print the harbor command that a run would start, with a placeholder "
        "for the folder of its job."
    )
    inbox: str = (
        "List what waits for a person in each repository of service.repos, or in the one that "
        "--repo names. Each line has its number, its age and the step that clears it, the line "
        "of a stopped item names the class and the action left, and an old wait is marked. It "
        "reads GitHub, calls no model and writes nothing; details: docs/roadmap/inbox.md."
    )
    inbox_kind: str = (
        "List only the lines of one class, such as refine, split, alternatives, failed, draft or "
        "owner. The counts of every class stay complete."
    )
    inbox_dry_run: str = (
        "Make no request: print the reads that a run makes, in order, with placeholders."
    )
    registries: str = (
        "List each module-level REGISTRY_COUNTS entry of the test modules with its token, its "
        "kind, its target path and its source path:line. It warns on a length ratchet and on a "
        "limit tuple that no declaration of the module covers, and on a declaration that is no "
        "plain literal, and it exits 1 on a finding. It reads each module with ast, imports no "
        "test module and writes nothing."
    )
    registries_path: str = (
        "The checkout whose tests folder the audit reads (default: the repository root of the "
        "current folder)."
    )
    repair: str = (
        "Find the items that a placeholder reply of a model stalled. A returned item goes back "
        "to Ready. A stub refine item loses its stub section and its refine block. An item that "
        "a person set or answered stays as it is. This command reads GitHub and calls no model. "
        "It writes only with --confirm. Details: docs/roadmap/repair.md."
    )
    repair_dry_run: str = (
        "Make no request: print the requests that a run makes, in order, with placeholders."
    )
    repair_confirm: str = (
        "Make the writes to GitHub: set the Status of a returned item to Ready, and strip the "
        "section and clear the refine block of a stub item."
    )
    finding_issues: str = (
        "Reconcile finding groups against fingerprint-marked GitHub issues: file new issues "
        "through intake, update bodies on finding changes, and close after two clean runs."
    )
    finding_issues_file: str = "Path to a JSON file containing finding groups to reconcile."
    finding_issues_job: str = (
        "Job name scoping which marked issues participate in clean-run closes."
    )
    finding_issues_commit: str = "Commit SHA or reference named in clean-run close comments."
    finding_issues_last_run: str = "ISO-8601 timestamp of the prior run for soft-cap checks."
    finding_issues_dry_run: str = (
        "Make no GitHub request: print the planned reads and conditional writes."
    )
    finding_issues_plan: str = (
        "Read GitHub with one search, print planned creates, edits, and closes, and write nothing."
    )
    finding_issues_confirm: str = "Apply planned creates, body edits, comments, and closes."
    pause: str = (
        "Pause new Service runner Jobs in `valkey-roadmap` until a future UTC timestamp (#7454)."
    )
    pause_until: str = "UTC ISO-8601 end time for the maintenance pause, e.g. 2026-11-27T18:00:00Z."
    pause_dry_run: str = "Print the Valkey pause write plan without contacting Valkey."
    resume: str = (
        "Clear the Service maintenance pause key so Service polling resumes launching Jobs (#7454)."
    )
    resume_dry_run: str = "Print the Valkey resume unlink plan without contacting Valkey."
    release: str = (
        "Release an item: remove its owner/* label, whoever holds it. No job removes the claim "
        "of an agent or a person."
    )
    release_arg: str = "The issue or item number to release."
    release_confirm: str = "Make the write to GitHub: remove the owner label."
    review_app: str = (
        "Review a version range or a period of a repository: the facts of the window, each with "
        "its source, its query and the time of its read."
    )
    review_run: str = (
        "Read the git facts of one window from the checkout of the working directory and write "
        "data.json and its JSON Schema. The window is half-open: the base commit and the start "
        "time are out, and the head commit and the end time are in. A tag becomes its commit. A "
        "time becomes the last first-parent commit of the default branch at or before it. Each "
        "time is in UTC before any compare. The facts are the commits and their types, the net "
        "change and the churn with the generated files apart, the release tags, the hot files "
        "with their renames followed, and the complexity of the hottest files (lizard, the extra "
        "review). Then the command reads each fact of the catalog (catalog.yaml) at the end of "
        "the window: the issue listing, GitHub releases, Actions runs and code-scanning alerts, "
        "Prometheus (prometheus.url), Loki (loki.url) and OpenSpec. A source past its retention "
        "gives expired, an unset setting gives skipped and a failed read gives error, never 0. "
        "data.json also lists the facts that must agree and do not."
    )
    review_version: str = (
        "Two version tags as A..B. The commits after A up to B, and the tags created after A up "
        "to B."
    )
    review_since: str = (
        "The start time, in ISO 8601, with --until. A time with no offset is in UTC."
    )
    review_until: str = "The end time, in ISO 8601, with --since. A time with no offset is in UTC."
    review_week: str = "One ISO week as YYYY-Www, from Monday 00:00 UTC to the next Monday."
    review_last: str = "The days up to now as Nd, such as 7d, from the start of this minute."
    review_repo: str = (
        "The repository as owner/name (default: the origin of the checkout). It must be the "
        "origin of the checkout."
    )
    review_ref: str = (
        "Branch or ref for the readiness report (reads file checks at that ref instead of the "
        "default branch)."
    )
    review_out: str = (
        "The folder of data.json (default: project-review/<owner>/<name>/<window id> under the "
        "data directory)."
    )
    review_json: str = "Print data.json to standard output."
    review_dry_run: str = (
        "Start no program and send no request: print the git commands that a run starts, then "
        "the shared reads, then each fact of the catalog with its reader kind and its query, "
        "with placeholders, or list each repository of service.repos with sections and conditions "
        "when no window is given."
    )


@dataclass(frozen=True)
class ReviewCommandHelp:
    app: str = "AI-powered code review and security audits."
    path_cmd: str = "Review local files or directory changes."
    branch_cmd: str = "Review diff between branches."
    pr_cmd: str = "Review a GitHub Pull Request."
    findings: str = "Manage and update review findings."
    stats: str = "Show review sessions and findings statistics."
    benchmark: str = "Review the same files several times and report median time, LLM calls, tokens and backend busy share per stage."
    benchmark_targets: str = (
        "File(s) or directory(ies) to review on every run; keep them fixed to compare benchmarks."
    )
    benchmark_runs: str = "Number of reviews to run; the report takes medians across them."
    score_sessions: str = "Review session directories to score."
    score_labels: str = (
        "Label file: the labelled inputs, the row map of each mapped session and the labels, "
        "such as tests/fixtures/review_labels/labels.json."
    )
    score_materialise_golden: str = (
        "Write the label file's golden set into this directory as a git repository with one "
        "fixed commit, for a path review, and list the defects no tool can express. Takes no "
        "sessions."
    )
    corpus: str = "Synthetic defect corpora: inject known defects into clean files and score reviews against them."
    corpus_generate: str = (
        "Copy source files with one known defect injected into each, and record where."
    )
    corpus_score: str = "Score one arm of reviews of a corpus: which injected defects each run found, and what verification kept."
    corpus_source: str = "Clean file(s) or directory(ies) to inject defects into; each becomes a folder of the corpus."
    corpus_out: str = (
        "Corpus directory to create (default: corpora/<source>-<seed> under the reviews directory)."
    )
    corpus_seed: str = (
        "Seed choosing each file's defect; the same seed and files give the same corpus."
    )
    corpus_template: str = "Defect template to inject (repeatable; default: all)."
    corpus_dir: str = "Corpus directory created by `devops review corpus generate`."
    corpus_session: str = "Review session to score (repeatable; default: the latest review of the corpus). The sessions must have run the same review prompts."
    corpus_runs: str = "Score the latest N reviews of the corpus together as one arm: how many runs found each injection, and each figure's mean and range across the runs. Refused with --session."
    samples: str = "Open-source sample repositories pinned by commit, across languages and infrastructure formats."
    samples_list: str = "List the sample catalog: category, languages, licence, pinned commit and paths, and whether each is fetched."
    samples_fetch: str = "Fetch samples at their pinned commits into the samples data directory, verifying commit, licence and paths."
    samples_names: str = "Sample(s) to fetch (default: every sample, or every one in --category)."
    samples_category: str = "Only samples of this category (repeatable)."
    samples_validate: str = (
        "Run devops ai tooling over fetched samples and save a JSON report per category."
    )
    samples_validate_names: str = (
        "Sample(s) to validate (default: every sample, or every one in --category)."
    )
    samples_review: str = "Also review each category's synthetic defect corpus and score it (calls the configured LLM)."
    templates: str = "Inspect synthetic defect templates and sweep them over sample repositories for well-formedness."
    templates_list: str = (
        "List registered synthetic defect templates and their supported languages."
    )
    templates_check: str = "Sweep synthetic defect templates over fetched samples, validating syntax and comment isolation."
    templates_names: str = (
        "Specific defect template(s) to check (default: all registered templates)."
    )
    templates_save: str = "Save sweep results into the evaluation run store (default: true)."
    rules: str = "Verify and lock devops-cli's Semgrep review rule pack, and cache Semgrep registry rulesets."
    rules_test: str = (
        "Run `semgrep --test` on the review rule pack and write or check `rules.lock`."
    )
    rules_dir: str = (
        "Rule pack directory containing `<rule>.yaml`, `<rule>.test.yaml`, and `rules.lock`."
    )
    rules_check: str = "Verify that `rules.lock` matches the tested rules, without writing it."
    rules_fetch_ruleset: str = (
        "Registry id of the ruleset: `p/<pack>`, `r/<rule id>` or `s/<snippet>`."
    )
    fetch_databases_cmd: str = (
        "Fetch the osv-scanner and Trivy databases that a review binds read-only. The sandbox "
        "of a review has no network, so this is the one step that fetches them. Run it again "
        "when a review reports a coverage gap that names it."
    )
    fetch_databases_path: str = (
        "The tree whose lockfiles name the osv-scanner ecosystems to fetch. Trivy needs no tree."
    )
    export_feedback: str = "Export review findings to structured feedback files."
    intake_cmd: str = (
        "Hand the qualifying findings of a session on merged code to roadmap intake, one "
        "candidate for each finding. A finding that an issue already carries is left out."
    )
    intake_repo: str = (
        "Repository to file the items in, as owner/name (default: the origin of this checkout)."
    )
    intake_dry_run: str = (
        "Make no request and call no model: print the candidates, the issue search and the "
        "requests intake makes for each candidate."
    )
    intake_plan: str = (
        "Read GitHub and call the model for each candidate, and write nothing. The default."
    )
    intake_confirm: str = "File and place each candidate as roadmap intake does."
    patch_cmd: str = "Inspect or apply suggested remediation patches from review findings."
    target_path: str = "File(s) or directory(ies) to review."
    target_branch: str = "Branch to review (default: current branch)."
    pr_number: str = "Pull request number."
    post_pr: str = (
        "Post the review as one comment on the GitHub PR for its head commit. A rerun on the "
        "same head edits that comment, and a new head gets a new comment."
    )
    summary: str = "Has no effect: every review runs the staged pipeline, which does not read it."
    session: str = "Session ID or substring (default: latest)."
    status_filter: str = "Filter by status: VERIFIED | UNVERIFIED | INVALIDATED | MITIGATED."
    unverified: str = "Show unverified findings only."
    invalidated: str = (
        "Show INVALIDATED findings only; add --candidates to look among every finding the "
        "review raised."
    )
    verified: str = "Show verified findings only."
    candidates: str = "List candidates.json: every finding the review raised, reported or not."
    finding_index: str = (
        "Number `review findings` shows for the finding: its place in findings.json, whatever "
        "filter the list applied."
    )
    title_match: str = "Substring of exactly one finding title in findings.json."
    candidate_index: str = (
        "Number `review findings --candidates` shows; a VERIFIED or MITIGATED verdict moves the "
        "candidate into findings.json."
    )
    status_target: str = (
        "Verdict to record (required): VERIFIED | INVALIDATED | MITIGATED | UNVERIFIED."
    )
    reason: str = "Explanation or justification for the status change."
    reviews_dir: str = "Directory containing review sessions."
    output_feedback: str = (
        "JSONL dataset to append to (default: the configured data.feedback_dataset_path)."
    )
    status_export: str = "Finding status to export: INVALIDATED, VERIFIED, MITIGATED, or ALL."
    explain_review: str = "Explain the review stages, severity levels and terms."
    no_pre_analysis: str = "Disable pre-analysis and metadata refresh."
    pre_analysis_only: str = "Run pre-analysis only and skip subsequent stages."
    no_static_scan: str = "Disable the static scan: the security analyzers and the Ruff, mypy and complexity evidence."
    static_scan_only: str = "Run static scanning only and skip subsequent stages."
    no_group_analysis: str = "Disable model-driven group analysis."
    no_reporting: str = "Disable consolidated report generation; the review keeps no session."
    reporting_only: str = "Run report generation only."
    append_cache: str = "Append cached response to the LLM prompt as context instead of using it directly as the final response."
    no_cache: str = "Bypass LLM response cache and force fresh inference."
    force_review: str = "Force fresh review execution without cache."
    details: str = "Display full finding descriptions and fix recommendations."
    severity_filter: str = (
        "Show only findings of this severity: CRITICAL, HIGH, MEDIUM, LOW or INFO (repeatable)."
    )
    full_output: str = (
        "Print the whole report to the terminal: every finding with its details, every "
        "dependency and every network reference. By default the terminal lists CRITICAL to "
        "MEDIUM findings, with details for CRITICAL and HIGH, and gives LOW and INFO findings, "
        "dependencies and network references one line each that points at review.md."
    )
    concurrency: str = (
        "Max concurrent workers for parallel review. Through the gateway it is capped at the "
        "gateway's backend slots."
    )
    parallel: str = "Execute multi-file review stages concurrently using async worker pool."
    logfire: str = (
        "Turn the local Logfire SDK on or off for the agent spans. Its spans go to the "
        "collector, never to Logfire's cloud."
    )


@dataclass(frozen=True)
class ScanCommandHelp:
    app: str = "Security scanner suite: Trivy, Gitleaks, Semgrep, Kubeconform."
    trivy: str = "Run Trivy security scan."
    gitleaks: str = "Run Gitleaks secret detection scan."
    semgrep: str = "Run Semgrep static analysis."
    kubeconform: str = "Run Kubeconform Kubernetes manifest validation."
    kubelinter: str = "Run KubeLinter security audit on Kubernetes manifests."
    pluto: str = "Run Pluto Kubernetes deprecated API check."
    polaris: str = "Run Polaris Kubernetes cluster audit."
    target: str = "Target directory, file, or repository to scan."
    target_secrets: str = "Target directory or file to scan for secrets."
    target_workflows: str = (
        "Directory of GitHub Actions workflows and actions to audit with zizmor."
    )
    target_semgrep: str = "Target directory or file to scan with Semgrep AST rules."
    scan_type: str = "Trivy scan mode: fs, image, config, repo. The config mode scans IaC files for misconfigurations."
    severity: str = "Comma-separated severity levels to include."
    semgrep_config: str = (
        "Semgrep ruleset config: a local path, or a registry id such as p/default. The scan reads "
        "a registry id from the ruleset that `devops review rules fetch` cached. The rule pack of "
        "devops-cli runs with it."
    )
    complexity: str = "Run AST-based cyclomatic complexity analysis. Ruff's PLR1702 caps nesting."
    sbom: str = "Generate Software Bill of Materials (SBOM) in CycloneDX, SPDX, or JSON format."
    target_complexity: str = "Target directory or Python file to analyze for complexity."
    max_complexity: str = "Maximum acceptable cyclomatic complexity per function (default 10)."
    sbom_format: str = "SBOM format output (cyclonedx, spdx, json)."
    sbom_output: str = "Destination file path for generated SBOM document."
    aibom: str = "Generate AI Bill of Materials (AIBOM) with model licenses and hardware estimates."
    target_aibom: str = "Target directory or model repository to analyze for AI models and AIBOM."
    aibom_format: str = "AIBOM format output (cyclonedx, json)."
    aibom_output: str = "Destination file path for generated AIBOM manifest."
    report: str = (
        "Run every registered scanner, deduplicate and correlate findings across tools, "
        "and report or export them as SARIF."
    )
    target_report: str = "Target directory or file to scan with all registered scanners."
    scanners: str = "Limit the run to these scanners (repeatable). Defaults to all registered."
    skip_scanners: str = "Skip these scanners (repeatable or comma-separated)."
    sarif_output: str = "Write findings to this path as a SARIF 2.1.0 document."
    sarif_import: str = "SARIF document to ingest, from this or any other SARIF-emitting tool."
    min_severity: str = "Drop findings below this severity (CRITICAL|HIGH|MEDIUM|LOW|INFO)."
    target_injection: str = (
        "Target file or directory to scan for prompt-injection smuggling vectors."
    )
    fail_on: str = "Exit non-zero when a finding at or above this severity is reported."


@dataclass(frozen=True)
class TelemetryCommandHelp:
    app: str = "OpenTelemetry tracing, metrics, and Tempo observability."
    status: str = "Show telemetry collector connectivity and service configuration."
    connect: str = (
        "Find the cluster's OpenTelemetry collector, check it answers, and send telemetry there."
    )
    connect_context: str = (
        "Kubernetes context of the cluster running the collector (default: current)."
    )
    connect_namespace: str = "Namespace of the collector service."
    connect_service: str = "Name of the collector service."
    connect_save: str = "Save the endpoint as telemetry.endpoint (default) or only check it."
    test_span: str = "Emit a synthetic test span to verify Tempo tracing collector."
    span_name: str = "Name for test span."
    profile: str = (
        "Display terminal-rendered waterfall breakdown and latency heatmap of OpenTelemetry spans."
    )
    command_to_profile: str = (
        "devops-cli command line to run and profile; its first word must be 'devops' "
        "(e.g. 'devops k8s contexts'), and any other program is refused."
    )
    trace_id: str = "Trace ID to read from Tempo and show, instead of running a command."
    logfire: str = "Display the status of the Logfire bridge."
    semconv: str = "The GenAI semantic conventions that LLM span attributes are checked against."
    semconv_commit: str = (
        "Full 40-character commit SHA of open-telemetry/semantic-conventions-genai to resolve."
    )
    usage_errors: str = "Rank CLI usage errors and assign fix proposal classes."
    usage_errors_since: str = (
        "Start of window as a duration (e.g. '7d', '24h') or ISO-8601 UTC timestamp."
    )
    usage_errors_until: str = "End of window as an ISO-8601 UTC timestamp (default: now)."
    usage_errors_caller: str = "Filter records by caller: agent, person, ci, mcp, or all."
    usage_errors_source: str = "Read records from the local JSONL ledger or Loki."
    usage_errors_limit: str = "Maximum number of ranked groups to print."


@dataclass(frozen=True)
class TLSCommandHelp:
    app: str = "Generate and manage homelab TLS certificates and CAs."
    generate_ca: str = "Generate a self-signed Root CA certificate."
    generate_cert: str = "Generate a TLS leaf certificate signed by a CA."
    inspect: str = "Inspect TLS certificate metadata and expiration."
    verify: str = "Verify certificate chain against CA."
    bundle: str = "Generate full homelab TLS certificate bundle."
    k8s_secret: str = "Create Kubernetes TLS secret in cluster namespaces."
    output_dir: str = "Directory to save certificate and key files."
    common_name: str = "Common Name for the certificate (e.g. *.example.internal)."
    organization: str = "Organization name."
    country: str = "2-letter country code."
    validity_days: str = "Validity period in days."
    key_size: str = "RSA key size in bits (2048 or 4096)."
    overwrite: str = "Overwrite existing files."
    san: str = "Subject Alternative Names (DNS names or IP addresses)."
    ca_cert: str = "Path to signing CA certificate (ca.crt)."
    ca_key: str = "Path to signing CA private key (ca.key)."
    domain: str = "Additional custom domains to include in SANs."
    ip: str = "Additional custom IP addresses to include in SANs."
    cert_file: str = "Path to X.509 certificate file (.crt or .pem)."
    leaf_cert: str = "Path to leaf certificate file (.crt or .pem)."
    tls_dir: str = "Directory with generated TLS certificates."
    target_dir: str = "Directory with generated TLS certificates."
    secret_name: str = "Kubernetes TLS secret name to create."


@dataclass(frozen=True)
class ConfigCommandHelp:
    app: str = "Show, set, get, or initialize CLI configuration."
    show: str = "Display current configuration settings."
    get: str = "Get a specific configuration value."
    set_cmd: str = "Set a configuration value (stored in config file or OS Keyring)."
    init_cmd: str = "Interactive configuration wizard."
    audit_keys: str = (
        "Audit OS Keyring token health, backend status, and zero-plaintext secret compliance."
    )
    key: str = "Dotted config key, e.g. github.default_org."
    value: str = (
        "Value to set. Omit it for a credential to type it at a hidden prompt, "
        "keeping it out of the shell history and the process list. The prompt reads one line, "
        "so a multi-line credential comes from --from-file."
    )
    from_file: str = (
        "Read the credential from this file, or from stdin to its end when the path is -. "
        "Every line and the last newline stay as the input has them, and the value never shows "
        "in the output."
    )
    generate: str = (
        "Make the value with the generator that the cluster Secret table declares for this "
        "credential, and store it in the OS keyring. The command prints the kind and the "
        "length of the value, never the value itself."
    )
    rotate: str = (
        "With --generate, replace a value that the OS keyring already holds. Without "
        "--generate it is a usage error."
    )
    export_env: str = "Print environment variables as shell export statements."
    json_env: str = "Print environment variables as JSON."
    secret_key: str = "Dotted secret key, e.g. grafana.token."
    secret_token: str = "Secret token string."
    destination: str = "Destination Syslog or HTTP URL."


@dataclass(frozen=True)
class OpenSpecCommandHelp:
    app: str = (
        "Check the OpenSpec change folders, regenerate the agent skills and archive a change."
    )
    check: str = (
        "Run the OpenSpec gate: validate every change and archived change, render the "
        "instructions every agent reads, and find a requirement that two changes rewrite. Exits "
        "1 on any problem."
    )
    regenerate: str = (
        "Rewrite the committed OpenSpec skills with `openspec update --force` under an isolated "
        "configuration, so no developer's own profile decides what is written."
    )
    archive: str = (
        "Archive a change with `openspec archive <change> --yes`, then run `openspec validate "
        "--all --strict`. Both runs use an isolated configuration with telemetry off. The command "
        "exits 1 when a run fails, or when the archive leaves the change folder in place or makes "
        "no archive folder. A failed archive skips the validation. With --dry-run, it lists "
        "the two commands and runs none."
    )
    archive_change: str = "Name of the change folder under openspec/changes, as <issue>-<slug>."
    new: str = "Create an OpenSpec change folder in project form for an issue."
    new_issue: str = "Issue number to scaffold."
    new_title: str = "Issue title: Conventional Commit type and summary."
    new_paths: str = "File or directory path the change touches (repeatable)."
    new_capability: str = (
        "Capability name and optional requirement, as CAPABILITY[:REQUIREMENT] (repeatable)."
    )


@dataclass(frozen=True)
class NewCommandHelp:
    app: str = "Write the files of a new command or a new test in project form."
    command: str = (
        "Add a command to a group that exists: its function, its help and message entries, and a "
        "failing test. The command writes over no file and prints the steps that stay manual. "
        "The page of the group is docs/commands/<group>.md."
    )
    command_group: str = "Name of the group module under src/devops_cli/commands."
    command_name: str = "Name of the new command, in lower case with hyphens."
    test: str = (
        "Write the test file of a module of src/devops_cli at its mirror path under tests, with "
        "the fixtures of the edges the module reaches. The command writes over no file. The page "
        "is docs/TESTING.md."
    )
    test_module: str = "Path of the source module, such as src/devops_cli/config/constants.py."


@dataclass(frozen=True)
class BenchmarkCommandHelp:
    app: str = "Benchmark, evaluate, and peer-grade candidate AI models across engineering tasks."
    models: str = (
        "Comma-separated candidate models (e.g. 'qwen2.5:0.5b,llama3.1:8b@http://gpu2:11434'). "
        "A model@url runs on that server, which gets the AI key only when it is the configured "
        "api_base_url, gateway_url or provider API. The output and the reports name it "
        "model@host[:port]. The MCP tool refuses a model@url."
    )
    ollama_urls: str = (
        "Comma-separated Ollama server URLs for concurrent execution "
        "(e.g. 'http://node1:11434,http://node2:11434'). The output and the reports name each "
        "server by host[:port]. The userinfo of a URL goes only to that server."
    )
    tasks: str = "Filter specific task categories or IDs (e.g. 'security,kubernetes')."
    workers: str = "Number of concurrent model server workers (default: automatic per model count)."
    test_doc: str = "Path to large test document for in-memory tokenization and section retrieval."
    code_dir: str = (
        "Path to a source directory whose code chunks are the embedding corpus, each queried by "
        "its path (relative to the directory) and its symbol names, in place of --document."
    )
    samples: str = "Number of document sections or code chunks to run retrieval queries for."
    mode: str = "Benchmark mode: 'auto', 'chat', 'embedding'."
    explain: str = "Explain benchmark metrics, terminology, and mathematical formulas."


@dataclass(frozen=True)
class AnalyzeCommandHelp:
    app: str = (
        "Analyze codebases and create/update structured metadata files under .data/analysis/."
    )
    path_cmd: str = "Analyze file or directory codebase structure."
    branch_cmd: str = "Analyze modified files between git branches."
    pr_cmd: str = "Analyze modified files in a GitHub Pull Request."
    target: str = "File or directory path to analyze."
    target_branch: str = "Branch to analyze (default: active branch)."
    pr_number: str = "GitHub PR number to analyze."
    enhanced: str = "Generate AI-enhanced metadata (pseudocode, complexity, last_updated)."
    force: str = "Regenerate all enhanced metadata fields regardless of last_* timestamps."
    explain: str = "Explain static code analysis metrics and terminology."


@dataclass(frozen=True)
class PrometheusCommandHelp:
    app: str = "Prometheus metrics querying and analysis."
    anomaly_threshold: str = "Z-score threshold before a sample is reported as anomalous."
    query: str = "Execute an instant PromQL query."
    query_range: str = "Execute a range PromQL query."
    expr: str = "PromQL expression."
    eval_time: str = "Evaluation time (RFC3339 or Unix)."
    start_time: str = "Start: duration ago (e.g. 1h) or Unix ts."
    end_time: str = "Query range end timestamp or relative duration."
    step: str = "Query resolution step interval."
    time_at: str = "Evaluation timestamp for instant vector query."
    rules: str = "Inspect Prometheus recording and alerting rules."
    targets: str = "Inspect active Prometheus scrape targets."


@dataclass(frozen=True)
class RAGCommandHelp:
    app: str = "Manage RAG vector embeddings, indexing, and semantic search (Qdrant)."
    index: str = "Index codebase files into Qdrant vector database."
    index_kb: str = "Index DevOps CLI Knowledge Base into Qdrant."
    search: str = "Search indexed codebase using semantic similarity."
    collections: str = "List Qdrant vector collections and metrics."
    clear: str = "Clear a Qdrant vector collection."
    reset_cache: str = "Reset local RAG indexing cache."
    target: str = "Directory or file to index into vector store."
    project: str = "Project / repository name override."
    include_kb: str = "Keep CLI compatibility; knowledge base docs come from the repository tree."
    collection: str = "Target collection override."
    query: str = "Natural language query or code search term."
    category: str = "Filter by category (code, docs, topics, tasks)."
    top_k: str = "Number of results to return. The default is the `ai.rag.top_k` setting."
    min_score: str = (
        "Minimum similarity score (0.0 - 1.0). The default is the `ai.rag.score_threshold` setting."
    )
    file_filter: str = "Filter by filepath glob pattern."
    explain: str = "Explain RAG vector embeddings, Qdrant indexing, and terminology."
    drift: str = "Detect staleness and drift between the working tree and the Qdrant vector index."
    auto_sync: str = "Automatically re-index stale and newly added files."
    fail_on_drift: str = "Exit with code 1 if index drift or git commit divergence is detected."
    ingest: str = "Index managed git repositories into the RAG vector collection."
    repo: str = "Managed repository in owner/name form to ingest. Repeat to specify more than one repository."


@dataclass(frozen=True)
class TestCommandHelp:
    app: str = "Test suite orchestration, git-diff aware test selector, and load testing."
    run: str = "Execute pytest test suite with optional git-diff aware test selection."
    load: str = "Execute developer-centric load and latency tests against services using k6."
    script_path: str = "Path to k6 JavaScript test script or endpoint definition."
    vus: str = "Number of concurrent virtual users (VUs)."
    duration: str = "Test execution duration (e.g. 30s, 1m)."
    summary_export: str = "Path to export JSON summary metrics."
    changed: str = "Run only tests related to files modified in git working tree or current branch."
    coverage: str = "Run with code coverage analysis."
    fail_fast: str = "Stop immediately on the first test failure."
    verbose: str = "Enable verbose pytest output (-vv)."
    timeout: str = "Seconds the pytest subprocess may run before the command stops it."
    dry_run: str = "Simulate test execution."
    profile_memory: str = (
        "Deterministic async memory and connection pool profiler using tracemalloc."
    )
    profile_target: str = (
        "Target workload: 'http-pool', 'fastmcp', or importable 'module:function'."
    )
    profile_iterations: str = "Number of iterations to execute during profiling."
    profile_top: str = "Number of top memory allocation lines to display."
    profile_max_peak_mb: str = "Maximum acceptable peak memory threshold in megabytes."
    profile_fail_on_leak: str = "Exit with non-zero status if socket leaks are detected."
    profile_output: str = "File path to export structured memory profiling report."
    json: str = "Format report output as JSON."


@dataclass(frozen=True)
class PipelineCommandHelp:
    app: str = "Programmable containerized pipeline execution (Dagger)."
    run: str = "Execute reproducible, containerized developer pipelines with Dagger."
    pipeline_path: str = "Path to Dagger module directory or pipeline script."
    function_name: str = "Target pipeline function to call."
    args: str = "Arguments to forward to the pipeline execution."


@dataclass(frozen=True)
class DashboardCommandHelp:
    app: str = "Interactive terminal UI dashboard for workstation situational awareness."
    summary: str = "Print static summary panels and exit instead of starting full-screen TUI."
    refresh_interval: str = "Auto-refresh interval in seconds for live dashboard updates."
    tab: str = "Initial tab to activate (1=docker, 2=telemetry, 3=valkey)."
    dry_run: str = "Simulate dashboard launch and print static summary."


@dataclass(frozen=True)
class SandboxCommandHelp:
    app: str = "Isolated workload sandbox container lifecycle engine."
    deploy: str = "Deploy an isolated background container sandbox with security containment."
    status: str = "Inspect status of deployed sandbox containers."
    stop: str = "Gracefully stop and tear down a sandbox container."
    exec_cmd: str = "Execute a command inside an active sandbox container."
    image: str = (
        "Container image for the sandbox workload. Default: the slim image of the Python that "
        "runs devops."
    )
    python_image: str = (
        "Docker container image to execute within. Default: the slim image of the Python that "
        "runs devops."
    )
    name: str = "Friendly identifier name for the sandbox instance."
    port: str = "Container port(s) to dynamically expose on available host ports."
    workspace: str = "Host workspace path to mount into container /workspace."
    memory: str = "Memory limit for the container (e.g. 512m, 2g)."
    cpus: str = "CPU quota limit for the container (e.g. 1.0, 2.0)."
    read_only: str = "Mount root filesystem as read-only with a tmpfs /tmp."
    network: str = "Docker network mode (bridge | host | none)."
    env: str = "Environment variable in KEY=VALUE format."
    seccomp_profile: str = (
        "Seccomp profile file for the container, in the JSON format of `docker --security-opt "
        "seccomp=<file>`, in place of the engine's default profile. Its defaultAction must refuse "
        "the system calls that it does not name."
    )
    instance_id: str = "Unique instance ID or name of the sandbox."
    all_instances: str = "Apply operation across all registered sandbox instances."
    timeout: str = "Graceful stop timeout in seconds before SIGKILL."
    workdir: str = "Working directory inside the container for command execution."
    json_output: str = "Output details in structured JSON format."
    probe: str = "Probe endpoint readiness and service health across network protocols."
    probe_protocol: str = "Network protocol(s) to probe (tcp, http, openapi, grpc)."
    probe_path: str = "HTTP request path(s) to probe for readiness."
    probe_expected_status: str = "Expected HTTP response status code(s)."
    probe_regex: str = "Regex pattern to assert against HTTP response body."
    probe_latency_sla: str = "Maximum acceptable response latency budget in milliseconds."
    metrics: str = "Capture real-time cgroup v2 metrics and scrape Prometheus application metrics."
    metrics_endpoint: str = "Prometheus metrics scrape path (default /metrics)."
    metrics_timeout: str = "HTTP timeout in seconds for Prometheus metrics scraping (default: 5.0)."
    warn_memory_pct: str = "Warning threshold percentage for container memory consumption."
    warn_cpu_pct: str = "Warning threshold percentage for container CPU utilization."
    latency_sla_ms: str = (
        "Maximum acceptable average HTTP request latency SLA in milliseconds (disabled by default)."
    )
    traces: str = (
        "Visualize distributed trace waterfall and cross-service latency for sandbox workloads."
    )
    trace_id: str = "Specific OpenTelemetry trace ID to retrieve and visualize."
    last_trace: str = "Visualize spans for the most recently executed trace."
    probe_before_trace: str = (
        "Execute an endpoint health probe before visualizing the resulting trace."
    )
    tempo_url: str = "Override Tempo HTTP API endpoint (default: http://localhost:3200)."
    logs: str = "Stream stdout/stderr container logs with automated panic and crash detection."
    follow: str = "Follow log output continuously in live stream mode."
    tail: str = "Number of lines to show from the end of the logs (default: 100)."
    timestamps: str = "Show timestamps in log output."
    detect_panics: str = "Automatically detect panics, stacktraces, and segfaults."
    incident_dir: str = "Directory path to persist structured panic incident records."


class CloudflareCommandHelp:
    app: str = "Cloudflare Zero Trust tunnels and DNS management."
    status: str = "Verify API token authentication and inspect zone status."
    dns: str = "List or synchronize Cloudflare DNS records."
    dns_list: str = "List DNS records for the managed zone."
    dns_sync: str = "Synchronize CNAME records for root and subdomains to Cloudflare tunnel."
    tunnel: str = "Manage Cloudflare Zero Trust tunnel routes."
    tunnel_routes: str = "Inspect Cloudflare tunnel ingress routes configuration."
    tunnel_sync: str = "Synchronize tunnel ingress rules to route subdomains to cluster ingress."


class SurveyCommandHelp:
    app: str = "Outward-facing capability and upstream maturity survey."
    format: str = "Output format (table, json, yaml)."
    json: str = "Emit survey results in structured JSON."
    config: str = "Path to survey configuration TOML."
    emit_candidates: str = "Emit discovered capability gaps as roadmap candidates."
    confirm: str = "Confirm and apply candidate filing to roadmap."
    repo: str = "Target GitHub repository in owner/repo format."
    dependencies_only: str = "Run upstream dependency maturity survey only."
    capabilities_only: str = "Run comparable tools capability survey only."


@dataclass(frozen=True)
class ResearchCommandHelp:
    app: str = "Read what the project pins and watch the upstream of each pin."
    inventory: str = (
        "List every pin of the project as a typed component: Python packages, tools, container "
        "images, GitHub Actions, Helm charts and Terraform providers. It reads files only unless "
        "render is set."
    )
    inventory_root: str = (
        "Root of the repository to read. Default: the repository of the current directory."
    )
    inventory_render: str = (
        "Also render the Argo CD Applications and list the images that their charts name. It "
        "starts helm and kubectl and reads a chart source over the network. A dry run skips it."
    )
    advisories: str = (
        "List the advisories that affect the pins of the project. It asks OSV about the Python "
        "and Node packages, and GitHub about the Actions and about the components that "
        ".devops/research-watch.toml maps to a repository. It flags a CVE of the CISA KEV list "
        "as exploited, and counts the components that no source matches."
    )
    sweep: str = (
        "Run inventory and advisories, leave out the findings that an issue carries, and hand "
        "each actionable finding (severity critical or high) to roadmap intake as one candidate. "
        "Without --confirm, intake decides each candidate and writes nothing. It prints a digest "
        "and sets the gauge devops_cli_research_open_findings."
    )
    sweep_repo: str = "Repository that holds the issues, as owner/name. Default: the origin."
    sweep_confirm: str = "File and place the candidates. Without it, the sweep writes nothing."
    releases: str = (
        "Read upstream release rows from a Renovate JSON report and end-of-life cycles from "
        "endoflife.date for watch-listed components."
    )
    releases_report: str = (
        "Path to the Renovate JSON report file. Defaults to .data/renovate-report.json."
    )


@dataclass(frozen=True)
class StoreCommandHelp:
    group_help: str = "Publish, sync, list, fetch, and verify content-store objects."
    arg_kind: str = "Content kind (`review-window`, `study`, or `review-session`)."
    arg_path: str = "Local artifact file path to publish."
    arg_key: str = "Object key relative to the content kind prefix."
    arg_dest: str = "Local destination file path (defaults to key basename)."
    opt_key: str = "Target key under the content kind prefix (defaults to filename)."
    opt_replace: str = "Overwrite an existing immutable object when checksum differs."
    opt_prefix: str = "Optional sub-prefix filter under the content kind root."
    opt_expires: str = "Presigned URL lifetime in seconds (maximum 604800 / 7 days)."
    opt_endpoint: str = "Additional S3 endpoint URL to test alongside `store.s3_endpoint`."


@dataclass(frozen=True)
class BrainCommandHelp:
    app: str = "Search, show, add and update the project brain."
    search: str = "Search the project brain and print the ranked entries with their sources."
    show: str = "Show one brain entry with its sources."
    add: str = "Add a pending proposal to the project brain."
    update: str = "Write a pending proposal that updates a brain entry."
    search_text: str = "The text to search the project brain for."
    entry_id: str = "The id of the entry, such as item:7."
    title: str = "The title of the proposal."
    body: str = "The text of the proposal."
    source: str = "A source link of the proposal. Repeat the option for each link."
    author: str = "The author of the proposal (default: the login of the process)."
    json_output: str = "Print the result as JSON."
    dry_run: str = "Print the request that the command would send, and send nothing."


@dataclass(frozen=True)
class HelpCatalog:
    main: MainHelp = field(default_factory=MainHelp)
    options: OptionHelp = field(default_factory=OptionHelp)
    ai: AICommandHelp = field(default_factory=AICommandHelp)
    cloudflare: CloudflareCommandHelp = field(default_factory=CloudflareCommandHelp)
    survey: SurveyCommandHelp = field(default_factory=SurveyCommandHelp)
    research: ResearchCommandHelp = field(default_factory=ResearchCommandHelp)

    ai_cache: AICacheCommandHelp = field(default_factory=AICacheCommandHelp)
    ai_harness: AIHarnessCommandHelp = field(default_factory=AIHarnessCommandHelp)
    k8s: K8sCommandHelp = field(default_factory=K8sCommandHelp)
    ssh: SSHCommandHelp = field(default_factory=SSHCommandHelp)
    branches: BranchesCommandHelp = field(default_factory=BranchesCommandHelp)
    workspace: WorkspaceCommandHelp = field(default_factory=WorkspaceCommandHelp)
    repos: ReposCommandHelp = field(default_factory=ReposCommandHelp)
    uv: UVCommandHelp = field(default_factory=UVCommandHelp)
    tf: TfCommandHelp = field(default_factory=TfCommandHelp)
    infra: InfraCommandHelp = field(default_factory=InfraCommandHelp)
    kustomize: KustomizeCommandHelp = field(default_factory=KustomizeCommandHelp)
    tools: ToolDocHelp = field(default_factory=ToolDocHelp)
    argo: ArgoCommandHelp = field(default_factory=ArgoCommandHelp)
    ci: CICommandHelp = field(default_factory=CICommandHelp)
    devcontainer: DevcontainerCommandHelp = field(default_factory=DevcontainerCommandHelp)
    docker: DockerCommandHelp = field(default_factory=DockerCommandHelp)
    grafana: GrafanaCommandHelp = field(default_factory=GrafanaCommandHelp)
    mcp: MCPCommandHelp = field(default_factory=MCPCommandHelp)
    serve: ServeCommandHelp = field(default_factory=ServeCommandHelp)
    docs: DocsCommandHelp = field(default_factory=DocsCommandHelp)
    pr: PRCommandHelp = field(default_factory=PRCommandHelp)
    gh: GHCommandHelp = field(default_factory=GHCommandHelp)
    roadmap: RoadmapCommandHelp = field(default_factory=RoadmapCommandHelp)
    review: ReviewCommandHelp = field(default_factory=ReviewCommandHelp)
    scan: ScanCommandHelp = field(default_factory=ScanCommandHelp)
    telemetry: TelemetryCommandHelp = field(default_factory=TelemetryCommandHelp)
    tls: TLSCommandHelp = field(default_factory=TLSCommandHelp)
    config: ConfigCommandHelp = field(default_factory=ConfigCommandHelp)
    openspec: OpenSpecCommandHelp = field(default_factory=OpenSpecCommandHelp)
    new: NewCommandHelp = field(default_factory=NewCommandHelp)
    benchmark: BenchmarkCommandHelp = field(default_factory=BenchmarkCommandHelp)
    analyze: AnalyzeCommandHelp = field(default_factory=AnalyzeCommandHelp)
    prometheus: PrometheusCommandHelp = field(default_factory=PrometheusCommandHelp)
    rag: RAGCommandHelp = field(default_factory=RAGCommandHelp)
    test: TestCommandHelp = field(default_factory=TestCommandHelp)
    pipeline: PipelineCommandHelp = field(default_factory=PipelineCommandHelp)
    dashboard: DashboardCommandHelp = field(default_factory=DashboardCommandHelp)
    sandbox: SandboxCommandHelp = field(default_factory=SandboxCommandHelp)
    store: StoreCommandHelp = field(default_factory=StoreCommandHelp)
    brain: BrainCommandHelp = field(default_factory=BrainCommandHelp)


HELP = HelpCatalog()
