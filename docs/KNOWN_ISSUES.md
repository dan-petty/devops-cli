# Known issues & operational policy — devops-cli

Captures operational edge cases, intentional design trade-offs, and mitigations in `devops-cli`.

---

## Operational issues & mitigations

### 1. Non-Interactive GitHub CLI authentication timeout
- **Context**: `_lookup_github_token()` runs `gh auth token` with a 5.0 s timeout (`DEFAULT_GH_AUTH_TOKEN_TIMEOUT_SECONDS = 5.0`, tried `DEFAULT_GH_AUTH_TOKEN_ATTEMPTS = 2` times). If keyring unlock stalls or corporate SSO gateways require interactive browser auth, `gh` times out.
- **Mitigation**: Execute `gh auth login` in terminal prior to `devops` commands, or set `GH_TOKEN` or `GITHUB_TOKEN` in the environment so `devops` does not wait on `gh auth token`.

### 2. egress controls for internal Service URLs (SSRF safety)
- **Context**: Every HTTP client is built by `devops_cli.http.entry` and checked at the connect against its egress level. Configured services (AI providers, Qdrant, Grafana, Prometheus, ArgoCD) use the configured egress level, which admits loopback (`localhost`, `127.0.0.0/8`, `::1`). Connecting to private addresses requires `ai.allow_private_network: true`. Kept pre-flight checks (Qdrant, kubectl manifest apply, container engine endpoint, config init wizard) call `vet_addresses` directly at their level.
- **Mitigation**: Set `ai.allow_private_network: true`, or `DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK=true` in environment or devcontainer.

### 3. large workspace iteration bounds
- **Context**: Scanning workspace repositories or directories with nested symlinks can increase pagination latency.
- **Mitigation**: `review.py` and `iter_workspace_repos()` enforce path bounds and skip ignored paths via `git ls-files` and `.gitignore` filtering.

### 4. optional SDK dependency imports
- **Context**: `devops k8s` and `devops docker` rely on optional `kubernetes` and `docker` SDKs. Missing packages raise clear error messages.
- **Mitigation**: Run `uv sync` inside Dev Container to install all optional dependencies in `pyproject.toml`.

### 5. local workstation vs production container model
- **Context**: Designed specifically for local DevOps workstations. Uses high timeouts (`DEFAULT_REVIEW_TIMEOUT_SECONDS = 1200.0`) for CPU/GPU Ollama, bind-mounts host `~/.ssh` into `.devcontainer` for key rotation and SSH agent usage, and uses OS keyring for secret isolation. Direct bind mounts of host SSH configuration serve developer convenience in local dev environments.
- **Mitigation**: High workstation timeouts and host SSH mounts are accepted design trade-offs for local devcontainers.

### 6. GitHub SSH host key pinning & OpenSSH native verification
- **Context**: GitHub's published OpenSSH host keys (`CONST_GITHUB_KNOWN_HOSTS_LINES`) are written directly to `~/.ssh/known_hosts` on clone operations, allowing OpenSSH to natively verify host keys against pinned values rather than performing dynamic network scans.
- **Mitigation**: Pinned keys are automatically seeded into `~/.ssh/known_hosts` once per process. For third-party or custom git hosts, pre-populate `~/.ssh/known_hosts` on developer workstations or container build images.

### 7. AI review False-Positive detection & invalidation feedback loop
- **Context**: Review and analysis stages may occasionally flag legacy syntax (e.g. Python 2 comma-separated exception handling), flag pre-submission secret redaction placeholders (`<masked-*>`, `[REDACTED]`, `${{ secrets.* }}`), or cite historical research/evidence notes (`evidence/`, `docs/agent/archive/`) as live vulnerabilities.
- **Mitigation**: An agent that evaluates the finding records the verdict with `devops ai review verify <session> --index <n> --status INVALIDATED --reason "..."`, with the number `devops ai review findings` shows; it labels that session and nothing else, since there is no learned catalog. A false positive that recurs becomes a `[[suppressions]]` entry in `.devops/review.toml` with a rule, a path, a reason and an expiry, or a change to the tool's configuration or the prompt that let it through. `devops ai review export-feedback` appends the verdicts to `.data/feedback_dataset.jsonl`.

### 8. Python 3.14 PEP 758 Multi-Exception syntax & Pydantic mutable default invariants
- **Context**: Under Python 3.14+ (PEP 758), `except` and `except*` expressions allow brackets to be omitted when catching multiple exceptions without an `as` clause (e.g., `except Err1, Err2:`), which modern formatters like Ruff format by default. LLM reviewers frequently hallucinate that bracketless multi-exception syntax is legacy Python 2 or a syntax error. Additionally, Pydantic models must use `Field(default_factory=list|dict)` rather than mutable collections (`[]`, `{}`) for field defaults.
- **Mitigation**: The tools that parse Python run at the project's own version and accept PEP 758 syntax as valid Python 3.14+ grammar (#873, #1143); a claim otherwise stays unverified until a person judges it. Pydantic models enforce `Field(default_factory=...)`.

---

## Remediation cost vs. operational impact matrix

| Known Issue / Edge Case | Security / Ops Impact | Resolution Effort | Recommended Action |
| --- | --- | --- | --- |
| **1. GitHub CLI SSO Timeout** | Medium (auth failure if unauthenticated) | Low | **Keep Workaround**: Pre-auth via `gh auth login`; env var override provided. |
| **2. Private Network Egress (SSRF)** | High (default SSRF safety) | Low | **Keep Safe Default**: `DEVOPS_CLI_AI_ALLOW_PRIVATE_NETWORK=true` explicit opt-in. |
| **3. Large Workspace Iteration** | Low (performance edge case) | Low | **Keep Path Guards**: `iter_workspace_repos()` and `.gitignore` bounds filtering. |
| **4. Optional SDK Dependencies** | Low (setup error) | Low | **Keep Env Guard**: `uv sync` ensures full SDK availability. |
| **5. Local Workstation Design Policy** | Low (architectural trade-off) | Low | **Keep DevContainer Policy**: Workspace bounds secure file access; SSH mounts serve local model. |
| **6. GitHub SSH Host Key Pinning** | Low (OpenSSH enforces pinned keys natively) | Low | **Automated Pinning**: GitHub published keys are seeded to `~/.ssh/known_hosts` on clone. |
| **7. AI Review False-Positive Tuning** | Low (prompt noise on non-code assets) | Low | **Suppressions**: Record a recurring false positive as a `.devops/review.toml` suppression with a reason and an expiry. |
| **8. Multi-Exception Syntax & Model Defaults** | Low (LLM hallucination on PEP 758) | Low | **PEP 758 Awareness**: Permit `except A, B:` without brackets in Python 3.14+; enforce `Field(default_factory=...)`. |
