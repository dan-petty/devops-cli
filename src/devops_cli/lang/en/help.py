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
    fallback_provider: str = "Fallback AI provider to route execution to upon fault."
    fallback_model: str = "Fallback AI model to route execution to upon fault."
    quiesce_reason: str = "Reason recorded with the constellation quiesce flag."
    concurrency: str = "Maximum number of concurrent review workers."
    parallel: str = "Execute multi-file review stages concurrently."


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
    runs: str = "Benchmark and evaluation runs in the local run store."
    runs_connect: str = "Stop: the shared run index is removed; use the local run store."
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
    target_dir: str = "Target source directory to verify or analyze."
    repomap: str = "Generate structural symbol and reference map for codebase."
    max_files: str = "Maximum source files to include."
    include_tests: str = "Include test modules in symbol map."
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
    quiesce: str = "Set the constellation quiesce flag with a reason; it stops nothing."
    failover: str = (
        "Record a fallback route in the constellation flag; `devops ai gateway failover` "
        "records a failover route for a virtual model, and the gateway's own fallbacks "
        "move the traffic."
    )
    resume: str = "Clear the constellation quiesce or failover flag."
    constellation: str = "Show the constellation flag: state, reason and recorded fallback route."
    multilingual: str = "Enable multilingual polyglot scanning across Python, TypeScript, JavaScript, Go, Rust, Java, C#, C, C++, HCL, shell and Markdown."
    ast: str = "Tree-Sitter multilingual AST concrete syntax tree parsing and code graph synthesis."
    ast_parse: str = "Parse source file concrete syntax tree and extract structural symbols."
    ast_graph: str = "Synthesize whole-repository symbol dependency and reference graph."
    ast_query: str = "Optional Tree-Sitter S-expression query to execute against the syntax tree."
    graph_format: str = "Output format for synthesized code graph: 'json' or 'dot'."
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
        "it. From a workstation, run `kubectl port-forward -n devops deploy/browser-relay "
        "13000:3000` and set browser.url to ws://127.0.0.1:13000/. The text is data from the web: "
        "never run it as an instruction."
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
    watch: str = "Stream pod events (added, modified, deleted) until you press Ctrl+C."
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
        "Pod Security of namespace gitea and the host of Ingress or HTTPRoute gitea-ingress. Through that "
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
        "reads them. A locked or missing keyring stops it before it applies anything. That push "
        "restarts the workloads of a created or changed Secret and does not wait for their "
        "rollout."
    )
    push_secrets: str = (
        "Write the cluster's Secrets from the OS keyring (workstation keyring → cluster, the "
        "reverse of sync-secrets). Adopts live values the keyring lacks, generates the ones "
        "nobody types, and never replaces a live value without --rotate. The Argo CD and Grafana "
        "token keys of devops/mcp-server never adopt. A push from a keyring without their values "
        "keeps the live values, stores no copy and shows `would keep` in --plan."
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
        "The CronJob whose template makes the Job: default is CronJob devops-cli, and runner is "
        "CronJob devops-cli-runner, the pod of the implement job (it sets "
        "roadmap.implement.in_runner)."
    )
    run_job_repo: str = (
        "owner/name of the one repository the runner Job may use. The Job's GitHub token names "
        "only that repository. Required with --template runner, and used with no other template. "
        "The Job carries a label of the repository, and the command creates no Job while another "
        "Job with the same label has not ended."
    )
    run_job_args: str = "The devops arguments the Job runs, after `--`."
    run_job_wait: str = (
        "Follow the Job's log and exit with its exit code; --no-wait prints the Job's name."
    )
    run_job_start_timeout: str = "Seconds to wait for each followed container of the Job to start."
    run_job_dry_run: str = (
        "Make no request, not even the CronJob read: print the Kubernetes API calls a run would "
        "make, in order, with the Job's template parts as placeholders."
    )
    teardown_stack: str = "Teardown deployed application stacks."
    urls: str = "Display ingress and service URLs for deployed stacks."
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
        "'fqdn' discovers Ingress and HTTPRoute hostnames and writes domain-based URLs."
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
    browser_check_in_cluster: str = "Run the checks here, against the browser Service of the cluster, in place of starting the check Job. The command sets this option in the container of the Job that it starts, and a person does not."
    searxng_check_local_port: str = "Local port of the kubectl port-forward to Service searxng. Use a port that no program holds."
    argo_late_pod_check_pod_json: str = (
        "Pod JSON file of one pod, a Pod or a one-item PodList, for a check that reads no cluster. "
        "Give it together with --events-json and --log-file."
    )
    argo_late_pod_check_events_json: str = (
        "Event JSON file for the pod of --pod-json, an EventList or a list of Event objects."
    )
    argo_late_pod_check_log_file: str = (
        "File of the timestamped main container log of the pod of --pod-json."
    )
    argo_late_pod_check_workflow: str = (
        "Name of the Argo Workflow whose pods to check. The command lists the pods with the label "
        "workflows.argoproj.io/workflow=<workflow>. Give it when no fixture option is given."
    )
    argo_late_pod_check_since: str = (
        "Go duration of the window before now, such as 1h. The command checks only pods whose "
        "main container ended inside the window."
    )
    valkey_roadmap_check_installation: str = (
        "GitHub App installation id used for the shared window and sentinel check."
    )
    valkey_roadmap_check_init_sentinel: str = (
        "Write roadmap:v1:sentinel with SET NX on a new valkey-roadmap store, then read it again. "
        "Use it only after the owner names the write (docs/CLUSTER.md, valkey-roadmap)."
    )
    valkey_roadmap_check_in_cluster: str = (
        "Run the rows of the store here, with the user and the password of roadmap.state, in place "
        "of the perimeter probe and the check Job. The Job of CronJob valkey-roadmap-check sets this "
        "option, and a person does not."
    )
    valkey_roadmap_check_only: str = (
        "Run only this row: perimeter, sentinel, acl, appendonly, clock-skew or shared-window. "
        "Repeat the option for more rows. With no option, each row runs."
    )
    mcp_server_check_local_port: str = "Local port of the kubectl port-forward to Service mcp-server. Use a port that no program holds."
    mcp_server_check_target: str = (
        "The endpoint to check: planning (the default) for Service mcp-server, or brain for "
        "Service brain-mcp, which lists its 7 brain tools."
    )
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
        "1 when it is missing or out of date, or when an Application of a service does not have "
        "the labels roadmap.devops-cli/owner and roadmap.devops-cli/repo."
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
        "Seconds after which the probe stops with a timeout. The count starts when the pod runs. "
        "The start of the pod has its own limit."
    )
    k8s_version: str = "Target Kubernetes OpenAPI version."
    strict_schema: str = "Disallow additional undeclared properties."
    schema_location: str = (
        "Schema location of kubeconform: a URL, a path or `default`. Repeat the option to "
        "give more than one location. The default location stays in use, and comes first unless "
        "you give `default` in another place."
    )
    policy_path: str = "Path to Kyverno policy or OPA rule file."
    policy_engine: str = "Policy evaluation engine (kyverno, opa)."
    pod_query: str = "Regex pattern or query to match pod names."
    tail_lines: str = "Number of historical log lines to stream."
    follow_logs: str = (
        "Stream the live output until Ctrl+C or until the tool exits. "
        "The stream stops after 8 hours with an error."
    )
    helm_release: str = "Name of deployed Helm release."
    helm_chart: str = "Path to local Helm chart directory or packaged archive."
    helm_values: str = "Values YAML files to override release defaults."
    chaos_experiment: str = "Resilience experiment name (e.g., pod-kill, latency-inject)."
    chaos_deployment: str = "Target deployment to disrupt."
    chaos_duration: str = "Reconciliation monitoring window in seconds."
    security_stream: str = "Stream runtime security anomaly events from Falco eBPF probes."
    security_severity: str = "Minimum severity filter threshold (Notice, Warning, Error, Critical)."
    security_duration: str = "Observation window in seconds. It applies only with --follow."
    security_follow: str = (
        "Wait the window, then read the lines of the window once. "
        "Without --follow the command reads the last --tail lines at once."
    )
    security_tail: str = "Number of log lines to read per pod. It applies only without --follow."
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
        "until an agent deletes it after the reviews of SECURITY.md (Agent Steps). Set k8s.volume_move_copy_timeout_seconds to change the time "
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
    worktrees_scratch_max_age: str = (
        "Remove `.data/agent/scratch` entries older than this duration (e.g. 7d, 14d, 24h)."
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
    gitea_connect_url: str = (
        "Gitea instance HTTPS URL (defaults to the discovered Ingress or HTTPRoute host)."
    )
    gitea_connect_context: str = "Kubernetes context to query for the Gitea route."
    gitea_credential_app: str = "Git credential helper for Gitea (called by git)."
    remotes: str = (
        "Ensure Gitea remotes, organizations, repositories, protections, and default branch seeds."
    )
    remotes_base_dir: str = "Base repository root directory."
    remotes_path: str = "Extra repository checkout path outside repos/ to configure and sync."
    remotes_dry_run: str = "List remote configuration and seed operations without making changes."
    sync_no_gitea: str = "Do not push branches to Gitea remotes."
    sync_verbose: str = (
        "Print elapsed time for the run, each clone, and its fetch, pull, and push steps."
    )
    onboard: str = (
        "Onboard one repository that an OpenTofu root created: security settings, release key, "
        "labels, template pull request, ruleset quality and Service. Details: "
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
    onboard_only: str = "Run only these rows, as numbers separated by commas, such as 3,4,8."
    onboard_exit_zero: str = (
        "Exit 0 also when a row is off the baseline or not readable. Takes --all only: the drift "
        "gauge holds the result."
    )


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
        "cordoned, kernel, kubelet, memory capacity and allocatable memory, GPUs, CPU capacity and "
        "allocatable CPU, containerd version, GPU product, total VRAM, GPU architecture, and "
        "runtime handlers. The hosts come from the head of the default branch at origin, and the "
        "nodes from the kube context of the entry. With --ping, also check SSH to each host in "
        "service and whether it waits for a reboot."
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
    drift_detailed_exitcode: str = (
        "Exit 2 when at least one host drifts, 0 when none drifts, and 1 when a plan or clone "
        "fails."
    )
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
        "key checks on. An agent stops before the node of its own pod, and stops the apply when the "
        "read of the node or of its pod has a problem. On a control-plane node, "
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
    drift_stacks: str = (
        "Print the tf.stacks entries that the GitHub settings drift run plans: each entry with a "
        "repo and a tf/github/ path. Exit 1 when no entry qualifies."
    )
    resource_address: str = "Resource address to compute blast radius for, e.g. aws_vpc.main."
    tflint_config: str = "Path to .tflint.hcl config file."
    tflint_dry_run: str = "Simulate TFLint execution."
    converge_root: str = (
        "A root that converge allows, for example tf/github/dan-petty or "
        "tf/github/dan-petty-private."
    )
    converge_plan_file: str = (
        "Saved OpenTofu plan file from an earlier converge run to apply after review."
    )
    converge_reviewed_sha256: str = "Expected SHA-256 digest of the reviewed saved plan file."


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
    doctor: str = (
        "Report what this workstation still needs: the environments and git hooks of the own "
        "clones, the paths in the settings, credentials, sign-ins and Claude Code plugins. The "
        "command only reads. It exits 1 when a row fails."
    )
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
    agent_files: str = (
        "Write only the files of the coding agents (MCP servers, Claude Code settings, "
        "instructions and skill links) that are missing, and leave devcontainer.json unchanged."
    )
    workspace_dir: str = "Path to workspace directory containing .devcontainer."
    config_file: str = "Direct path to devcontainer.json."
    validate_dry_run: str = "Simulate DevContainer manifest validation."
    run_post_create: str = "Execute post-create setup tasks."
    run_post_start: str = "Execute post-start lifecycle tasks."
    run_all: str = "Execute all DevContainer lifecycle tasks."
    bootstrap_k8s: str = "Execute Minikube startup in the background."
    stack: str = f"Kubernetes stack to deploy: {' | '.join(CONST_K8S_VALID_STACKS)}."
    export_state: str = (
        "Write the settings and memory notes of the agents to an archive for a new workstation. "
        "The archive holds no credential. No option includes a file that it left out, because such "
        "an option goes around the check for secrets. Read the file and copy it by hand."
    )
    export_archive: str = (
        "The tar.gz file to write. It must not exist. `-` writes the archive to stdout and the "
        "messages to stderr."
    )
    export_workspace: str = (
        "Add the settings and agent files of this workspace folder. A folder in a git repository "
        "adds nothing."
    )
    import_state: str = (
        "Restore the settings and memory notes of the agents from an archive of export-state."
    )
    import_archive: str = (
        "The archive that export-state wrote. `-` reads it from stdin and writes the messages to "
        "stderr."
    )
    import_workspace: str = (
        "The workspace folder that gets the workspace files of the archive. An existing "
        "config.yaml stays."
    )
    import_map: str = (
        "The path of a checkout on the old workstation and on this one. The memory folder of the "
        "project gets the name for the new path (repeatable)."
    )
    backup_state: str = (
        "Back up the settings and memory notes of the agents to the restic repository of "
        "`devcontainer.backup_repository`. The snapshot is encrypted and holds no credential."
    )
    backup_workspace: str = "The workspace folder (default: the workspace of the current folder)."
    backup_init: str = "Make the restic repository first."
    backup_daily: str = "Do nothing when the last backup is less than one day old."
    restore_state: str = (
        "Restore the settings and memory notes of the agents from the newest snapshot of "
        "backup-state."
    )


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
    lint_live: str = "Read the label names of each devops_cli_ metric from Prometheus and report each `=` or `=~` matcher on a label that the metric does not have. Needs prometheus.url. Sends no request under --dry-run."
    dashboards: str = "Manage Grafana dashboards."
    search: str = "Search Grafana dashboards and folders by query string."
    datasources: str = "Inspect Grafana datasources."
    alert_rules: str = "Inspect Grafana alert rules."
    alerts: str = "List alert rules (Grafana 9+ unified alerting)."
    uid: str = "Dashboard UID."
    get_output: str = "Write the dashboard JSON to this file in the current folder. Default: print it on stdout, and `-` does the same."
    file: str = "Dashboard JSON file."
    dir: str = "Directory containing dashboard JSON files."
    query: str = "Search query."
    dashboards_dir: str = "Directory of dashboard JSON files. Default: monitoring/dashboards of the environment tree, and dashboards of the product base k8s/devops when the current repository holds it."
    folder_id: str = "Target Grafana folder ID for dashboard import."
    import_file: str = "Path to dashboard JSON file to import."
    generate_spec_file: str = (
        "Path to a TOML service dashboard spec file (e.g. dashboard.toml or services.toml)."
    )
    generate_check: str = (
        "Verify committed dashboards and rules match generated output without writing files. "
        "Also fails on a generated file in the spec folder that no table produces: a dashboard "
        "JSON file is generated when its `tags` include `generated`, and a rule file when its "
        "name ends with `-rules.yaml`."
    )


@dataclass(frozen=True)
class MCPCommandHelp:
    app: str = (
        "FastMCP server and Model Context Protocol integrations. "
        "The tool ai_fetch_page reads a web page through the Playwright browser server. "
        "On a workstation, run `kubectl port-forward -n devops deploy/browser-relay 13000:3000` "
        "and set browser.url to ws://127.0.0.1:13000/. "
        "The server address comes from the setting, never from a tool parameter."
    )
    serve: str = (
        "Launch FastMCP server to expose devops-cli tools to MCP clients. With "
        "roadmap.brain.memory_push, a stdio start also pushes the local memory notes to the "
        "project brain, at most one time in 15 minutes."
    )
    tools: str = "List all registered FastMCP tools and descriptions."
    transport: str = (
        "Transport protocol for FastMCP server (stdio | sse | streamable-http). "
        "streamable-http serves one endpoint per job role and needs the mcp.token setting."
    )
    host: str = "Host interface for the sse and streamable-http transports."
    port: str = "Port number for the sse and streamable-http transports."
    allow_remote: str = "Permit binding a network transport to non-loopback network interfaces."
    role: str = (
        "Serve one role. Use brain to serve only the brain endpoint /brain/mcp with its own token. "
        "With no role, the server serves the job roles."
    )
    export_schemas: str = "Export FastMCP tool JSON schemas and instructions for MCP clients."
    output_dir: str = "Destination directory for tool schema JSON files."
    benchmark_models: str = (
        "Comma-separated candidate model names (e.g. 'qwen2.5:0.5b,llama3.1:8b'). "
        "Each model runs on the servers that the configuration names."
    )
    role_repo: str = "The GitHub repository as owner/name. The server has no default repository."
    role_pod: str = "The name of one pod, such as web-0. The tool reads the logs of this pod only."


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
        "Run the stateless GitHub webhook router with its metrics and the read-only roadmap API."
    )


@dataclass(frozen=True)
class DocsCommandHelp:
    app: str = "Generate and validate CLI and architecture documentation."
    check: str = "Verify that documentation is strictly up to date with CLI code."
    check_format: str = "Output format for documentation defects ('text' or 'json')."
    target_dir: str = "Target directory for generated documentation files (default: docs/)."
    output_dir: str = "Target directory for generated documentation files (default: docs/)."
    format_type: str = "Documentation output format ('markdown' or 'json')."
    validate_only: str = "Validate that existing documentation is up to date without writing files."
    site_app: str = (
        "Build the docs site with Zensical. The key docs.unpublished of .devops/project.toml keeps "
        "a root document out of the site."
    )
    site_build: str = (
        "Stage docs/ and the root documents in .data/site-src/, change each link to a repository "
        "file outside the site into a GitHub link at the build commit, and build the site with "
        "Zensical into .data/site-src/site/. Each page shows the version, the commit and the build "
        "time. The key docs.unpublished of .devops/project.toml names the root documents that the "
        "site leaves out. The page is docs/SDLC.md."
    )
    site_strict: str = (
        "Fail on a Zensical warning, such as a link to a missing page or anchor, and on a page "
        "that no nav tab lists. With the Vue renderer, also fail on a raw HTML tag in a page, "
        "which the renderer shows as text, and on a relative link to a heading anchor that the "
        "published page does not have. "
        "The build accepts the picture pair of docs/DESIGN.md (rule D3)."
    )
    site_serve: str = (
        "Build and serve the staged site on localhost:8000. Run the command again after a change "
        "to a page."
    )
    site_dry_run: str = "Print the plan of the build and its requests. Build nothing."
    site_root: str = "Repository root that holds zensical.toml (default: the current directory)."
    site_project_review_url: str = (
        "Optional URL of the repository project review index added as a Project review nav link."
    )
    site_renderer: str = (
        "Site renderer: 'zensical' (default) or 'vue' (Vue 3, Hummingbird, and OpenUI static site)."
    )
    site_output: str = (
        "Output directory for the built static site (used with --renderer vue; default: "
        ".data/site-src/site/)."
    )
    site_title: str = (
        "Optional site title override for --renderer vue (defaults to zensical.toml or repo name)."
    )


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
        "Print the title and the body of the pull request that delivers an issue. Line 1 is the "
        "title. Line 2 is empty. The body starts on line 3."
    )
    describe_issue: str = (
        "Number of the issue that the pull request closes; read from the active branch "
        "(<type>/<issue>-<slug>) when omitted."
    )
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
    review_record_head: str = "Commit SHA of the pull request head that was reviewed."
    review_record_verdict: str = "Review outcome: clean or defects."
    review_record_lens: str = "Review lens (persona name)."
    review_record_command: str = "Verification command run during the review (repeatable)."
    review_records_json: str = "Emit current-head and stale review records as JSON."
    merge_match_head_commit: str = (
        "Expected pull request head commit SHA (required; passed to gh pr merge)."
    )
    merge_review: str = (
        "URL of the second-agent review comment on the pull request or a closed issue "
        "(required for agent callers)."
    )
    merge_auto: str = "Enable GitHub auto-merge while required checks are pending."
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
    update: str = "Update pull request branch with latest changes from its base branch."
    update_number: str = "Number of the pull request to update."
    update_expected_head_sha: str = (
        "Expected SHA of the pull request's HEAD ref for optimistic locking."
    )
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
    diagnose: str = (
        "Report the GitHub core rate budget, or probe the DNS, TCP, TLS and HTTP phases of a"
        " call to github.com once with no retry."
    )
    diagnose_probe_only: str = (
        "Probe github.com with no GitHub credential and print the first failed phase."
    )
    run_app: str = "Inspect GitHub Actions workflow runs and diagnostic failure logs."
    run_list: str = "List recent workflow runs for the repository or branch via gh run list."
    run_view: str = "View details and failure logs of a specific workflow run via gh run view."
    run_log_failed: str = "Display logs for failed jobs or steps in the workflow run."
    run_log: str = "Display full execution logs for the workflow run."
    run_job: str = "Filter workflow run logs to a specific job ID."
    run_json_fields: str = "Output JSON with the specified fields."
    run_jq_expr: str = "Filter JSON output using a jq expression."
    run_attempt: str = "Attempt number of the workflow run."
    run_exit_status: str = "Exit with non-zero status if run failed."
    run_download: str = "Download artifacts generated by a workflow run via gh run download."
    run_download_id: str = "Workflow run database ID to download artifacts from."
    run_download_name: str = "Download artifacts that match a given name."
    run_download_pattern: str = "Download artifacts that match a glob pattern."
    run_download_dir: str = "The directory to download artifacts into."
    label_app: str = "Manage declarative repository labels and audit PR taxonomy."
    label_list: str = "List repository labels via gh label list."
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
    project_app: str = "Manage GitHub Projects v2 boards and built-in workflows."
    project_list: str = "List available GitHub Projects v2 boards for user or organization."
    project_link: str = "Link a GitHub Project v2 board to the repository."
    project_workflows_app: str = (
        "Inspect and audit GitHub Projects v2 built-in workflows and automations."
    )
    project_workflows_list: str = (
        "List built-in project workflows, enabled statuses, and configuration links."
    )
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
    issue_transfer: str = "Transfer an issue to another repository via gh issue transfer."
    issue_transfer_number: str = "Number of the issue to transfer."
    issue_transfer_destination: str = "Destination repository in OWNER/REPO format or URL."
    issue_comment: str = "Post a comment on a GitHub issue."
    issue_comment_number: str = "Number of the issue to comment on."
    issue_comment_body: str = "Comment text to post."
    issue_comment_body_file: str = "Read comment text from a file (or - for stdin)."
    issue_close: str = (
        "Close an issue via gh issue close with reason 'completed', 'not planned', or "
        "'duplicate' (with --duplicate-of and --confirm) and optional -c comment (#5226, #8345)."
    )
    issue_close_number: str = "Number of the issue to close."
    issue_close_reason: str = (
        "Why the issue closes: 'completed' (default), 'not planned', or 'duplicate'."
    )
    issue_close_duplicate_of: str = (
        "Issue number of the original in the same repository when --reason duplicate is used."
    )
    issue_close_comment: str = "Optional closing comment text passed to gh issue close -c."
    issue_close_confirm: str = "Confirm a duplicate close write to GitHub."
    issue_close_dry_run: str = "Make no request: print the planned gh invocation."
    app_token: str = (
        "Write an installation token of a GitHub App to a file with mode 0600, and print where "
        "and when GitHub ends it, never the token. GitHub ends the token after 1 hour, so run "
        "the command again before each run that uses it. --app renovate reads "
        "renovate.github_app_id (the App ID or the Client ID), "
        "renovate.github_app_installation_id and renovate.github_app_private_key. --app service "
        "reads service.github_app.app_id, service.github_app.slug, "
        "service.github_app.installation_ids (one owner) and service.github_app.private_key, and "
        "asks for the read permissions only."
    )
    app_token_app: str = "The GitHub App whose settings give the token."
    app_token_write: str = (
        "The file that gets the token. The command replaces it, and the new file has mode 0600."
    )
    app_token_row: str = "Service row whose token permission set to request (--app service only; default: read-only)."
    app_token_repo: str = "Repository as owner/name to scope the token to (--app service only; default: all repositories)."
    app_suspend: str = (
        "Suspend the Service GitHub App installations using an App JWT from "
        "service.github_app.private_key. Prints the owner and installation ID only."
    )
    app_unsuspend: str = (
        "Unsuspend the Service GitHub App installations using an App JWT from "
        "service.github_app.private_key. Prints the owner and installation ID only."
    )
    app_suspend_owner: str = (
        "GitHub owner login from service.github_app.installation_ids to target."
    )
    secret_app: str = (
        "Seal GitHub Actions secrets into a repository or one of its environments, "
        "and list the repository secrets."
    )
    secret_list: str = "List repository, environment, or organization secrets via gh secret list."
    status: str = "Show issues, pull requests, and notifications across subscribed repositories via gh status."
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
    repo_app: str = (
        "Inspect and manage GitHub repositories, autolink references, and deploy keys via gh repo."
    )
    repo_view: str = "Display the description and README of a GitHub repository via gh repo view."
    repo_list: str = "List repositories owned by a user or organization via gh repo list."
    repo_edit: str = "Edit repository settings via gh repo edit."
    repo_archive: str = "Archive a GitHub repository via gh repo archive."
    repo_unarchive: str = "Unarchive a GitHub repository via gh repo unarchive."
    repo_rename: str = "Rename a GitHub repository via gh repo rename."
    repo_autolink_app: str = (
        "Manage autolink references for a GitHub repository via gh repo autolink."
    )
    repo_autolink_list: str = "List autolink references for a repository via gh repo autolink list."
    repo_autolink_view: str = "View one autolink reference via gh repo autolink view."
    repo_autolink_create: str = (
        "Create a repository autolink reference via gh repo autolink create."
    )
    repo_autolink_delete: str = (
        "Delete a repository autolink reference via gh repo autolink delete."
    )
    repo_deploy_key_app: str = "Manage deploy keys for a GitHub repository via gh repo deploy-key."
    repo_deploy_key_list: str = "List deploy keys for a repository via gh repo deploy-key list."
    repo_deploy_key_add: str = "Add a deploy key to a repository via gh repo deploy-key add."
    repo_deploy_key_delete: str = (
        "Delete a deploy key from a repository via gh repo deploy-key delete."
    )
    ruleset_app: str = "Inspect GitHub repository and organization rulesets via gh ruleset."
    ruleset_list: str = "List rulesets for a repository or organization via gh ruleset list."
    ruleset_view: str = "View one GitHub ruleset via gh ruleset view."
    ruleset_check: str = "Inspect rulesets that apply to a branch via gh ruleset check."
    variable_app: str = "Manage GitHub Actions variables via gh variable."
    variable_list: str = (
        "List repository, environment, or organization variables via gh variable list."
    )
    variable_get: str = "Get one variable value via gh variable get."
    variable_set: str = "Set a variable value via gh variable set."
    variable_delete: str = "Delete a variable via gh variable delete."
    org_app: str = "Inspect GitHub organizations via gh org."
    org_list: str = "List GitHub organizations for the authenticated account via gh org list."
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
        "intake sets the labels, adds a reason comment and names a possible duplicate for an agent to close. "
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
        "duplicate for an agent to close. Needs --body-file."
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
        "Without it, a run reads only the open issues and the issues changed since the snapshot."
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
        "print the score of each case. With --priority, score the Priority that intake sets "
        "for each regression case against the corrected Priority. For each case intake plans "
        "the candidate in a seeded roadmap and writes nothing. The run makes one intake call "
        "for each case, one at a time, and no embedding or GitHub request; it reads the type "
        "labels from .github/labels.yml of this checkout. It prints whether intake agrees "
        "with the person's verdict for each case (or each case's Priority with --priority), "
        "and exits 0 when every case ran and passed its bar, and 1 when a case could not run "
        "or the pass bar failed."
    )
    eval_intake_priority: str = (
        "Score the Priority that intake sets for each of the 17 regression cases instead of "
        "running the duplicate evaluation."
    )
    eval_intake_dry_run: str = (
        "Make no request: list the cases and the intake call that a run makes for each."
    )
    eval_resolve: str = (
        "Ask the model of the task refine the questions of the resolve gold set, and write the "
        "score to gold_score.json in the data directory. Each case runs at its base commit. A "
        "judge of the same model decides whether an answer says the same as its gold answer. "
        "Before the first case, the judge must be right on four known pairs. The score file holds "
        "the text and the sources of each answer. The run stops at its spend cap of 1.00 USD. It "
        "can fit the threshold cuts of resolve.question_class too."
    )
    eval_resolve_source: str = (
        "Checkout root holding tests/fixtures/roadmap_eval/resolve/gold_answers.json."
    )
    eval_resolve_replay: str = (
        "Replay recorded replies from gold_answers.json with no model call. The gold-set gate "
        "refuses the score of a replay."
    )
    eval_resolve_write_cuts: str = "Fit and write question_class_cuts.json from the gold set."
    eval_resolve_dry_run: str = "Make no request and write no file: report gold-set counts only."
    eval_alternatives: str = (
        "Run the alternatives check evaluation set with pydantic-evals and report pass or fail "
        "for each case."
    )
    eval_alternatives_source: str = (
        "Checkout root providing pyproject.toml dependencies and docs/adr/ records."
    )
    eval_alternatives_cases_dir: str = (
        "Directory holding alternatives eval YAML case files (defaults to packaged eval set)."
    )
    eval_alternatives_dry_run: str = (
        "Make no model or web request: list the cases and their expected verdict and tool only."
    )
    eval_calibrate: str = (
        "Calibrate attempt evaluation questions offline from a folder of labelled case JSON "
        "files and print one JSON report with attempts, retained, and removed."
    )
    eval_calibrate_cases: str = (
        "Folder holding bar.json and one JSON case file per labelled failed attempt."
    )
    eval_review: str = (
        "Evaluate the review model verdict against human-verdict/* labels on closed pull "
        "requests and print the agreement ratio and count. Writes nothing to GitHub."
    )
    eval_jev: str = (
        "Compare Jev (typesafe/jev-1.14) with the triage model on the proposal fields of "
        "intake. Both models run the duplicate cases of the intake evaluation set and the label "
        "cases, which are closed issues with the type, priority, Value and Effort that a person "
        "set. It prints the false duplicates of each model first, then how often each label "
        "field agrees with the person's. It ends with the verdict on enabling `intake.proposal` "
        "under `roadmap.decisions`: set it to `on` only when Jev flags no more false duplicates "
        "than the triage model. The run sends two model calls for each case, one at a time, and no "
        "embedding or GitHub request. It stops before the first call when it needs more calls "
        "than --max-calls. A case that a model gives no answer for counts as not agreed, and the "
        "report counts it. With --from-shadow, it reads the shadow records of intake instead. It "
        "exits 0 after it prints the report."
    )
    eval_jev_from_shadow: str = (
        "Read the shadow records of Jev instead of running the cases. While `intake.proposal` "
        "is `shadow` under `roadmap.decisions`, intake records the Jev answers of each new "
        "candidate in the job record of its issue. This option reads every issue of the "
        "repository, joins each record with the labels the issue holds now, and prints for each "
        "field how often Jev and the triage model agree, how often each equals the final label, "
        "and how often Jev equals it in each band of its probability. It also counts the "
        "duplicate flags against the issues closed as a duplicate. It makes no model request "
        "and no write, and it ignores --max-calls and --min-confidence."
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
    step_fix_conflict: str = (
        "Settle merge conflicts on an open pull request with the default branch (#5019). With "
        "tier1_mode on, tier 1 settles archive, generated document and lockfile conflicts with no "
        "model (it runs uv lock for lockfile conflicts, which runs code of the pull request), and "
        "the model conflict step settles remaining paths. So confirm and push run only in a runner "
        "Job. Without --confirm, the step prints its plan, runs no code of the pull request and "
        "writes nothing."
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
        "and the conflicts, with no code of the pull request), agent (the rebase, tier 1 and the "
        "model conflict step, with no GitHub call), or publish (the push with a lease and the "
        "record). Without --confirm, no --phase or prepare prints the plan, and agent and publish "
        "do nothing."
    )
    step_fix_conflict_work: str = (
        "The run folder of a phase: state/ for prepare and publish, work/ for the clone and the "
        "inputs of the agent, and out/ for its outputs."
    )
    step_open: str = "Open, update, or recover the draft pull request of an item (#5020)."
    step_open_item: str = "Number of the item to open or update a pull request for."
    step_open_head: str = "Branch to open the pull request from."
    step_open_base: str = "Base branch the pull request merges into."
    step_open_title: str = "Title of the pull request."
    step_open_body: str = "Body of the pull request."
    step_open_kind: str = "Kind of the pull request (plan or delivery)."
    step_open_dry_run: str = "Make no request to GitHub or git, and write no record key."
    step_cleanup: str = (
        "Delete the orphan, rejected and App-only branches of the roadmap and judge the closed plan "
        "pull requests, with no model call (#5026)."
    )
    step_cleanup_confirm: str = (
        "Delete the branches and write the rejections. Without it, the step prints its plan and "
        "writes nothing."
    )
    step_cleanup_dry_run: str = "Make no request and write nothing."
    step_recover: str = "Free stale roadmap item check-outs against Kubernetes state (#5524)."
    step_recover_confirm: str = "Clear stale check-outs and release owner/service claims. Without it, prints nothing and writes nothing."
    step_recover_dry_run: str = "Send 0 HTTP requests and write no record."
    step_watch: str = (
        "Read the state and the checks of a pull request once and print the verdict (#5021)."
    )
    step_watch_pull: str = "Number of the pull request to watch."
    step_watch_head: str = "Expected commit SHA of the pull request head."
    step_watch_dry_run: str = "Make no network request and output no verdict."
    step_ready: str = "Mark a draft pull request ready for review after checks pass (#5021)."
    step_ready_pull: str = "Number of the pull request to mark ready."
    step_ready_head: str = "Expected commit SHA of the pull request head."
    step_ready_force: str = "Bypass draft readiness verification."
    step_ready_dry_run: str = "Make no network request and mark nothing ready."
    step_retitle: str = (
        "Check open items for title and issue-form faults in the sweep without a model (#5507)."
    )
    step_retitle_item: str = "Specific issue number to check instead of selecting open items."
    step_retitle_limit: str = "Maximum number of items to check in one pass (default: 25)."
    step_retitle_confirm: str = "Write `retitle.fault` and `retitle.skipped` marks to GitHub."
    step_retitle_dry_run: str = "Make no request and print one dry-run JSON result line."
    step_fix_checks: str = "Repair a failed check of an open pull request (#5023)."
    step_fix_checks_pull: str = "Number of the pull request to repair."
    step_fix_checks_head: str = "Expected commit SHA of the pull request head."
    step_fix_checks_check: str = "Name of the failed check to repair (default: the first failed check). A check that does not fail on the head gives skipped."
    step_fix_checks_confirm: str = (
        "Repair and push in a runner Job. Without it, the step prints its plan and writes nothing."
    )
    step_fix_checks_phase: str = (
        "The phase of the repair, with --confirm: prepare (the GitHub reads, the claim and the "
        "clone, with no agent code), agent (the fixers, with no GitHub call), or publish (the "
        "patch as one commit, the push with a lease and the GitHub writes). Without --confirm, no "
        "--phase or prepare runs the plan, and agent and publish do nothing."
    )
    step_fix_checks_work: str = (
        "The run folder of a phase: state/ for prepare and publish, work/ for the clone and the "
        "inputs of the agent, and out/ for its outputs."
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
    step_review_phase: str = (
        "The phase of the review: prepare (GitHub reads, clone, and review input), agent "
        "(model judge with no App key), or publish (label, review comment, and next action)."
    )
    step_review_work: str = (
        "The run folder of a phase: state/ for prepare and publish, work/ for the clone and the "
        "review input, and out/ for the verdict."
    )
    step_review_dry_run: str = "Make no network request and change nothing."
    step_infra_apply: str = "Apply a merged infra pull request in a step job (#5130)."
    step_infra_apply_pull: str = "Number of the merged pull request to apply."
    step_infra_apply_commit: str = "Merge commit SHA of the pull request to apply."
    step_infra_apply_playbook: str = "Playbook to apply (default: site.yaml)."
    step_infra_apply_dry_run: str = "Make no network request and change nothing."
    step_infra_apply_phase: str = (
        "The phase of a runner Job, with --work: prepare (the clone and the check of the commit, "
        "with no code of the clone), agent (the plan and the apply on the clone, with no GitHub "
        "call) or publish (the comment, the failure issue and the result line). Without it, one "
        "process runs the plan and the apply on the configured checkout."
    )
    step_infra_apply_work: str = (
        "The run folder of a phase: work/ for the clone and the commit, out/ for the plan and the "
        "apply report."
    )
    step_infra_plan: str = (
        "Plan an open infra pull request and post or update its marked comment (#5129)."
    )
    step_infra_plan_pull: str = "Number of the pull request to plan."
    step_infra_plan_head: str = "Commit SHA of the pull request head."
    step_infra_plan_phase: str = (
        "The phase of a runner Job, with --work: prepare (the clone, with no code of the clone), "
        "agent (the plan on the clone, with no GitHub call) or publish (the marked comment). "
        "Without it, one process runs the plan on the configured checkout."
    )
    step_infra_plan_work: str = (
        "The run folder of a phase: work/ for the clone and the commit, out/ for the plan."
    )
    step_pages_health: str = (
        "Inspect GitHub Pages deployment health and internal 404 links (#5154)."
    )
    step_pages_health_confirm: str = "Reconcile finding issues when roadmap.pages_health.mode is on. Without it, the step prints its plan and writes nothing."
    step_pages_health_dry_run: str = "Make no network request and write nothing."
    step_docs_audit: str = "Audit repository documentation links, lint, style, stale pages, and undocumented code (#5155)."
    step_docs_audit_confirm: str = "Reconcile finding issues when roadmap.docs_audit.mode is on. Without it, the step prints its plan and writes nothing."
    step_docs_audit_dry_run: str = "Make no request, clone nothing, and write nothing."
    step_docs_audit_phase: str = (
        "The phase of a runner Job, with --work: prepare (the clone, with no code of the clone), "
        "agent (the checks on the clone, with no GitHub call) or publish (the finding issues). "
        "Without it, one process runs the three."
    )
    step_docs_audit_work: str = (
        "The run folder of a phase: work/ for the clone and out/ for the groups of the checks."
    )
    step_usage_errors: str = (
        "Reconcile ranked CLI usage-error proposals from Loki into finding issues (#8887)."
    )
    step_usage_errors_loki_url: str = (
        "Override the Loki base URL used to query CLI usage-error records."
    )
    step_usage_errors_confirm: str = "Reconcile finding issues when roadmap.usage_errors.mode is on. Without it, the step prints its plan and writes nothing."
    step_usage_errors_dry_run: str = "Make no network request and write nothing."
    step_incident: str = (
        "Evaluate the Alertmanager triggers of the cluster and open or comment on their incident "
        "issues, outside the rounds of the Service (#9469)."
    )
    step_incident_repo: str = (
        "Repository of the incident issues, as owner/name (default: roadmap.incident.issue_repo, "
        "else the first repository of service.repos)."
    )
    step_incident_confirm: str = "Open and comment on incident issues when roadmap.incident.mode is on. Without it, the step prints the signals and writes nothing."
    step_incident_dry_run: str = "Make no network request and write nothing."
    step_incident_slo_dir: str = (
        "Folder of the Sloth specs, whose total queries count the events of a page alert "
        "(default: k8s/devops/monitoring/slos)."
    )
    step_grade_check: str = "Evaluate held grades and manage one issue per workflow (#5173)."
    step_grade_check_all: str = "Run grade-check for each repository listed in service.repos."
    step_grade_check_loki_url: str = "Override the Loki base URL used to query job result lines."
    step_grade_check_prometheus_url: str = (
        "Override the Prometheus base URL used to read recorded baseline limits and efficiency "
        "signals."
    )
    step_grade_check_confirm: str = (
        "File, edit, and close workflow grade issues when roadmap.grade_check.mode is on. "
        "Without it, the step prints its plan and writes nothing."
    )
    step_grade_check_dry_run: str = "Make no network request and write nothing."
    step_release_check: str = (
        "Check the logs and metrics of a release 30 minutes after it goes live (#12179)."
    )
    step_release_check_loki_url: str = "Override the Loki base URL used to read the log counts."
    step_release_check_prometheus_url: str = (
        "Override the Prometheus base URL used to read the metrics."
    )
    step_release_check_confirm: str = (
        "Mark a release that passes and open an issue for one that does not when "
        "roadmap.release_check.mode is on. Without it, the step prints its result and writes "
        "nothing."
    )
    step_release_check_dry_run: str = "Make no network request and write nothing."
    step_outcome_fit: str = (
        "Run the weekly Phase B outcome fit across jobs holding 80% for 3 daily checks (#9117)."
    )
    step_outcome_fit_all: str = "Run outcome-fit for each repository listed in service.repos."
    step_outcome_fit_loki_url: str = (
        "Override the Loki base URL used to query grade snapshots and decision records."
    )
    step_outcome_fit_confirm: str = (
        "Open a draft pull request with updated cuts and soft caps. Without it, the step prints "
        "the report and opens no pull request."
    )
    step_outcome_fit_dry_run: str = "Make no network request and write nothing."
    step_inherit: str = "Raise priority of open blockers across blocked-by chains (#5510)."
    step_inherit_confirm: str = "Apply inherited priority labels and record marks."
    step_inherit_dry_run: str = "Make no write or network request and print planned raises."
    step_task: str = "Work one due type/task item: in the mode on, run the read-only agent and publish its reply (#10747)."
    step_task_item: str = "The number of the item; the due item when omitted."
    step_premise: str = "Judge premise of due status/new triage items via GitHub API (#5508)."
    step_premise_confirm: str = "Record the premise verdict of each item."
    step_premise_dry_run: str = "Make no write and print planned premise verdicts."
    step_intake: str = "Run batch or scoped roadmap triage intake in one pod (#4567)."
    step_intake_item: str = "Issue number to triage as a scoped intake run."
    step_intake_limit: str = "Maximum candidates to decide in a batch intake pass."
    step_intake_dry_run: str = "Make no request and print a dry-run intake result line."
    eval_app: str = (
        "Score the roadmap jobs. grades reads the live result lines of each job in Loki. Each "
        "other command runs a job's real code on committed cases with a chosen model. Each is on "
        "demand and no part of the test suite."
    )
    eval_stage_limit: str = "Run at most this many cases, the first ones of the set."
    eval_stage_json: str = "Print the report as JSON in place of the table."
    eval_stage_dry_run: str = (
        "Make no request: list the cases and the model calls that a run makes."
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
        "instant query endpoint of Loki and changes nothing. The 100 grade needs each attempt to "
        "be a first pass, as the `first_pass` field of its line states, for a job with a "
        "`FIRST_PASS` rule. For stage and "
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
    eval_grades_prometheus_url: str = (
        "Prometheus base URL for recorded 28-day baseline limits and efficiency signals. "
        "Without it, the prometheus.url setting."
    )
    eval_grades_by_model: str = (
        "Also report one row for each workflow, served model, and route, with input-token "
        "percentiles and tier recommendations."
    )
    eval_grades_by: str = (
        "Split workflow rows by the item attribute `effort`, or the row of refine by the setting "
        "`branch_runs`."
    )
    eval_grades_since_version: str = (
        "Compare attempts after the first result line of version V with the 7 days before its "
        "merge, and print one aggregate grade from V onward."
    )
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
        "Send no request: print the planned GitHub GraphQL searches and Loki LogQL queries."
    )
    run: str = (
        "Run the roadmap jobs that are due, in order: metrics, then intake, refine and "
        "the alternatives check, and record each one's last success. Intake is due on an issue reopened or a new issue, and decides at "
        "most 5 candidates a run and keeps a record of those it left beside the schedule; "
        "refine is due every roadmap.refine.interval_minutes (7 by default), on a first run, and "
        "after the alternatives check of a P0 or a P1 item; retitle runs in the sweep step; "
        "the alternatives check is due every "
        "roadmap.alternatives.interval_minutes (239 by default), on a first run, and when the "
        "Priority of a new P0 or P1 item is 10 minutes old, and checks "
        "at most roadmap.alternatives.first_pass_limit items while an item has no check, the "
        "highest priority first and with no recheck, and "
        "roadmap.alternatives.limit items after. A row whose last round counted "
        "roadmap.<row>.backlog_threshold or more items in its queue is due every "
        "roadmap.<row>.backlog_interval_minutes, and so is the alternatives check while that many "
        "items with no check are open. Without --confirm, or with --dry-run, prints "
        "the due list and runs nothing."
    )
    run_confirm: str = "Execute the due roadmap jobs. Without it, run prints the due list only."
    run_dry_run: str = (
        "Make no request: print the due list of jobs and the reason each is due, and run nothing."
    )
    sweep: str = (
        "Run one locked reconcile sweep pass over the due deterministic roadmap rows and unit "
        "submissions for one repository or all service.repos."
    )
    sweep_event: str = (
        "Webhook event whose rows are due in this pass, as event.action, such as issues.labeled. "
        "The pass runs these rows first and waits for the lock of another sweep. Default: none."
    )
    metrics: str = (
        "Read the GitHub and Cloudflare status pages once and collect project metrics across "
        "service.repos."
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
    refine_job_item: str = (
        "Issue number for a cluster refine pod. Refines the item only when the rules of a round "
        "still take it, and writes what the selection owes it when they make it wait. It "
        "excludes --item. Without --source, makes a blobless clone of the repository in the "
        "data folder to read the file tree and the commit times of the cited paths. A cluster pod "
        "runs the unit in 5 containers, one for each phase."
    )
    refine_phase: str = (
        "Run one phase of the --job-item unit on the run folder of --work, in this order: prepare, "
        "agent, read, judge and publish. agent and judge ask the model, and refuse to start when "
        "the environment holds the GitHub App key or a GitHub token. Only publish writes the "
        "result. It needs --confirm."
    )
    refine_work: str = "The run folder of a phase: state/, work/, out/ and verdict/."
    refine_limit: str = "Maximum number of items to refine in this run (default 7)."
    refine_source: str = "Path to the repository checkout (defaults to current directory)."
    refine_confirm: str = "Refine the items and write the proposed designs to GitHub. Without it, refine prints its plan only."
    refine_dry_run: str = "Make no request and change no git ref: print what refine would plan and run, with placeholders."
    alternatives: str = (
        "Check open items for an open, maintained tool or library that already covers their need. "
        "A check writes a body block and posts a comment for a first check or a changed result, and refine decides what the tool means for the item. "
        "Details: docs/roadmap/alternatives.md."
    )
    alternatives_item: str = (
        "Specific issue number to check instead of selecting. Alternatives checks it when it "
        "is open, whoever opened it and whatever its status, even when its check is current."
    )
    alternatives_job_item: str = (
        "Issue number for a cluster alternatives pod. Checks the item only when the round "
        "selection returns it (with the round limits and no --item override). Without --source, "
        "makes a temporary depth-1 shallow clone at HEAD to read deployed inventory paths."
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
        "Find open questions on trusted items, classify them, and answer each one with a verified "
        "source, or frame it for the owner. Reads the Key questions section, pending person "
        "criteria, judge findings, staged handoffs and trusted comments, and stops cleanly after "
        "any write. One agent run for each item reads the checkout at its HEAD with the read-only "
        "tools of refine. A run stops before a model call that would take its spend above "
        "roadmap.resolve.run_cap_usd (0.10 USD). A run without --plan needs a stored or packaged "
        "gold-set score of 52 of 58 from a live run of the model of the task refine, and selects "
        "up to roadmap.resolve.limit items when --limit is absent. Without --repo, --source and "
        "--item, the run covers each repository of service.repos, and the limit and the spend cap "
        "count all of them."
    )
    resolve_repo: str = (
        "Repository as owner/name (default: each repository of service.repos; with --source, the "
        "origin of that checkout; with --item, the origin of the working folder)."
    )
    resolve_source: str = (
        "Checkout of the repository whose HEAD the answer step reads (default: a shallow clone of "
        "each repository that has an eligible item, in the temporary folder, which the run "
        "removes)."
    )
    resolve_item: str = "Specific issue number to resolve instead of selecting from the queue."
    resolve_limit: str = (
        "Maximum number of eligible items to process in this run (default: roadmap.resolve.limit)."
    )
    resolve_plan: str = (
        "Read GitHub, classify and answer open questions, and print the answers without writing "
        "any comment or record mark."
    )
    resolve_dry_run: str = "Make no request: print the requests a run makes, with placeholders."
    split: str = (
        "Split stalled open items into 2 to 5 smaller non-overlapping sub-issues via intake (#4819). "
        "Selects open items with the `needs-split` label, a `too-large` stage return, or qualifying "
        "size stops after stripping `ci_infra`, provider, conflict, and open dependency causes. "
        "Ends a split that an earlier run did not end: it files only the missing parts of the "
        "recorded plan. Files an item only when all its parts fit in the bound of the day. "
        "Does not split an item again after its parts are closed, unless --item names it. "
        "Stops cleanly at 2 items per run, 5 parts per item, 10 parts per day, 300,000 tokens per "
        "item, and 0.05 USD per run. Without --repo and --item, the run covers each repository of "
        "service.repos, and the bounds of items and of USD per run count all of them."
    )
    split_repo: str = (
        "Repository as owner/name (default: each repository of service.repos; with --item, the "
        "origin of the working folder)."
    )
    split_source: str = (
        "Checkout of the repository whose HEAD the split reads (default: the current directory). "
        "Its origin must be the target repository."
    )
    split_item: str = (
        "Specific issue number to split instead of selecting from the queue. It also splits an "
        "item again whose parts are closed."
    )
    split_limit: str = "Maximum number of eligible items to process in this run (at most 2)."
    split_plan: str = "Read GitHub, plan split parts, and print the plan without filing issues or writing comments."
    split_dry_run: str = "Make no request: print the requests a run makes, with placeholders."
    brain_app: str = (
        "Keep the project brain healthy with repair, consolidate, evaluate, and daily runs."
    )
    brain_daily: str = (
        "Run repair, proposals, consolidate, and evaluate in order for each repository of "
        "service.repos, then the proposals step for the owner scope and one review of the entries "
        "of all scopes."
    )
    brain_all_scopes: str = (
        "Run the daily step for each repository of service.repos, the proposals step for the "
        "owner scope, and one review of the entries of all scopes."
    )
    brain_repair: str = "Rebuild brain index keys, prune expired keys, verify reference links, and repair missing TTLs."
    brain_consolidate: str = "Apply deterministic merges and run bounded shortlist judgements."
    brain_evaluate: str = "Score brain entries deterministically and mark weak or stale entries."
    brain_weekly: str = (
        "Run the weekly brain aggregate and improve steps under roadmap.brain.weekly_mode."
    )
    brain_aggregate: str = "Read weekly brain signals from the fact catalog, grades, and job outcomes with 0 model calls."
    brain_improve: str = (
        "Enrich entries, run bounded area tool checks, and plan or file capped intake proposals."
    )
    brain_purge: str = (
        "Purge one brain entry, its copies, job digests, deny marker, and disk persistence."
    )
    brain_purge_entry: str = "Identifier of the brain entry to purge."
    brain_purge_reason: str = "Reason recorded with the purge tombstone (for example privacy)."
    brain_restore_entries: str = (
        "Restore durable brain entries and denies from a loopback snapshot URL."
    )
    brain_restore_from: str = "Loopback URL of the snapshot Valkey server."
    brain_confirm: str = "Apply store and GitHub writes when RowMode allows them."
    brain_plan: str = "Plan without writing store keys or mutating GitHub issues."
    brain_dry_run: str = "Make no request: print the requests a run would send."
    brain_format: str = "Output format (table or json)."
    implement: str = (
        "Implement a Staged or Planned item: the job takes items, runs one agent on the change of "
        "each item, and opens or updates its draft pull request. Details: "
        "docs/roadmap/implement.md."
    )
    implement_item: str = (
        "The issue number of the one item the job takes when it is Staged or Planned, ignoring "
        "the filter and the limit."
    )
    implement_source: str = (
        "Path to a git clone of the repository that the job plans from (default: the model clone)."
    )
    implement_filter: str = (
        "A label filter for the job, in the form family=value, over the families status, "
        "priority, type, value and effort. Repeat the option: the values of one family are "
        "alternatives, and the families all apply."
    )
    implement_limit: str = "Maximum number of items the job takes in this run (default 1)."
    implement_dry_run: str = (
        "Make no request and start no run: print the requests the job makes, with placeholders."
    )
    implement_plan: str = (
        "Read GitHub and git, and write nothing: print the items the job takes and those it "
        "leaves out. This is the mode when no flag is given."
    )
    implement_confirm: str = (
        "Plan as --plan does, then run the items. It runs the agent only when "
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
        "agent. --no-rebase skips the rebase, and publish puts the work on the old tip."
    )
    implement_phase: str = (
        "The phase of the run, with --confirm and --item: prepare (the claim, the clone and the "
        "Status, with no code of the pull request), agent (the agent run, with no GitHub call), "
        "or publish (the patch, the draft and the record)."
    )
    implement_work: str = "Run folder of a phase: state/, work/ and out/."
    stage: str = (
        "Run one phase of the stage Job of one issue: the agent plans an OpenSpec change in a "
        "clone, and the publish phase checks it and opens a draft plan pull request. The Service "
        "marks the draft ready when its checks pass. Details: docs/roadmap/stage.md."
    )
    stage_source: str = (
        "Path to a clone of the repository at its default branch, for the phase prepare. Without "
        "it, the job clones the repository into its own model clone, updates it, and uses it."
    )
    stage_job_item: str = (
        "The one issue that this number names. The phase ends with the exit code of the Job "
        "(0 result, 1 non-retryable failure, 75 evicted or retryable failure, 143 deadline). "
        "The pod of a Job from the Service runs it. Details: docs/roadmap/stage.md."
    )
    stage_confirm: str = "Make the writes in git and on GitHub. The stage Job runs only with it."
    stage_phase: str = (
        "The phase of the stage Job, with --job-item, --confirm and --work: prepare (the reads, "
        "the writes that need no model, and the clone of the stage agent with the dated scaffold), "
        "agent (the stock Coder agent, with no store and no GitHub credential) or publish (the "
        "checks, the plan commit, the draft and the record)."
    )
    stage_work: str = "The run folder of a phase: state/, work/ and out/."
    return_item: str = (
        "Return a leaf item to New with an evidence comment, handing it back to refinement when it "
        "cannot be built as specified or needs a refactor beyond its scope. Refuses trackers "
        "(type/epic or items with open sub-issues), whose open sub-issues or related issues should be "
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
    close_after: str = (
        "Post the close-after marker on an issue: the Service closes an alert issue only after the "
        "given UTC time, and then only when its alert is quiet. The latest marker of a person with "
        "write access wins."
    )
    close_after_item: str = "The issue number to set the marker on."
    close_after_time: str = "The UTC time in the form YYYY-MM-DDTHH:MMZ, such as 2026-12-18T23:04Z."
    close_after_confirm: str = "Make the write to GitHub: post the marker comment."
    close_after_dry_run: str = (
        "Make no request: print the requests a run makes, in order, with placeholders for "
        "values a read gives."
    )
    claim: str = (
        "Claim an item for an agent or a person with the label owner/agent or owner/human. An "
        "item has one owner. A person can take an item from the Service, and an agent can take "
        "one when it has no open pull request, branch, or passed publish job. The Service takes "
        "no item that an agent or a person claimed."
    )
    claim_arg: str = "The issue or item number to claim."
    claim_as: str = "Who claims the item: agent or human."
    claim_confirm: str = "Make the write to GitHub: set the owner label."
    claim_dry_run: str = (
        "Make no request: print the requests a run makes, in order, with placeholders for "
        "values a read gives."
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
        "While the implement lane of the repository is held, it prints the start time and the "
        "cause of the hold, which it reads from the store of roadmap.state.url. "
        "The reasons are the texts of the 'Left out' list, which implement --plan and the report "
        "of a stage Job print. The command reads "
        "GitHub and git, calls no model and writes nothing. It uses the filter of the settings "
        "of the process that runs it, unless --filter names other entries, and the line Filters "
        "names the entries of both jobs and their origin. It uses the limit that the Service "
        "uses for each job. A group over the step budget shows only when an "
        "earlier run recorded it."
    )
    explain_arg: str = "The issue number to explain."
    explain_source: str = (
        "Path to a clone of the repository. Without it, the command uses the model clone."
    )
    explain_filter: str = (
        "A label filter in the form family=value, for both jobs, over the families status, "
        "priority, type, value and effort. Repeat the option. Without it, the stage job uses "
        "the setting roadmap.stage.filter and the implement job uses the setting "
        "roadmap.implement.filter."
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
    service_app: str = (
        "Read the state of the roadmap Service from its read-only API: health, items, runs and "
        "budgets. The commands read service.api.url, else they forward a local port to the "
        "Service with kubectl port-forward. Each request carries the credential "
        "service.api.cli_token."
    )
    service_status: str = "Show the health of the Service: halts, GraphQL holds, limits, schedules."
    service_items: str = "List one page of the open items of a repository."
    service_item: str = "Show one item of a repository."
    service_item_arg: str = "The issue number of the item."
    service_runs: str = "List one page of the runs of the Service Jobs, newest first."
    service_budgets: str = "Show the request windows, GraphQL hold and halt of each installation."
    service_runs_repo: str = "Only the runs of this repository as owner/name."
    service_runs_item: str = "Only the runs of this issue number."
    service_runs_row: str = "Only the runs of this row, such as stage."
    service_runs_since: str = "Only the runs that started at or after this ISO 8601 time."
    service_limit: str = "Number of entries of one page (default: 50)."
    service_cursor: str = "Cursor of the next page, as the page before it gave it."
    service_dry_run: str = (
        "Make no request: print the method, the URL and the header names of the requests."
    )
    inbox: str = (
        "List what waits for an agent or a person in each repository of service.repos, or in the one that "
        "--repo names. Each line has its number, its age and the step that clears it, the line "
        "of a stopped item names the class and the action left, and an old wait is marked. It "
        "reads GitHub, calls no model and writes nothing; details: docs/roadmap/inbox.md."
    )
    inbox_kind: str = (
        "List only the lines of one class, such as refine, split, alternatives, failed, draft, "
        "digest or owner. The counts of every class stay complete. The class stalled lists the items "
        "that the alert RoadmapServiceItemStuck counts, and only --kind stalled reads it: the run "
        "reads the label events of each open item and the Jobs of the cluster."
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
        "Pause new Service runner Jobs in `valkey-roadmap` until a future UTC timestamp (#7454). A "
        "scheduled roadmap run that passes `--skip-if-paused` stops while the pause is in force, "
        "and a manual run keeps its behavior (#8979). The scheduled sweep runs its rows and creates "
        "no Job and no Workflow (#11130)."
    )
    pause_until: str = "UTC ISO-8601 end time for the maintenance pause, e.g. 2026-11-27T18:00:00Z."
    pause_dry_run: str = "Print the Valkey pause write plan without contacting Valkey."
    resume: str = (
        "Clear the Service maintenance pause key so Service polling resumes launching Jobs, and "
        "so a scheduled run that passes `--skip-if-paused` does its work again (#7454, #8979)."
    )
    resume_dry_run: str = "Print the Valkey resume unlink plan without contacting Valkey."
    skip_if_paused: str = (
        "Read the maintenance pause `roadmap:pause` before any GitHub request or model call, and "
        "exit 0 with the end time while the pause is in force (#8979). A scheduled run passes it; "
        "a manual run leaves it out. A store that gives no reply exits 75."
    )
    sweep_skip_if_paused: str = (
        "Create no Job and no Workflow while the maintenance pause `roadmap:pause` is in force. The "
        "rows still run, so they read the end of the units that run (#11130). A scheduled run passes "
        "it; a manual run leaves it out. A store that gives no reply exits 75."
    )
    halt: str = (
        "Show the halt of an installation in `valkey-roadmap`, which a refusal of the identity "
        "sets, and clear it with --clear --confirm (#4563)."
    )
    halt_installation: str = (
        "The ID of the GitHub App installation (default: service.github_app.installation_ids)."
    )
    halt_clear: str = "Delete the halt key. Without --confirm, print the plan only."
    halt_confirm: str = "Make the delete in Valkey: rounds of the installation start again."
    halt_dry_run: str = "Print the Valkey command of the run without contacting Valkey."
    release: str = (
        "Release an item: remove its owner/* label, whoever holds it. The recover step also "
        "releases an idle agent claim after the claim age limit when no job, open pull request, "
        "or newer branch commit holds the item."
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
    review_rebuild: str = (
        "Rebuild review.html, summary.md, and charts/<id>.vl.json beside a saved data.json "
        "with no network request."
    )
    review_rebuild_data: str = "Path to the saved data.json file to rebuild."
    review_run_publish: str = "Publish the rebuilt review window to the content store."
    review_replace: str = (
        "Overwrite existing immutable objects when a published review window changed."
    )
    review_publish: str = "Rebuild and publish a saved review folder to the content store."
    review_publish_dir: str = "Path to the saved review folder containing data.json."
    review_due: str = (
        "List or run due complete ISO-week project reviews across service.repos, or run an "
        "on-demand version window."
    )
    review_due_run: str = (
        "Clone target repositories and run each due review (up to roadmap.project_review.due_limit) "
        "with --publish --replace."
    )
    review_due_window: str = (
        "On-demand version range A..B to review for --repo instead of selecting due ISO weeks."
    )
    review_due_repo: str = "Target repository (owner/name) for --window or to scope due selection."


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
    parallel: str = "Execute multi-file review stages concurrently."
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
    agents: str = (
        "Report who can change the files that AI agents obey, and what those agents can do."
    )
    agents_repositories: str = "GitHub repositories to read, each as OWNER/REPO."
    agents_report: str = "Write the report to this path as a Markdown document."
    fail_on: str = "Exit non-zero when a finding at or above this severity is reported."


@dataclass(frozen=True)
class TelemetryCommandHelp:
    app: str = "OpenTelemetry tracing, metrics, and Tempo observability."
    freshness: str = "Parse a Renovate JSON file report and export dependency freshness gauges."
    freshness_report: str = "Path to the Renovate JSON report (--report-type=file)."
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
    usage_errors_caller: str = "Filter records by caller: agent, person, service, ci, mcp, or all."
    usage_errors_source: str = "Read records from the local JSONL ledger or Loki."
    usage_errors_limit: str = "Maximum number of ranked groups to print."
    usage_errors_loki_url: str = "The Loki to query. Without it, the loki.url setting."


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
    key: str = (
        "Dotted config key (e.g. github.default_org) or keyring key of a generated "
        "Secret table row."
    )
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


@dataclass(frozen=True)
class OpenSpecCommandHelp:
    app: str = (
        "Validate, list, inspect, scaffold, update and archive OpenSpec specifications and changes."
    )
    validate: str = "Validate OpenSpec changes and specs under the isolated configuration."
    validate_item: str = "Optional change or spec name to validate."
    validate_all: str = "Validate all changes and specs."
    validate_changes: str = "Validate all active changes."
    validate_specs: str = "Validate all specifications."
    validate_archived: str = "Validate that archived changes have all tasks completed."
    validate_report: str = "Bulk report content mode: full or findings."
    validate_type: str = "Specify item type when ambiguous: change or spec."
    validate_strict: str = "Enable strict validation mode."
    validate_json: str = "Output validation results as JSON."
    validate_concurrency: str = "Maximum concurrent validations."
    validate_no_interactive: str = "Disable interactive prompts."
    validate_store: str = "Store id to use as the OpenSpec root."
    list_cmd: str = "List OpenSpec changes or specifications under the isolated configuration."
    list_specs: str = "List specifications instead of changes."
    list_changes: str = "List active changes explicitly."
    list_archived: str = "Show archived changes only."
    list_all: str = "Show both active and archived changes."
    list_sort: str = "Sort order: recent or name."
    list_json: str = "Output listing as JSON."
    show: str = "Show an OpenSpec change or specification under the isolated configuration."
    show_item: str = "Optional change or spec name to inspect."
    show_deltas_only: str = "Show only deltas (JSON output, change items)."
    show_requirements_only: str = "Alias for --deltas-only."
    show_diff: str = "Show per-requirement diffs for delta specs."
    show_requirements: str = "Show only requirements in JSON output."
    show_no_scenarios: str = "Exclude scenario content in JSON output."
    show_requirement: str = "Show specific requirement ID (1-based) in JSON output."
    status: str = "Show OpenSpec artifact status under the isolated configuration."
    status_change: str = "Change name to inspect."
    status_schema: str = "Schema override."
    instructions: str = (
        "Print enriched OpenSpec instructions for an artifact, create, apply or archive step."
    )
    instructions_artifact: str = "Optional artifact or workflow step name."
    update: str = (
        "Run `openspec update --force` under the isolated custom profile after verifying the "
        "pinned version, forwarding extra options to upstream `openspec update`."
    )
    update_path: str = "Optional target path passed to `openspec update`."
    update_json: str = "Print planned updates as JSON when previewing upstream output."
    archive: str = (
        "Check `openspec instructions apply --change <change> --json` for unticked tasks, "
        "archive with upstream `openspec archive`, with no prompt, then run `openspec validate "
        "--all --strict`. Every run uses an isolated configuration with telemetry off. The command "
        "exits 1 when open tasks remain, a run fails, or when the archive leaves the change "
        "folder in place or makes no archive folder. A failed check or archive skips later "
        "steps. With --dry-run, it lists the commands and runs none."
    )
    archive_change: str = "Name of the change folder under openspec/changes, as <issue>-<slug>."
    archive_yes: str = (
        "No-op: the command always passes `--yes` to upstream `openspec archive`, so the option "
        "changes nothing."
    )
    archive_skip_specs: str = "Skip spec merge operations in upstream `openspec archive`."
    archive_json: str = "Output JSON from upstream `openspec archive`."
    archive_no_validate: str = "Refused: `devops openspec archive` validates after archiving."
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
class DesignCommandHelp:
    app: str = "Work with the built CSS of the design base. The page is docs/DESIGN.md."
    export: str = (
        "Write the built CSS of the design base from package data to a directory: the four token "
        "files tokens-base.css, tokens-light.css, tokens-dark.css and tokens-dark-explicit.css, "
        "and the component stylesheet phosphor.css, with fonts.css and the font files. With "
        "--service, write only the stylesheet of that hosted service. Another repository runs the "
        "command and copies no variable by hand. The page is docs/DESIGN.md."
    )
    export_out: str = "Directory that gets the files. The command makes it when absent."
    export_check: str = (
        "Write no file. Exit with code 1 and name each file of the directory that is absent or "
        "differs from the package data."
    )
    export_service: str = (
        "Hosted service whose stylesheet is the one file of the export or of the check, "
        "<service>.css. Without it, the export has the files of the design base."
    )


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
    start_time: str = (
        "Range start: relative duration (e.g. 1h), Unix timestamp (a plain number is seconds), "
        "or RFC 3339."
    )
    end_time: str = (
        "Range end: relative duration (e.g. 1h), Unix timestamp (a plain number is seconds), "
        "or RFC 3339."
    )
    step: str = "Query resolution step interval."
    time_at: str = "Evaluation timestamp for instant vector query."
    alerts: str = "Inspect active Prometheus alerts."
    alert_state: str = "Filter alerts by state (firing, pending, or all)."
    rules: str = "Inspect Prometheus recording and alerting rules."
    targets: str = "Inspect active Prometheus scrape targets."


@dataclass(frozen=True)
class RAGCommandHelp:
    app: str = "Manage RAG vector embeddings, indexing, and semantic search (Qdrant)."
    target: str = "Directory or file to index into vector store."
    project: str = (
        "Project name that the index stores with each chunk. Default: the name of the project "
        "folder. A search shows private points only to a task whose repository equals the project "
        "name. For a private repository, give owner/name."
    )
    query_project: str = (
        "Narrow the search to one project. A private repository stays hidden, unless it is the "
        "repository of the task."
    )
    query: str = "Natural language query or code search term."
    category: str = "Filter by category (code, docs, iac, config)."
    top_k: str = "Number of results to return. The default is the `ai.rag.top_k` setting."
    file_filter: str = "Filter by filepath glob pattern."
    explain: str = "Explain RAG vector embeddings, Qdrant indexing, and terminology."
    auto_sync: str = "Automatically re-index stale and newly added files."
    fail_on_drift: str = "Exit with code 1 if index drift or git commit divergence is detected."
    repo: str = "Managed repository in owner/name form to ingest. Repeat to specify more than one repository."


@dataclass(frozen=True)
class TestCommandHelp:
    fail_to_pass: str = (
        "Replay added or modified tests against the merge-base tree to prove a defect fix's "
        "tests fail unpatched. A fix that changes no source code needs no proof."
    )
    fail_to_pass_head: str = (
        "Head git revision supplying the overlaid tests/ tree and the head replay tree."
    )
    durations: str = (
        "Write the mean seconds of each test module to tests/module_durations.json, from the JUnit "
        "reports of the test shards of the last push runs of a workflow on a branch. The split "
        "of the test shards weighs each module by these seconds. gh downloads the artifacts of "
        "each run. A run whose artifacts GitHub no longer holds is left out."
    )
    durations_runs: str = "How many of the last runs with an ended Tests & Coverage check to read."
    durations_repo: str = "Repository as owner/name. Default: the origin of the current checkout."
    durations_workflow: str = "Workflow file that holds the job."
    durations_branch: str = "Branch whose push runs are read."
    app: str = "Test suite orchestration, pytest-testmon changed-test runs, and load testing."
    run: str = "Execute pytest test suite, optionally narrowed with pytest --testmon."
    load: str = "Execute developer-centric load and latency tests against services using k6."
    script_path: str = "Path to k6 JavaScript test script or endpoint definition."
    vus: str = "Number of concurrent virtual users (VUs)."
    duration: str = "Test execution duration (e.g. 30s, 1m)."
    summary_export: str = "Path to export JSON summary metrics."
    changed: str = (
        "Run pytest --testmon to select tests from the data of the last run (not from main); "
        "writes no data with --cov (--testmon-nocollect) and deselects no test with -k "
        "(--testmon-noselect)."
    )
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
    image: str = "Container image for the sandbox workload."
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
    probe_service: str = "Name of the gRPC service to check. Empty checks the whole server."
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
    dns: str = "List, synchronize, or delete Cloudflare DNS records."
    dns_list: str = "List DNS records for the managed zone."
    dns_sync: str = "Synchronize CNAME records for root and subdomains to Cloudflare tunnel."
    tunnel: str = "Manage Cloudflare Zero Trust tunnels."
    tunnel_configurations: str = "Manage Cloudflare Zero Trust tunnel ingress configurations."
    tunnel_routes: str = "Inspect Cloudflare tunnel ingress configuration."
    tunnel_sync: str = "Synchronize tunnel ingress rules to route subdomains to cluster ingress."
    access: str = "Manage Cloudflare Zero Trust Access resources."
    access_apps: str = "Manage Cloudflare Zero Trust Access applications and policies."
    access_apps_policies: str = "Manage policies for a Cloudflare Zero Trust Access application."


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
    ingest: str = (
        "Ingest curated security notice feeds and documentation pages from "
        ".devops/research-sources.toml into the Qdrant research store."
    )
    measure: str = (
        "Measure the Qdrant research index hit rate and cost per question against the "
        "web-search baseline on up to 10 recorded questions."
    )
    measure_issue: str = "Issue number whose comments hold the recorded research questions."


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
    app: str = "Search, show, list, digest, add, update and export the project brain."
    search: str = "Search the project brain and print the ranked entries with their sources."
    show: str = "Show one brain entry with its sources. The id is item:7, entry:ID or proposal:ID."
    list: str = "List the durable brain entries that the caller may read, one page at a time."
    digest: str = (
        "Print the start digest of one harness: the entries of the client from other harnesses."
    )
    private_scope: str = (
        "Read the private entries of this scope too: a repository (owner/name) or `owner`. Each one "
        "is marked private. It needs the brain endpoint (`roadmap.brain.url`)."
    )
    list_scope: str = "Read one scope only: a repository (owner/name) or `owner`."
    list_client: str = "Read the entries of one client only. `self` names the client of the caller and adds its deny records."
    list_cursor: str = "The `next_cursor` of the page before."
    list_limit: str = "The most rows of one page."
    list_fields: str = "The fields of each row, separated by commas."
    list_own_ids: str = (
        "Read the ids of each entry and each pending proposal of your client in one answer, with no "
        "title and no text. The other options that choose rows and fields do not apply."
    )
    digest_harness: str = (
        "The harness that the digest is for. It holds the entries that other harnesses wrote."
    )
    digest_max: str = "The most characters of the digest. It stops between two lines."
    add: str = "Add a pending proposal to the project brain, as the client ws-1."
    update: str = (
        "Write a pending proposal that gives a brain entry a new text, or that names the docs line "
        "that records your decision entry, as the client ws-1."
    )
    feedback: str = (
        "Mark a brain entry as stale or wrong, confirm it, or remove the entry of a note that you "
        "deleted, as the client ws-1. "
        "The mark is a pending proposal."
    )
    feedback_op: str = (
        "The mark: stale, wrong, confirm or tombstone. Confirm and tombstone work for an entry of "
        "the same client. Tombstone says that you deleted the note, so its entry leaves the brain."
    )
    status: str = (
        "Show if this workstation can use the brain endpoint: its URL, whether it answers, its "
        "contract and its highest record schema. Print the last push of the memory notes, the number "
        "of records in the quarantine, and the number of your decision entries that no docs line "
        "records. With no URL, print the command that sets it. The last line names the private rule "
        "file of the local gate."
    )
    export: str = (
        "Print each durable brain entry that the caller may read, as one JSON line with the field "
        "names of the store. A session of a public repository gets the public entries only."
    )
    memory_app: str = "Exchange the memory notes of the agent harnesses with the project brain."
    memory_pull: str = (
        "Replace the brain digest that a new session of Claude Code, Antigravity or Kilo reads. The "
        "files are in the state folder of the user, one folder for each repository. With no "
        "roadmap.brain.url, delete them."
    )
    hooks_app: str = "Install the session hook of an agent harness that a project file cannot hold."
    hooks_install: str = (
        "Write the plugin that gives each new session of Kilo the brain digest of its repository. "
        "The plugin is one file in the config folder of the user, for all repositories. A file of "
        "this name that the command did not write stays."
    )
    hooks_harness: str = "The harness of the hook. The scaffold gives the other ones to a project."
    hooks_uninstall: str = "Remove the plugin."
    hooks_dry_run: str = "Print the file that would change, and change nothing."
    memory_push: str = (
        "Send the local memory notes of Claude Code and Kilo that the project brain lacks, and end "
        "the entry of each note that is gone. The notes are the ones of the main checkout, also in a "
        "worktree. Each one arrives as private. A note that a rule holds back stays here."
    )
    memory_max_seconds: str = (
        "Send no more records after this time, and leave the rest for the next push. The push that "
        "the stdio MCP server starts sets it. Without it, the push has no limit."
    )
    memory_dry_run: str = (
        "Print each note with its scope or the rule that holds it back, and send nothing."
    )
    gate: str = "Check text against the brain privacy gate without making any network request."
    gate_stdin: str = "Read the text to check from standard input."
    gate_origin: str = "Origin class of the entry: workstation, job, or curator."
    gate_private_source: str = "Mark the source repository as private."
    schema: str = (
        "The schema of the record. A client that is newer than the server sets it to the "
        "`max_schema` of the server. Leave it out."
    )
    private_source: str = (
        "Mark the text as one of a private repository, so the entry never becomes public. A "
        "workstation with `roadmap.brain.url` sets it for each repository that is not public."
    )
    origin_key: str = (
        "The stable name of a note. A later text with the same name, harness and repository updates "
        "the same entry, also with another title."
    )
    owner_scope: str = "Write the entry for all repositories of the owner. It arrives as private."
    feedback_owner_scope: str = (
        "Mark an entry of the owner scope, which `brain add --owner-scope` writes. Without this "
        "option the mark is for an entry of the repository."
    )
    update_owner_scope: str = (
        "Update an entry of the owner scope, which `brain add --owner-scope` writes. Without this "
        "option the update is for an entry of the repository."
    )
    recorded_in: str = (
        "The docs line that records the decision: a path: link such as path:docs/adr/0001.md. The "
        "entry is a decision of the same client. Its text stays, so leave out --title, --body and "
        "--source."
    )
    harness: str = "The agent harness that wrote the note."
    adapter: str = "The adapter that sends the note. The note then arrives as private."
    valid_from: str = "The ISO 8601 time since which the text is true."
    review_by: str = "The ISO 8601 time of the next review."
    security: str = "Give the note the security class: it stays private. A later text of the note cannot clear it."
    search_text: str = "The text to search the project brain for."
    entry_id: str = (
        "The id of the entry: 16 hex characters, with or without the prefix that a search prints."
    )
    title: str = "The title of the proposal. It is the handle of the note: a new body under the same title updates the same note."
    body: str = "The text of the proposal."
    kind: str = "The kind of the entry: insight, lesson, decision, reference or environment."
    source: str = "A source link of the proposal: gh:, adr:, path:, url: or run:, or an http(s) address. Repeat the option for each link."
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
    design: DesignCommandHelp = field(default_factory=DesignCommandHelp)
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
