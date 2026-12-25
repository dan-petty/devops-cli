"""Centralized error and warning messages catalog for devops-cli (English)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AIErrorMessages:
    test_failed: str = "✗ Failed: {exc}"
    llm_unavailable_template_fallback: str = "LLM unavailable ({exc}), falling back to template."
    llm_failed_template_fallback: str = "LLM failed ({exc}), using template."
    empty_prompt: str = "Error: Prompt cannot be empty."
    provider_connection_error: str = "Could not connect to AI provider at {url}: {exc}"
    provider_key_spend_limit: str = (
        "The provider key reached its spend limit (HTTP {status}). A person raises the spend "
        "limit of the key at the provider, or changes the key."
    )
    gateway_budget_spend_limit: str = (
        "The gateway budget is spent and resets at the end of its period."
    )
    unsupported_provider: str = "Unsupported AI provider '{provider}'."
    unknown_benchmark_type: str = "Unknown benchmark type '{value}': use one of {choices}."
    benchmark_corpus_conflict: str = (
        "--document and --code each choose the corpus the embedding benchmark ranks: pass one."
    )
    benchmark_server_url: str = "--servers entry {position} ({server}) is not an http or https URL."
    benchmark_no_code_queries: str = (
        "No code chunk under '{path}' has a symbol name to query by, so the benchmark has "
        "nothing to retrieve: point --code at a directory of source files."
    )


@dataclass(frozen=True)
class GitErrorMessages:
    git_diff_failed: str = "git diff failed: {error}"
    detect_branch_failed: str = (
        "Could not detect branch. Ensure command is run inside a valid git repo."
    )
    outside_boundary: str = "Error: Target path '{target}' is outside allowed boundaries."
    exceeds_max_size: str = "Error: Target file '{target}' exceeds maximum size ({max_mb}MB)."
    github_repo_parse_failed: str = "Could not parse GitHub repo owner/name from remote URL: {raw}"
    repository_name_invalid: str = (
        "'{text}' is not a GitHub repository as owner/name. Each part holds only ASCII "
        "letters, digits, '-', '_' and '.', no part is '.' or '..', and the owner holds no '.'."
    )
    repository_key_part_invalid: str = (
        "The key part '{part}' is empty or holds '/' or a glob character (*, ?, [, ], \\). Such "
        "a part could make the key of one repository match the key patterns of another."
    )
    repository_name_word_invalid: str = (
        "The word '{word}' of an object name is not a DNS label of {limit} characters or fewer."
    )
    target_path_outside_repo: str = "Error: Target path '{dest}' is outside repository boundary."
    github_unauthenticated: str = (
        "GitHub is not authenticated: `gh auth token` printed no token (exit status {status}). "
        "Run 'gh auth login', or set GH_TOKEN."
    )
    github_token_lookup_failed: str = (
        "GitHub is not authenticated: `gh auth token` could not run ({reason}). "
        "Check that gh is installed, on PATH and answering, then run 'gh auth login' or set GH_TOKEN."
    )
    github_token_lookup_not_found: str = "gh is not on PATH"
    github_token_lookup_timed_out: str = "no answer within {seconds:g} s"
    github_app_settings_missing: str = (
        "The environment holds {key_env}, so this process acts as a GitHub App, but these "
        "settings are not set: {settings}. Set them with 'devops config set'."
    )
    github_app_installation_ids_empty: str = (
        "The environment holds {key_env}, so this process acts as a GitHub App, but "
        "service.github_app.installation_ids is empty. Set it with 'devops config set "
        "service.github_app.installation_ids'; in a cluster, the overrides file "
        "DEVOPS_CLI_CONFIG_OVERRIDE (ConfigMap devops-cli-config-overrides) sets it."
    )
    github_app_owner_missing: str = (
        "GitHub App {login} has no installation ID configured for repository owner {owner} in "
        "service.github_app.installation_ids. Set it with 'devops config set'."
    )
    github_app_owner_ambiguous: str = (
        "GitHub App {login} has multiple owners configured in service.github_app.installation_ids "
        "({owners}), and no repository or owner is in scope."
    )
    github_app_token_settings_missing: str = (
        "GitHub App {login} has no installation token, because these settings are not set: "
        "{settings}. Set each with 'devops config set <key>', or set its variable: {variables}."
    )
    github_app_token_failed: str = (
        "GitHub App {login} has no installation token: {reason}. Check the App ID, the "
        "installation ID and the private key in {key_env}."
    )
    github_app_token_unavailable: str = (
        "GitHub App {login} has no installation token: {reason}. The next call asks GitHub again."
    )
    github_app_permissions_not_granted: str = (
        "{reason} The installation must grant each permission that the token asks for: "
        "{permissions}"
    )
    github_app_repository_not_granted: str = (
        "{reason} The installation must include repository {repository}, and grant each "
        "permission that the token asks for: {permissions}"
    )
    github_app_key_unreadable: str = "the private key is not an RSA private key in PEM form"
    github_app_answer_unreadable: str = "GitHub's answer holds no token and expiry time"
    github_app_jwt_refused: str = "GitHub refused the App's JWT for {request} (HTTP 401): {reason}"
    github_app_row_permissions_missing: str = (
        "GitHub App has no token permission row defined for ServiceRow {row!r}."
    )
    github_app_grant_read_failed: str = (
        "GitHub App {login} failed to read installation permissions at {path} ({status}): {reason}."
    )
    github_app_grant_insufficient: str = (
        "GitHub App {login} lacks installation permissions required at {path}: {details}."
    )
    gh_api_agent_refused: str = (
        "An agent cannot run {method} {endpoint} ({route_class}, rule `{pattern}`). "
        "Only the owner can write this route: run the command in a person session outside an "
        "agent tool, or ask the owner to apply the change."
    )
    gh_passthrough_agent_refused: str = (
        "An agent cannot run {tool_path}. Only the owner can run this write command: "
        "run '{devops_path}' in a person session outside an agent tool, or ask the owner "
        "to apply the change."
    )


@dataclass(frozen=True)
class ConfigErrorMessages:
    secret_storage_failed: str = "Failed to store secret in OS keyring: {exc}"
    invalid_setting_key: str = "Invalid setting key '{key}'."
    config_file_not_found: str = "Config file not found at '{path}'."
    unknown_key: str = (
        "Unknown configuration key '{key}'{location}.{reason} Remove it with: {command}"
    )
    unknown_key_location: str = " at {path}:{line}"
    unknown_key_removed: str = " Release {release} removed it."
    unknown_key_renamed: str = " Setting {key} replaced it."
    unknown_key_serving: str = (
        " Per-model sampling and serving settings belong in a gateway deployment's "
        "litellm_params or the Ollama tag."
    )
    key_not_in_file: str = "The config file {path} does not hold the key '{key}'. Nothing changed."
    implement_effort_unknown: str = (
        "The setting roadmap.implement.effort holds '{value}'. That is no effort value. "
        "Use low, medium or high."
    )
    implement_effort_repeated: str = (
        "The setting roadmap.implement.effort holds '{value}' twice. Give each effort once."
    )
    service_api_token_missing: str = (
        "The credential service.api.cli_token has no value. Run `devops config set "
        "service.api.cli_token`, or `devops k8s push-secrets`, which makes the value."
    )
    service_api_unreachable: str = (
        "No URL of the roadmap Service is set, and no port-forward to it works: {detail} Set "
        "service.api.url (DEVOPS_CLI_SERVICE_API_URL)."
    )
    service_repo_invalid: str = (
        "The setting service.repos holds '{value}'. That is not a GitHub repository as owner/name."
    )
    service_repo_repeated: str = (
        "The setting service.repos names the repository {key} twice, as '{first}' and "
        "'{second}'. GitHub names ignore case. Give each repository once."
    )
    service_lane_name_invalid: str = (
        "The setting service.lanes holds the name '{value}'. Give each lane and each row as a "
        "lowercase name of letters, digits and underscores that starts with a letter."
    )
    service_lane_empty: str = (
        "The setting service.lanes gives the lane '{lane}' no row. Name at least one row."
    )
    service_lane_row_repeated: str = (
        "The setting service.lanes names the row '{row}' in the lanes '{first}' and '{second}'. "
        "Give each row in one lane."
    )
    service_lane_row_unknown: str = (
        "The setting service.lanes names the row '{row}' in the lane '{lane}'. The due table has "
        "no such row. The rows are: {rows}."
    )
    service_lane_name_of_row: str = (
        "The setting service.lanes names the lane '{lane}', which is the name of a row that the "
        "lane does not hold. Give the lane another name, or put the row '{lane}' into it."
    )
    infra_repo_invalid: str = (
        "The setting infra.repos holds the repo '{value}'. That is not a GitHub repository as "
        "owner/name."
    )
    project_file_invalid: str = (
        "The project file {file} of the repository is not valid: {reason}. Fix the file, or "
        "remove it to use the type template and detection."
    )
    ansible_config_invalid: str = (
        "The Ansible config {file} of the repository is not valid: {reason}. Fix the file, or "
        "remove it to use the project file and detection."
    )
    infra_repo_repeated: str = (
        "The setting infra.repos names the repository {key} twice, as '{first}' and "
        "'{second}'. GitHub names ignore case. Give each repository once."
    )
    not_yaml: str = "{action}: {path} is not valid YAML ({error_type}){location}."
    not_yaml_load: str = "Cannot load the settings"
    not_yaml_read: str = "Cannot read the config file"
    not_yaml_save: str = "Cannot save the settings"
    not_yaml_location: str = " at line {line}, column {column}"
    not_mapping: str = "Cannot load the settings: {path} does not hold a mapping of keys to values."
    override_row_mode: str = (
        "The override file {path} cannot set the row mode {key}: the merge of a person in "
        "the product base sets a row mode (ADR 0048)."
    )
    file_value_error: str = "Config file {path} cannot set {key}: {location}: {reason}"


@dataclass(frozen=True)
class K8sErrorMessages:
    context_not_found: str = "Kubernetes context '{context}' was not found."
    loki_not_json: str = (
        "Loki at loki.url answered with the content type {content_type}, not JSON. Set loki.url "
        "to the address of the Loki API, not of Grafana or of a sign-in page."
    )
    resource_lookup_failed: str = "Failed to lookup Kubernetes {resource}: {exc}"
    port_forward_failed: str = "Port-forwarding to {service}:{port} failed: {exc}"
    volume_not_found: str = "PersistentVolume '{name}' not found."
    tunnel_host_unset: str = (
        "Set k8s.tunnel_host to the hostname of the Kubernetes API route, for example "
        "'devops config set k8s.tunnel_host k8s.example.com'."
    )
    tunnel_cloudflared_missing: str = (
        "cloudflared is not on PATH. Install it "
        "(https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/)."
    )
    tunnel_login_failed: str = (
        "The Cloudflare Access login for {host} failed with exit code {code}."
    )
    tunnel_port_in_use: str = (
        "Another program listens on {listener}. Stop it, or give another port with --port."
    )
    tunnel_exited: str = (
        "cloudflared stopped with exit code {code} before {listener} accepted connections. Read "
        "its log: {log}"
    )
    tunnel_not_listening: str = (
        "{listener} did not accept connections in {seconds:g} s, so the forward was stopped. Read "
        "the cloudflared log: {log}"
    )
    tunnel_context_unread: str = (
        "The kubeconfig context {context} gives no cluster, user or CA data to copy."
    )
    probe_pod_failed: str = "The probe pod {pod} failed at step {step}: {detail}"
    probe_exec_failed: str = (
        "The probe for {role} did not run in pod {pod} (exit code {code}): {detail}. This is no "
        "evidence about the policy."
    )
    probe_pod_not_deleted: str = (
        "The probe pod {pod} was not deleted: {detail}. Delete it with: "
        "kubectl delete pod {pod} -n {namespace}"
    )
    probe_timeout: str = (
        "The probe of {url} in pod {pod} made no measurement in {seconds:g} s. Check the label of "
        "the pod and the network policy, then run the probe again."
    )
    probe_cluster_ip: str = "The ClusterIP of Service {service} cannot be read: {detail}"
    probe_forward_exited: str = (
        "kubectl port-forward to Service {service} stopped with exit code {code} before the "
        "service answered."
    )
    probe_forward_silent: str = (
        "Service {service} did not answer {path} through the forward in {seconds:g} s."
    )
    volume_not_orphaned_phase: str = (
        "PersistentVolume '{name}' phase is '{phase}' (must be Released or Failed)."
    )
    volume_not_orphaned_claim: str = (
        "PersistentVolumeClaim '{namespace}/{claim}' referenced by '{name}' still exists."
    )
    volume_not_orphaned_mount: str = "Pod '{namespace}/{pod}' mounts volume '{name}'."
    volume_reclaim_non_interactive: str = (
        "Non-interactive session requires --yes to confirm PersistentVolume reclaim."
    )
    environment_root_not_found: str = (
        "No environment tree is known. Add to infra.repos the checkout of the infra repo, whose "
        "{file} gives kubernetes.dir, or, if the command has the option {option}, give the "
        "Kubernetes folder of that repo with it."
    )
    environment_path_missing: str = (
        "The environment tree {root} has no {path}. Add to infra.repos the checkout of the infra "
        "repo that holds it, or, if the command has the option {option}, give the Kubernetes "
        "folder of that repo with it."
    )
    environment_applications_missing: str = (
        "The environment tree {root} has no Argo CD Application under {folders}. Add to "
        "infra.repos the checkout of the infra repo that holds them, or, if the command has the "
        "option {option}, give the Kubernetes folder of that repo with it."
    )
    environment_value_files_missing: str = (
        "The environment tree {root} has no Helm values file(s): {paths}. Add to infra.repos "
        "the checkout of the infra repo that holds them, or, if the command has the option "
        "{option}, give the Kubernetes folder of that repo with it."
    )
    environment_root_ambiguous: str = (
        "Two or more infra repos give an environment tree: {roots}. Keep one of them in "
        "infra.repos, or, if the command has the option {option}, give the one to read with it."
    )
    chart_version_not_pinned: str = (
        "No Argo CD Application under {folders} pins the chart of release {release}. Add the "
        "Application of the chart with its targetRevision in the infra repo, or give --k8s-dir "
        "with the tree that holds it."
    )
    application_not_found: str = (
        "Stack {stack} builds the path sources of the Argo CD Application {application}, and no "
        "Application under {folders} has that name. Add the Application in the infra repo, or "
        "give --k8s-dir with the tree that holds it."
    )
    path_source_leaves_repository: str = (
        "The path {path} of the git source {repo} goes out of the folder of its repository, and "
        "Argo CD builds no such path. Give a path in the repository."
    )
    product_root_not_found: str = (
        "The product base of devops-cli is not at {path}. Run the command in a checkout of "
        "devops-cli, or give {option} with its k8s/devops folder."
    )
    helm_pending_read_failed: str = (
        "Cannot read the pending Helm releases in namespace '{namespace}': {detail}"
    )
    helm_recovery_failed: str = (
        "Helm release '{release}' in namespace '{namespace}' is still pending and its recovery "
        "command failed: {detail}"
    )
    helm_timeout_invalid: str = (
        "The value '{value}' of --timeout is not a Go duration of more than zero, such as 90s, "
        "10m or 1h30m"
    )
    product_base_not_kustomization: str = (
        "The product base at {path} holds no kustomization.yaml, and deploy-stack builds it with "
        "Kustomize, as Argo CD builds it. Give {option} with the folder of the base that holds "
        "its kustomization."
    )


@dataclass(frozen=True)
class SSHErrorMessages:
    key_already_exists: str = "Key already exists: {key_path}"
    public_key_not_found: str = "Public key not found: {pub_path}"
    failed_to_register_key: str = "Failed to register key on GitHub: {error}"
    registration_failed: str = "GitHub key registration failed: {exc}"


@dataclass(frozen=True)
class WorkspaceErrorMessages:
    file_too_large: str = (
        "Workspace file too large to load: {ws_file}. It was left unchanged; "
        "run 'devops workspace generate' to rebuild it."
    )
    malformed: str = (
        "Workspace file {ws_file} has no 'folders' list. It was left unchanged; "
        "fix it or run 'devops workspace generate' to rebuild it."
    )
    corrupted: str = (
        "Workspace file {ws_file} is not UTF-8 JSON; comments and trailing commas are not "
        "supported. It was left unchanged; fix it or run 'devops workspace generate' to "
        "rebuild it."
    )
    outside_roots: str = "Error: Cannot add path '{path}' outside allowed workspace roots."
    outside_boundary: str = "Cannot write workspace file '{path}' outside boundary."
    already_present: str = "Already in workspace: {path}"
    not_present: str = "Not found in workspace: {path}"
    repos_not_found: str = "Repos directory not found: {path}"
    file_not_found: str = "Workspace file not found: {ws_file}"
    cannot_write_outside: str = "Cannot write workspace file '{path}' outside boundary."


@dataclass(frozen=True)
class UVErrorMessages:
    no_version_provided: str = "No Python version provided and .python-version is missing."
    invalid_version_format: str = "Invalid Python version format: {version}"
    missing_command: str = "Missing command. Example: devops uv run -- pytest -q"


@dataclass(frozen=True)
class KustomizeErrorMessages:
    path_not_exists: str = "Path '{path}' does not exist."


@dataclass(frozen=True)
class ToolErrorMessages:
    download_failed: str = "Error downloading {name} from {url}: {exc}"
    tool_binary_not_found: str = "Required tool binary '{name}' was not found in PATH."
    access_denied_outside_workspace: str = "Access Denied: {path} is outside workspace."
    file_not_found: str = "File not found: {path}"
    error_reading_file: str = "Error reading file: {exc}"
    tool_execution_failed: str = "{tool} execution failed: {exc}"
    child_start_refused: str = "Cannot start a child: devops stops its children for SIGTERM."


@dataclass(frozen=True)
class ArgoErrorMessages:
    url_not_configured: str = "ArgoCD URL not configured. Run: devops config set argocd.url <url>"
    connect_failed: str = "Failed to connect to ArgoCD: {exc}"
    app_not_found: str = "Application '{name}' not found."
    watched_path_empty: str = (
        "No manifest and no change of one under {paths}. A report on such a path would read "
        "nothing. Give a path that holds manifests."
    )


@dataclass(frozen=True)
class DevcontainerErrorMessages:
    manifest_not_found: str = "DevContainer manifest not found: {path}"
    parse_failed: str = "Failed to parse DevContainer manifest JSON in {path}: {exc}"
    validation_failed: str = "DevContainer manifest validation failed for {path}:"
    no_devcontainer_found: str = "No devcontainer.json found: {path}"
    invalid_json: str = "Invalid JSON in {path}: {exc}"
    keyring_unavailable: str = (
        "No keyring in this container: DBUS_SESSION_BUS_ADDRESS is unset or "
        "gnome-keyring is not installed. Rebuild the devcontainer."
    )
    keyring_empty_password: str = (
        "Refusing an empty password: the keyring would store every secret in plain text."
    )
    keyring_password_mismatch: str = "Passwords do not match; the keyring was not created."
    keyring_wrong_password: str = (
        "Wrong password; the keyring is still locked. Copies from earlier unlocks are in "
        "{backups}: to go back to one, copy it over {path} and run "
        "'devops devcontainer unlock-keyring'. To reset the keyring, "
        "move {path} to a backup file and run 'devops devcontainer unlock-keyring'."
    )
    keyring_not_created: str = "The keyring could not be created or reached over D-Bus."
    state_archive_exists: str = "{path} already exists. Give the path of a new file."
    state_nothing_to_export: str = (
        "Found no agent state that an archive can hold. The settings and memory notes of Claude Code "
        "and Kilo are missing, or each file is a link or holds a secret."
    )
    state_archive_unreadable: str = "Cannot read the archive {path}: {reason}"
    state_member_refused: str = (
        "Refused the archive: {member} is not a file that export-state writes. No file changed."
    )
    state_map_form: str = "Give --map as OLD=NEW with two absolute paths, not {value}."
    state_map_unused: str = (
        "The archive holds no memory folder for the checkout {path}. No file changed."
    )
    state_path_too_long: str = (
        "Claude Code shortens the folder name of a checkout path over {limit} characters, so the "
        "name for {path} is not known. Use a shorter path."
    )
    state_path_twice: str = "Two files of the archive go to {path}. No file changed."
    state_map_missing_new: str = (
        "The new path {path} of --map is no folder on this workstation. No file changed."
    )
    state_workspace_missing: str = (
        "The archive holds files of a workspace folder. Give the folder for them with --workspace: "
        "it must exist, and it cannot be the home folder or in a git repository. No file changed."
    )
    backup_no_repository: str = (
        "No repository for the backup. Run `devops config set devcontainer.backup_repository "
        "<restic repository>`."
    )
    backup_no_credential: str = (
        "No value for {keys}. Run `devops config set <key>` for each one. If the keyring is "
        "locked, run `devops devcontainer unlock-keyring` first."
    )
    backup_repository_missing: str = (
        "The setting devcontainer.backup_repository names no restic repository. To make a new one "
        "there, run `devops devcontainer backup-state --init`."
    )
    backup_failed: str = "restic failed with exit code {code}: {reason}."
    backup_no_answer: str = "The backup store gave no answer in {seconds:.0f} seconds."
    backup_loses: str = (
        "The newest snapshot holds {paths}, and a new one would not. If you lost these files, run "
        "`devops devcontainer restore-state` first."
    )
    backup_unfinished: str = "The backup did not end."
    backup_runs: str = "A backup of this workspace already runs."


@dataclass(frozen=True)
class DockerErrorMessages:
    cannot_connect: str = "Cannot connect to Docker: {exc}"
    invalid_image_name: str = "Invalid Docker image name format: '{image}'"
    push_failed: str = "Docker push failed: {error}"
    podman_no_build_cache: str = "Podman keeps no BuildKit cache; its build layers are images, and `devops docker prune` removes the dangling ones."


@dataclass(frozen=True)
class GrafanaErrorMessages:
    url_not_configured: str = "Grafana URL not configured. Run: devops config set grafana.url <url>"
    invalid_uid: str = "Invalid Dashboard UID: alphanumeric, hyphens, and underscores only."
    invalid_output_path: str = "Invalid output path: path traversal not allowed."
    file_too_large: str = "File '{path}' exceeds maximum allowed size ({max_bytes} bytes)."
    parse_failed: str = "Failed to parse dashboard JSON file '{path}': {exc}"
    invalid_json_object: str = "Invalid dashboard JSON in '{path}': expected JSON object."
    sync_failed: str = "Failed to sync '{file}': {exc}"
    dashboards_not_found: str = "Dashboard path not found: {path}"
    generate_invalid_spec: str = "Invalid dashboard spec '{path}': {exc}"
    generate_drift: str = "Generated dashboard artifacts out of date: {paths}. Run: devops grafana dashboards generate {spec}"
    loki_datasource_count: str = (
        "Grafana has {count} Loki datasources (expected exactly 1). "
        "Set `loki.url` or pass `--loki-url`."
    )


@dataclass(frozen=True)
class HTTPErrorMessages:
    service_failed: str = "{service} failed after {attempts} in {seconds:.1f} s: {problem}. {hint}"
    one_attempt: str = "1 attempt"
    attempts: str = "{count} attempts"
    status: str = "HTTP {status} {reason}"
    status_detail: str = "HTTP {status} {reason}: {detail}"
    network: str = "{error_type}: {error}"
    hint_rate_limited: str = "The service limits the rate of requests: wait, then try again."
    hint_refused: str = "The service refused the request: correct the request, then try again."
    hint_not_ready: str = "The service is not ready: try again, or examine its pod."
    hint_no_answer: str = (
        "The service did not answer: make sure that {setting} is correct and that its pod runs, "
        "then try again."
    )
    hint_no_answer_address: str = (
        "The service did not answer: make sure that its address is correct and that its pod "
        "runs, then try again."
    )
    service_answer_invalid: str = (
        "The answer of GET {path} does not fit the response model of the route: {detail}"
    )


@dataclass(frozen=True)
class MCPErrorMessages:
    invalid_transport: str = (
        "Invalid transport '{transport}'. Choose 'stdio', 'sse' or 'streamable-http'."
    )
    hyphen_prefixed_argument: str = (
        "Invalid value for '{name}': must not start with a hyphen. "
        "Hyphen-prefixed values could be interpreted as flags by the underlying command."
    )
    not_a_devops_command: str = (
        "The MCP dispatcher runs only a devops command. '{program}' is not one."
    )
    nul_byte_in_command: str = (
        "The MCP dispatcher refuses a command argument that holds a NUL byte."
    )
    integer_below_minimum: str = "Invalid value for '{name}': {value}. Must be >= {min_val}."
    integer_above_maximum: str = "Invalid value for '{name}': {value}. Must be <= {max_val}."
    unknown_provider: str = "Invalid value for 'provider': use one of {choices}."
    model_names_endpoint: str = (
        "Invalid value for 'models': an entry with '@' names the server that gets the "
        "requests of the benchmark, which only the command line may choose. "
        "Name each model alone; it runs on the configured servers."
    )
    path_outside_root: str = (
        "Invalid value for '{name}': the path must resolve inside the server work tree '{root}'."
    )
    conflicting_symbol_and_pattern: str = (
        "Cannot specify both 'symbol' and 'pattern'; provide one or the other."
    )
    security_non_loopback: str = (
        "Refusing to bind {transport} transport to non-loopback host '{host}' by default. "
        "Use allow_remote=True to permit external host binding."
    )
    token_required: str = (
        "Refusing to start the streamable-http transport: no bearer token is set. "
        "Set mcp.token (DEVOPS_CLI_MCP_TOKEN, or `devops config set mcp.token`)."
    )
    token_too_short: str = (
        "Refusing to start the streamable-http transport: mcp.token has fewer than "
        "{minimum} characters."
    )
    brain_token_required: str = (
        "Refusing to start the brain role: no bearer token is set. "
        "Set roadmap.brain.token (DEVOPS_CLI_ROADMAP_BRAIN_TOKEN, "
        "or `devops config set roadmap.brain.token`)."
    )
    brain_token_too_short: str = (
        "Refusing to start the brain role: roadmap.brain.token has fewer than {minimum} characters."
    )
    unknown_role: str = "The role '{role}' is not served over the network. Use brain or no role."


@dataclass(frozen=True)
class TLSErrorMessages:
    cert_not_found: str = "Error: Certificate file not found: {path}"
    ca_not_found: str = "Error: CA certificate file not found: {path}"
    verification_failed: str = "Verification Failed: [accent]{cert}[/accent] is invalid or not signed by [accent]{ca}[/accent]"


@dataclass(frozen=True)
class PrometheusErrorMessages:
    url_not_configured: str = (
        "Prometheus URL not configured. Run: devops config set prometheus.url <url>"
    )
    expr_too_long: str = "PromQL expression exceeds maximum length of {max_len} characters."
    invalid_promql: str = "Invalid PromQL expression: {errors}"
    invalid_duration: str = (
        "Invalid Prometheus duration '{value}'. Use whole numbers with the units y, w, d, h, m, s "
        "and ms in this order, such as 1h30m, or a number of seconds."
    )
    unexpected_content_type: str = "Unexpected Content-Type '{content_type}' from Prometheus API."
    query_failed: str = "Query failed: {error}"
    invalid_time_option: str = (
        "Invalid time '{value}'. Use a relative duration (such as 30m, 1h, 7d), "
        "a Unix timestamp in seconds, or an RFC 3339 timestamp."
    )


@dataclass(frozen=True)
class RAGErrorMessages:
    cannot_connect_store: str = "Cannot connect to Qdrant vector store at {url}"
    path_not_found: str = "Path not found: {path}"
    collection_not_found: str = (
        "Qdrant answered 404 for the collection {collection}. The collection does not exist, "
        "or the Qdrant address is wrong. To build the RAG index, run `devops ai rag index`. "
        "To check the address, read the setting `qdrant.url`."
    )
    server_too_old: str = (
        "Qdrant server version {version} is below {required}, which a new collection and the "
        "`code` full-text index require. Upgrade Qdrant to {required} or later and run the command "
        "again."
    )
    origin_path_no_repository: str = "The path {path} of a GitHub origin is no owner/name."
    git_remote_failed: str = "git remote exited with status {status}."
    origin_host_not_plain: str = (
        "The host {host!r} of the origin is no plain host name, so ssh -G does not run for it."
    )
    ssh_resolve_failed: str = "ssh -G failed for the host {host} (status {status}): {reason}."
    ssh_resolve_no_hostname: str = "ssh -G printed no host name for the host {host}."
    filter_any_of_empty: str = (
        "A RAG filter `any_of` needs a list of one or more mappings that each name a field."
    )
    filter_match_any_empty: str = "A RAG filter `match_any` needs one or more values for {field}."
    filter_match_any_shape: str = (
        "A RAG filter `match_any` needs a mapping of each field to a list of values. "
        "The value of {field} has another shape."
    )
    filter_must_not_shape: str = (
        "A RAG filter `must_not` needs a mapping of each field to the value that it must not hold."
    )
    filter_must_range_shape: str = (
        "A RAG filter `must_range` needs a mapping of each field to a mapping of bounds, "
        "with one or more of gt, gte, lt and lte. The value of {field} has another shape."
    )
    fetch_details_failed: str = "Could not fetch collection details: {exc}"
    embedding_failed: str = "Embedding model {model} produced no embeddings: {failures}"
    embedding_endpoint_status: str = "{endpoint} answered HTTP {status}: {body}"
    embedding_endpoint_malformed: str = (
        "{endpoint} returned {received} embeddings for {expected} texts"
    )
    embedding_endpoint_error: str = "{endpoint} failed: {error}"
    embedding_no_provider: str = (
        "Embedding model {model} has no provider: the embedding task's provider '{provider}' "
        "is not ollama, openai, copilot or gateway, and no Ollama URLs are set. "
        "Set ai.tasks.embedding.provider"
    )
    embedding_no_ollama_urls: str = (
        "Embedding model {model} has no Ollama URL: ai.provider is '{provider}' and "
        "ai.ollama_urls is empty. Set ai.ollama_urls"
    )
    batch_failed: str = "Failed to embed batch from '{first_file}' to '{last_file}': {error}"
    batches_skipped: str = (
        "Failed to embed {batches} batch(es). The index does not hold the {count} file(s) below, "
        "and holds the other files. The next run tries these files again. First error: "
        "{error}\n{files}"
    )
    endpoint_down: str = (
        "Stopped the index: the embedding endpoint is not available. {failed} batch(es) in a row "
        "failed each attempt with a transient error, after {embedded} batch(es) of the run got "
        "vectors. The index does not hold the {count} file(s) below, or the files after them. "
        "The next run tries these files again. Last error: {error}\n{files}"
    )


@dataclass(frozen=True)
class TfErrorMessages:
    binary_not_found: str = "Neither 'tofu' nor 'terraform' binary was found in PATH."
    unsupported_cloud_provider: str = (
        "Unsupported cloud provider '{provider}'. Supported providers: aws, azure, gcp"
    )
    agent_access_refused: str = (
        "An agent cannot run {action} on the tf/github stack {stack}: its agent access level is "
        "{level}, and {action} needs {needed}. Only a person configures {key}."
    )
    agent_sensitive_read_refused: str = (
        "An agent cannot run {detail}: only a person may read sensitive OpenTofu values "
        "(AGENTS.md). Ask a person to run this command."
    )
    agent_access_invalid: str = "Invalid {key} value {value!r}: expected plan or apply."
    core_budget_below_floor: str = (
        "Cannot run tf/github stack plan: GitHub core budget has {remaining} remaining, below the "
        "floor of {floor} (resets {reset})."
    )
    reader_credentials_missing: str = (
        "Cannot run agent plan on tf/github stack: reader App credentials are incomplete. Set "
        "{app_id_key}, {installation_id_key}, and {private_key_key}; devops-cli never falls "
        "back to writer App credentials."
    )
    drift_stacks_none: str = (
        "No entry of {key} has a repo and a path under {prefix}. Thus the GitHub settings drift "
        "run has no stack to plan. Add an entry, for example {{path: {prefix}<owner>, repo: "
        "<owner>/<repo>}}, or suspend the CronWorkflow github-settings-drift."
    )
    reader_token_failed: str = (
        "Cannot mint installation token for tf.github_reader ({reason}). Check "
        "tf.github_reader.app_id, tf.github_reader.installation_id, and "
        "tf.github_reader.private_key."
    )
    converge_root_refused: str = (
        "devops tf converge does not run on {root}. It runs on these roots only: {allowed}."
    )
    converge_origin_refused: str = (
        "The checkout of {root} has the origin {origin}. devops tf converge runs on {root} only "
        "from a checkout of {expected}."
    )
    converge_checkout_refused: str = (
        "devops tf converge runs only from branch {branch} at {remote}/{branch} with a clean "
        "tree: {reason}."
    )
    converge_token_refused: str = (
        "devops tf converge needs a valid GitHub token. Run gh auth login, or set GITHUB_TOKEN. "
        "Detail: {reason}"
    )
    converge_kube_refused: str = (
        "devops tf converge cannot reach the state in the namespace {namespace} ({reason}). "
        "Set the current kube context with kubectl config use-context, or set KUBE_CONFIG_PATH."
    )
    converge_quality_incomplete: str = (
        "The ruleset {ruleset} of {repo} exists but does not hold what ruleset main holds: "
        "{rules}. Moving the rules would leave the branch with less protection. The command "
        "changed nothing in {repo}: fix {ruleset} by hand, then run the command again."
    )
    converge_move_unverified: str = (
        "The ruleset {main} of {repo} still holds {rules} after the move. The backup of {main} "
        "is {backup}."
    )
    converge_step_failed: str = "The step {step} stopped with exit code {code}: {detail}"
    child_failed: str = "{command} stopped with exit code {code}: {detail}"
    child_no_output: str = "it wrote no output"
    child_wrote_to_terminal: str = "its output is above"
    drift_plan_not_json: str = (
        "{command} wrote no JSON object, so the drift of the saved plan cannot be read"
    )
    converge_counts_refused: str = (
        "The plan holds {add} to add, {change} to change and {destroy} to destroy. The command "
        "allows 0 to destroy, 0 replaces, and create/update changes only on resource types: "
        "{allowed}. Not allowed: {refused}. It stopped before the apply and changed nothing in the "
        "state. The move of the rules to quality ran before the plan and stays done: each rule is "
        "still in force, and the old main is in the backup folder. Fix the entry in the root, not "
        "GitHub, then run the command again."
    )
    converge_drift_remains: str = (
        "The apply is done, but the drift check still reports a difference: {detail}"
    )
    converge_ruleset_changed: str = (
        "The apply changed {count} ruleset field(s) that the plan did not change: {fields}. The "
        "command cannot prevent the change, so it stopped after the apply. The answer of GitHub "
        "before the apply is in the backup file of each field. Fix the field in the root, or wait "
        "for a provider release that models it, then run the command again."
    )
    converge_ruleset_unnamed: str = (
        "The plan updates the ruleset {address}, but it names no {field}, so the command cannot "
        "read the ruleset before the apply. It stopped before the apply and changed nothing. "
        "Check the plan of the root, then run the command again."
    )
    converge_plan_review_args: str = (
        "Pass both --plan-file and --reviewed-sha256 together to apply a reviewed plan."
    )
    converge_plan_review_unsupported: str = (
        "The root {root} runs in one command and accepts no --plan-file or --reviewed-sha256."
    )
    converge_plan_file_missing: str = "The saved plan file {plan_file} does not exist."
    converge_plan_sha_mismatch: str = (
        "The saved plan {plan_file} has SHA-256 {actual}, which differs from the reviewed digest "
        "{expected}."
    )


@dataclass(frozen=True)
class InfraErrorMessages:
    agent_access_refused: str = (
        "An agent cannot set the agent access level of an infra repo to {level}. Only a person "
        "sets a level above none, in the setting {key}. Run the command again with no "
        "--agent-access, or ask a person to run it."
    )
    repo_not_found: str = (
        "No checkout of the infra repo {repo} is at {path}. Clone it there, or give its folder "
        "with --path."
    )
    path_not_a_folder: str = (
        "{path} is not a folder. Give the folder of the checkout of the infra repo."
    )
    read_failed: str = "{command} stopped with exit code {code}: {detail}"
    collection_install_timed_out: str = (
        "ansible-galaxy collection install timed out after {seconds:g} s."
    )
    collection_git_unsupported: str = (
        "{cause} The requirements file names Git collections ({collections}), and the runner "
        "agent holds no Git credential (ADR 0061). Use a public Git remote or a source that "
        "needs no credential: type: galaxy, type: file, type: dir, type: subdirs, or type: url."
    )
    no_default_branch: str = (
        "The checkout at {path} records no default branch of origin ({ref}). Run git -C {path} "
        "remote set-head origin --auto, then run the command again."
    )
    export_failed: str = "The files of commit {commit} do not unpack: {reason}"
    agent_access_too_low: str = (
        "An agent cannot run {action} on the infra repo {repo}: its agent access level is "
        "{level}, and {action} needs {needed}. Only a person raises the level, in the setting "
        "{key}."
    )
    tool_missing: str = (
        "No Ansible tool environment is installed: no ansible-runner is on PATH. Install "
        "ansible-core and ansible-runner "
        "(https://ansible.readthedocs.io/projects/runner/en/stable/install/)."
    )
    no_inventory: str = (
        "The project profile of {repo} names no inventory. Run devops infra onboard {repo} for "
        "the step."
    )
    no_kube_context: str = (
        "The infra repo {repo} has no kube context in infra.repos. Run devops infra onboard "
        "{repo} --kube-context <name> --confirm."
    )
    read_not_json: str = "{command} did not print the JSON that devops reads."
    no_origin: str = (
        "The checkout at {path} has no GitHub remote origin. Give the repository as owner/name "
        "and its folder with --path."
    )
    ref_not_found: str = (
        "The remote origin of the checkout at {path} holds no ref {ref}. Give a branch of origin, "
        "pull/<number>/head or a commit SHA. {reason}"
    )
    clone_failed: str = "The clone of the infra repo {repo} into {path} failed: {detail}"
    phase_key_missing: str = (
        "The agent phase has no SSH key for the infra repo {repo}: no file of {folder} has the "
        "prefix {prefix}, and ANSIBLE_SSH_PRIVATE_KEY_FILE names no file. Store the key in Secret "
        "devops/infra-ssh-key (key id_ed25519), or make one with devops ssh."
    )
    playbook_not_found: str = (
        "{playbook} is not a playbook file of the infra repo. Give its path from the repo root, "
        "such as ansible/playbooks/site.yaml."
    )
    host_key_scan_failed: str = (
        "ssh-keyscan for host {host} stopped with exit code {code}: {detail}"
    )
    host_key_scan_empty: str = "ssh-keyscan returned no host key for host {host}."
    # `devops infra apply` (#5125): the guards that refuse an apply before it changes a host.
    apply_plan_id_invalid: str = (
        "{id} is not a plan id. Give the id of 64 hexadecimal characters that devops infra plan "
        "printed."
    )
    apply_plan_not_found: str = (
        "No saved plan of {repo} has the id {id}. Run devops infra plan, then apply the id that it "
        "prints."
    )
    apply_plan_not_readable: str = (
        "The plan record {path} does not read as a record of devops infra plan. Plan again."
    )
    apply_plan_hash_differs: str = (
        "The facts of the plan record {id} give the id {hash}: the record changed after the plan. "
        "Plan again."
    )
    apply_plan_failed: str = (
        "The plan {id} failed, so it cannot be applied. Fix the failure, then plan again."
    )
    apply_plan_too_old: str = (
        "The plan {id} ran at {created}, more than {hours} hours ago (infra.plan_max_age_hours). "
        "Plan again."
    )
    apply_plan_differs: str = (
        "The {name} of the plan {id} is {planned}, not {given}. Give the {name} of the plan, or "
        "plan again."
    )
    apply_not_approved: str = "Nothing changed: the apply of the plan {id} was not approved."
    apply_commit_not_on_origin: str = (
        "The remote origin holds no commit {commit} of the plan ({ref}). Plan a commit that origin "
        "holds."
    )
    apply_agent_branch: str = (
        "An agent applies only a commit of the default branch of origin, or at agent access full "
        "the head of an open pull request. The plan has the commit {commit} of {ref}."
    )
    apply_agent_pull_not_open: str = (
        "An agent applies the head of a pull request only while the pull request is open and its "
        "head is the commit of the plan. Pull request {number} is {state} at {head}, and the plan "
        "has {commit}."
    )
    apply_host_key_checks_off: str = (
        "An agent apply needs host key checks on, and the commit of the plan turns them off: "
        "{found}. Turn them on in the infra repo, then plan again."
    )
    apply_unhealthy: str = "The cluster is not healthy, so the apply starts no host: {problems}"
    # `devops infra node` (#5128): the guards that refuse a node command before it changes a node.
    node_host_unknown: str = (
        "{host} is not a host of the inventory of {repo}. Give each host as the inventory names "
        "it; devops infra status {repo} shows them."
    )
    node_host_offline: str = (
        "{host} is in the group {group} of hosts out of service in the inventory of {repo}, so no "
        "node command reaches it."
    )
    node_no_unit: str = (
        "{host} sets no {variable}, so devops infra node restart does not know which unit to "
        "restart. Set {variable} for the host in the inventory of {repo}, such as k3s-agent."
    )
    node_unit_invalid: str = (
        "{variable} of {host} gives {unit!r}, which is not a systemd unit name. Use only letters, "
        "digits and the characters :_.@-."
    )
    node_unit_unread: str = "Ansible did not give {variable} of {host}: {reason}"
    node_force_agent: str = (
        "An agent cannot give --force to devops infra node {operation}: with --force, the drain "
        "deletes each pod that no controller owns, and the pod does not come back. Only a person "
        "gives --force. Run the command again with no --force, or ask a person to run it."
    )
    node_host_key_checks_off: str = (
        "An agent run of devops infra node {operation} needs host key checks on, and the default "
        "branch of {repo} turns them off: {found}. Turn them on in the infra repo."
    )


@dataclass(frozen=True)
class PRErrorMessages:
    list_failed: str = "Failed to list PRs: {error}"
    invalid_number: str = "Invalid PR number: {number}"
    no_pr_for_branch: str = "No open pull request found for current branch '{branch}'."


@dataclass(frozen=True)
class DashboardErrorMessages:
    unknown_tab: str = "Unknown tab '{value}': use one of {choices}."


@dataclass(frozen=True)
class TestErrorMessages:
    k6_not_found: str = "k6 binary not found in PATH. Install k6 (e.g. apt install k6 or brew install k6) to run load tests."
    load_test_failed: str = "Load test failed with exit code {code}."


@dataclass(frozen=True)
class ErrorCatalog:
    ai: AIErrorMessages = field(default_factory=AIErrorMessages)
    git: GitErrorMessages = field(default_factory=GitErrorMessages)
    config: ConfigErrorMessages = field(default_factory=ConfigErrorMessages)
    k8s: K8sErrorMessages = field(default_factory=K8sErrorMessages)
    ssh: SSHErrorMessages = field(default_factory=SSHErrorMessages)
    workspace: WorkspaceErrorMessages = field(default_factory=WorkspaceErrorMessages)
    uv: UVErrorMessages = field(default_factory=UVErrorMessages)
    kustomize: KustomizeErrorMessages = field(default_factory=KustomizeErrorMessages)
    tools: ToolErrorMessages = field(default_factory=ToolErrorMessages)
    argo: ArgoErrorMessages = field(default_factory=ArgoErrorMessages)
    devcontainer: DevcontainerErrorMessages = field(default_factory=DevcontainerErrorMessages)
    docker: DockerErrorMessages = field(default_factory=DockerErrorMessages)
    grafana: GrafanaErrorMessages = field(default_factory=GrafanaErrorMessages)
    http: HTTPErrorMessages = field(default_factory=HTTPErrorMessages)
    mcp: MCPErrorMessages = field(default_factory=MCPErrorMessages)
    tls: TLSErrorMessages = field(default_factory=TLSErrorMessages)
    prometheus: PrometheusErrorMessages = field(default_factory=PrometheusErrorMessages)
    rag: RAGErrorMessages = field(default_factory=RAGErrorMessages)
    tf: TfErrorMessages = field(default_factory=TfErrorMessages)
    infra: InfraErrorMessages = field(default_factory=InfraErrorMessages)
    pr: PRErrorMessages = field(default_factory=PRErrorMessages)
    test: TestErrorMessages = field(default_factory=TestErrorMessages)
    dashboard: DashboardErrorMessages = field(default_factory=DashboardErrorMessages)


ERRORS = ErrorCatalog()
