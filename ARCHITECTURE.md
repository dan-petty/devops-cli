# System architecture & technical design — devops-cli

This document shows how `devops-cli` is built: its parts, how data moves between them, and where the security limits are.

---

## 1. High-Level system architecture

`devops-cli` is a command-line tool with separate modules for infrastructure work and for code review. A person and an AI agent use the same core.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/parts-dark.png">
  <img src="docs/assets/parts-light.png" width="1200" height="630" alt="The devops command and the MCP server for AI agents reach the same command delegator, which calls the five parts that do the work">
</picture>

_Figure 1-1. The parts of `devops-cli`. A line goes from the caller to the part that it calls. The picture is a drawing of the flowchart below it._

```mermaid
flowchart TD
    subgraph interfaces["User and agent interfaces"]
        cli["devops command"]
        agent["AI agent"]
        mcp["FastMCP server"]
    end

    dispatcher["Command delegator"]
    docs["Documentation generator"]
    scanners["Security scanners"]
    workstation["Dev container lifecycle"]
    tools["Infrastructure commands"]
    review["Code review"]
    process["Subprocess runner"]
    secrets["OS keyring"]
    http["HTTP client"]

    cli --> dispatcher
    agent --> mcp
    mcp --> dispatcher

    dispatcher --> docs
    dispatcher --> scanners
    dispatcher --> workstation
    dispatcher --> tools
    dispatcher --> review

    workstation --> tools
    scanners --> process
    tools --> process
    tools --> secrets
    review --> secrets
    review --> http
```

A line goes from the caller to the part that it calls. The dev container lifecycle, the infrastructure commands, the security scanners and the code review are the infrastructure and AI subsystems. The other parts below the interfaces are the core. The paths of the table are in `src/devops_cli/`.

| Part | What it does | Path |
| :--- | :--- | :--- |
| `devops` command | The command line, made with Typer and Click | `entry.py`, `core/cli.py` |
| AI agent | An AI assistant, an IDE or a Pydantic AI agent that calls the tools of the server | Outside the package, and `roadmap/mcp.py` for the agent of a roadmap job |
| FastMCP server | Gives the commands to an agent as tools, over stdio, SSE or streamable HTTP (section 3) | `ai/mcp/` |
| Command delegator | Loads the module of a command only when the command runs | `main.py` |
| Dev container lifecycle | Sets up the dev container with Python tasks (section 4) | `commands/devcontainer.py`, `devcontainer/` |
| Documentation generator | Writes the reference documents from the code (`devops docs generate`) | `docs/generator.py` |
| Code review | Gets its findings from tools, not from models (section 2) | `ai/review/`, `review/` |
| Infrastructure commands | Work with Git, Kubernetes, Docker, SSH and Argo | `git/`, `k8s/`, `docker/`, `crypto/`, `argo/` |
| Security scanners | Run static scanners, such as Trivy, Pluto, Polaris and KubeLinter | `security/` |
| OS keyring | Holds the secrets | `config/os_keyring.py` |
| Subprocess runner | Starts each external program. In a dry run, it plans each command and starts only one that its caller marks as a read | `core/process.py` |
| HTTP client | Refuses an address that the egress level of the call does not permit (SSRF guard) | `http/entry.py`, `http/egress.py` |

---

## 2. Evidence-First code review pipeline

The code review gets its findings from tools, not from models ([ADR 0053](docs/adr/0053-review-findings-come-from-tools-sandbox-checked-facts.md)). Static scanners raise the findings, and the review admits each one against the reviewed code and `.devops/review.toml`. One bounded model call explains each group of admitted findings. No model call of the review gives a verdict: an agent records each verdict with `devops review verify`, with the reviews of [Agent Steps](SECURITY.md#agent-steps). [docs/SELF_IMPROVEMENT.md](docs/SELF_IMPROVEMENT.md#1-the-loop-as-it-runs) gives each stage.

```mermaid
sequenceDiagram
    autonumber
    actor Dev as Developer / CI
    participant Orch as ReviewPipelineOrchestrator
    participant Meta as Metadata Analyzer
    participant Tools as Static Scanners (sandbox)
    participant LLM as Group Analysis Model
    participant Store as Review Session Directory

    Dev->>Orch: devops review path / branch / pr
    Orch->>Meta: Pre-analysis of each file under review
    Meta-->>Orch: FileAnalysisMeta
    Orch->>Tools: Payloads: run the scanners
    Tools-->>Orch: Candidate findings
    Orch->>Orch: Admit each finding (location, suppressions, severity caps)
    opt Group analysis is on
        Orch->>LLM: One call for each group of admitted findings
        LLM-->>Orch: Explanation and plan, no verdict
    end
    Orch->>Store: findings.json, candidates.json, review.md, profile.json
    Dev->>Store: devops review verify: the verdict
```

The personas of `src/devops_cli/ai/personas/` serve AI commands such as `devops ai chat`. No review stage calls them.

---

## 3. FastMCP integration & bridge architecture

`devops-cli` exposes its complete infrastructure and review capabilities over the **Model Context Protocol (FastMCP)**, enabling seamless integration with external AI IDEs, autonomous subagents, and Claude/Cursor tools.

A call of a tool goes through these steps:

1. An AI client sends a JSON-RPC message to the server. Examples of a client are Cursor, GitHub Copilot, Claude Desktop, the Claude CLI, Antigravity and an autonomous agent.
2. The FastMCP server (`devops mcp serve`) takes the message over stdio, SSE or streamable HTTP, and finds the tool in its registry. [docs/MCP_TOOLS.md](docs/MCP_TOOLS.md) lists the tools of the registry.
3. For the tool of a `devops` command, the bridge (`src/devops_cli/ai/mcp/dispatcher.py`) runs the command in a child process. The process loads only the module of this command.
4. The server sends the output of the command back to the client in a JSON-RPC message.

---

## 4. native DevContainer lifecycle engine

Replacing fragile bash scripts, `devops devcontainer post-create` and `devops devcontainer post-start` (wrapped together by `devops devcontainer run-lifecycle`) execute cross-platform Python lifecycle tasks.

`postCreateCommand` of `.devcontainer/devcontainer.json` starts `post-create`, one time for each new container. Its main tasks are:

1. Make the folders of the workspace, such as `.data`, and correct their owner and permissions.
2. Keep the shell history in `~/.bash_history`.
3. Add the shell completion of `devops` to `~/.bashrc` and `~/.zshrc`.
4. Make the folder `~/.gemini/config`, and write the configuration of the FastMCP server for the IDEs and the agents.

`postStartCommand` starts `post-start` at each start of the container. Its main tasks are:

1. Set the Git defaults `push.autoSetupRemote` and `init.defaultBranch`.
2. Correct the permissions of the SSH keys, and set up the signing of commits.
3. Make `~/.kube/config` when there is none.
4. Write the configuration of the FastMCP server again.
5. Select the cluster context that `k8s.context` names.

---

## 5. security & threat model

1. **Zero-Plaintext Secret Storage**:
   - Secrets are managed exclusively through OS Keyring (`keyring`), isolating API tokens and credentials from git commits, environment dumps, and config files.
2. **SSRF Guardrails (`devops_cli.http.egress`)**:
   - Every HTTP client is built by `devops_cli.http.entry`. Its egress transport (`devops_cli.http.client`) resolves each host once, at the connect, and dials only the addresses its egress level admits (public, loopback or private), checked against RFC 1918, loopback, link-local and cloud metadata ranges. Kept pre-flight checks (Qdrant, kubectl manifest apply, container engine endpoint, config init wizard) call `vet_addresses` directly at their level. The DNS lookup under `vet_addresses` and `avet_addresses` is one seam: the `Resolver` Protocol, `SystemResolver` as the real lookup, and `install_resolver` for a test's resolver. Cloud metadata is refused at every level, and TLS still verifies the hostname.
3. **Safe Subprocess Execution**:
   - All external binary invocations (`git`, `kubectl`, `trivy`, `docker`) use explicit argument arrays with `shell=False` and deterministic timeout boundaries.

---

## 6. SRE reliability, observability & quality gates

- **Structured Metrics & Telemetry**: Integrates with Prometheus query endpoints (`devops prometheus`) and Grafana dashboards (`devops grafana`) to monitor workstation and cluster health. The API calls sit in the domain packages, behind public clients (`prometheus/client.py`, `grafana/client.py` and `argo/client.py`), and the commands only resolve settings and print. Each client builds its httpx2 client through the HTTP entry point, so the `web` fixture answers it in a test.
- **Gated CI Quality Gate**: Automated enforcement of Ruff formatting, Mypy strict typing, documentation freshness, test coverage, and static security scanning (`make lint` and `make test`).
- **Releases by release-please**: release-please derives each version and the changelog from the Conventional Commit titles on `main`, and the shared release workflow turns on auto-merge unless `hold-release` is set ([`RELEASE_CYCLE.md`](RELEASE_CYCLE.md)). devops-cli holds only the `release_files` file-guard module.
- **Nested Time Limits**: Set each inner time limit shorter than the limit around it, with a margin. The inner limit then stops first, with a clean exit and a diagnostic.
  - Set the bound of one test shorter than its step.
  - Set the step shorter than the `timeout-minutes` of its job.
  - Set the step limit of a roadmap Job shorter than its item limit.
  - Set the item limit shorter than the deadline of the Job.
  - Set the timeout of a call that makes reads, such as an MCP tool call, longer than each read.
  - The `--timeout` of `devops k8s deploy-stack` sits inside the bound `3 x T + 120 s` of each `helm upgrade`, `helm rollback` and `helm uninstall` child.
  - Known break: the MCP tool `k8s_deploy_stack` stops after 360 s (`CONST_MCP_EXPOSURE_TABLE`), so the MCP limit stops a long Helm wait first (#8519).
  - Known break: the MCP call of `devops tf apply` stops after 600 s, before the 1800 s limit of its `tofu` child. Its stop waits `DEFAULT_MCP_TF_INTERRUPT_GRACE_SECONDS`, longer than the time that the nested `devops` gives `tofu` to save the state (`DEFAULT_TF_INTERRUPT_GRACE_SECONDS`).
  - Known break: some MCP resources stop at 30 s, before the 60 s bound of their GitHub read (#4678).
  - The idle cut of a network hop does not nest. The Cloudflare tunnel in front of the LLM gateway cuts a request that has no data for 125 s. Thus each chat call streams. The gateway sends a keepalive into a streamed reply after 30 s with no data (the gateway configuration of the environment tree, dan-petty/homelab).

---

## 7. universal architectural standards & consistency blueprint

To ensure complete stylistic cohesion, maintainability, and zero boilerplate project-wide, the codebase follows core architectural design patterns:

### 1. declarative CLI command dispatch & OpenTelemetry instrumentation
Every command is registered on a `new_typer()` app (`OTelTyper`, `devops_cli/core/cli.py`), which wraps it in a `cli.<command>` OpenTelemetry span:
- Each command handles `--dry-run` itself via `is_dry_run()` / `render_dry_run_result()`. A dry run sends no external request, a read included, and prints the requests that a real run would send. Each command declares its dry-run class with the decorator `@dry_run_class` (`request-plan` or `no-external-request`), and `tests/fixtures/dry_run_gaps.json` lists the commands that do not declare one yet; that list only gets shorter (`tests/invariants/test_dry_run_class_ratchet.py`).
- Automatic OpenTelemetry span wrapping with standardized span attributes: the command, its command path and the number of arguments, never an argument value ([docs/TELEMETRY.md](docs/TELEMETRY.md)).
- One usage-error hook: the root group (`UsageRecordingGroup`) gives each usage error of Click to `devops_cli.telemetry.usage_errors` and raises it again, so the error box and exit code 2 do not change. The group and command classes of `new_typer()` mark the two plain `UsageError` cases, an unknown command word and an extra argument, and the command path of a parse error. The record holds names, never an argument value ([docs/TELEMETRY.md](docs/TELEMETRY.md)).
- The one exit seam: the wrapper reports a `DevOpsCLIError` that a command, or a callback that runs as a command, raises. It prints the error's message in one error line, with any Rich markup in it escaped, and exits with the error's `exit_code`, with no traceback. Every command app is a `new_typer()` app, so every command passes through it. An exception that is not a `DevOpsCLIError` propagates. A command of a `new_typer()` app, or a command group that the `devops` entry point loads, stops with one error line and exit status 1 when the working directory of the process no longer exists, and its body does not run. A help query skips the check.
- **Threads and pools state their context.** Use `devops_cli.telemetry.ContextPropagatingThreadPoolExecutor` for a pool. Ruff rule `TID251` bans a plain `ThreadPoolExecutor`; a pool that must stay plain carries `# noqa: TID251` and a reason. A `threading.Thread` passes `context=contextvars.copy_context()` to serve the caller, or `contextvars.Context()` to start empty, as a long poll loop does. Never rely on the default: it depends on `sys.flags.thread_inherit_context`. A worker that copies a context from code under `anyio.run` must not call code that detects the async library.
- Commands that offer machine-readable output declare their own `--format` (table/json/yaml via `devops_cli.output.serialization.emit_serialized`) or `--json` flag. There is no global `--format` option.

### 2. End-to-End Pydantic resource model interoperability
Domain results are modelled with Pydantic in `devops_cli.models`. The REST routes define their own response models in `server/routes/`, and MCP tools return the CLI's text output:
- **Strict Typing**: Mandatory field descriptions, `Field(default_factory=...)` mutable defaults, and zero hardcoded synthetic scoring floats.
- **No Clean Default on a Result**: The result model of a lookup or a check has a field that names how the lookup ended, and that field has no default that reads as clean, such as `ok`, `Safe` or `Clean`. A producer that omits the field gets a `ValidationError`, so a result that no lookup marked never reads as verified. `NetworkReputationRecord.outcome` (`ok`, `unavailable` or `failed`) follows the rule (#2504). So do `NetworkReference.security_status` and `PackageLookupResult.status` (#2636). `test_reputation_record_needs_a_known_outcome` and `test_vulnerability_result_fields_are_required` fail if a clean default returns.
- **Bi-Directional JSON Schema Generation**: Clean schema generation for IDE completions and LLM tool calling.
- **Closed Tool Schemas**: An MCP tool and an agent schema refuse unknown arguments: `extra="forbid"` in Pydantic, `additionalProperties: false` in JSON Schema. The validation error names the arguments that the tool accepts.

### 3. safe subprocess execution & process group management
All external binaries run through `run_subprocess` (`devops_cli.core.process`):
- Strict command argument list verification (rejecting hyphen-prefixed injection payloads) with `shell=False`.
- Explicit bounded timeouts (default 1800 s) with standardized `TimeoutExpired` domain error translation.
- An audit-record writer (`devops_cli.core.audit.record_audit_event`, `.data/logs/audit.jsonl`) records each write of a config file (`save_settings`). It is not yet called from command or subprocess execution.
- Deterministic mock isolation protocols for fast offline unit testing, dry-run reporting, environment isolation, and OpenTelemetry spans.
- **Child environment**: With `isolate_env=True`, the default, `build_subprocess_env` gives a child the allowed keys of the environment, without credentials. With `isolate_env=False`, it gives the full environment, credentials included. It puts the `env` of the caller on top. It refuses with `SecurityError` a caller key that `CONST_CODE_LOADING_ENV_PATTERNS` lists. The list holds the loader keys of glibc and macOS, `GCONV_PATH`, and the keys of bash and zsh that run code. It also holds the keys of Python, Node.js, Perl, Ruby and Java that load code. The bullets after this one describe the keys of each tool and library. An isolated child gets none of these keys from the environment, unless the caller names the key in `extra_allowed_keys` (`extra_allowed_env` of `run_subprocess`). Some keys that make a child run code still reach the child. `HOME` is one: zsh, Python and p11-kit read start-up files or modules below it. A caller that sets `HOME` gives a directory that it controls. `XDG_CONFIG_HOME` is another: git reads its configuration below it, and `devops openspec` sets it. `build_subprocess_env` also refuses a null byte in a caller key or value. Give a child only the keys that it needs, never a copy of `os.environ`.
- **Git child environment**: The guard refuses each `GIT_` key of a caller, but `GIT_TERMINAL_PROMPT` and the author and committer keys (#2483), and four keys with one value each. `GIT_CONFIG_GLOBAL=/dev/null` and `GIT_CONFIG_NOSYSTEM=1` turn a configuration file off (`CONST_GIT_ISOLATED_CONFIG_ENV`). `GIT_ALLOW_PROTOCOL=file` and `GIT_SSH_COMMAND=false` keep git to local repositories, as the stack dry runs need for `kubectl kustomize` (`CONST_GIT_LOCAL_ONLY_ENV`, #6681). Git reads configuration, programs and hooks from the other keys and values. A key that git adds later stays refused until a person reviews it. The guard also refuses `EDITOR`, `VISUAL`, `PAGER` and `LESSOPEN`, which a git child uses. A caller that must give git an option puts it in the arguments, for example `git -c core.sshCommand=...`, and never in the environment. The `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>` and `GIT_CONFIG_VALUE_<n>` of the environment reach each child of a person, as a shell gives them, so git finds the credential helper of the devcontainer. A process that acts as the GitHub App gives them to no child (#6653). The `git config --global` calls name `GIT_CONFIG_GLOBAL` in `extra_allowed_env`, so that they write the file that the person set.
- **Ssh child environment**: The guard refuses each `SSH_` key of a caller, and `SHELL` (#2633). `ssh`, `ssh-add`, `ssh-keygen` and git start the program of `SSH_ASKPASS`. `SSH_SK_PROVIDER`, `SSH_SK_HELPER` and `SSH_PKCS11_HELPER` load a library or start a helper. `SSH_AUTH_SOCK` names the agent that gets a private key, and `SHELL` names the program that `ssh` runs for a `ProxyCommand`. A key that OpenSSH adds later stays refused until a person reviews it. `DISPLAY`, `HOME` and `XAUTHORITY` still reach the child: they name no program for `ssh`.
- **Gh and kubectl child environment**: The guard refuses `GH_BROWSER`, `BROWSER`, `GH_EDITOR`, `GH_PAGER`, `GH_PATH`, `KUBE_EDITOR` and `KUBECTL_EXTERNAL_DIFF` from a caller (#2672). `gh` and `kubectl` start the program that each key names, and `GH_PATH` becomes the git credential helper that git starts. `GH_CONFIG_DIR` and `KUBECONFIG` still reach the child: callers set both on purpose, and a caller names a file that it controls. A configuration directory can hold a `gh` alias that starts a program, and a kubeconfig can name an `exec` credential plug-in. A caller that takes either path from an untrusted source must check it first. A key that `gh` or `kubectl` adds later is not refused until a person reviews it.
- **Kubectl in a pod**: The runner of the `devops k8s` commands passes `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` (`CONST_K8S_IN_CLUSTER_API_SERVER_ENV`) to `kubectl`, and the kubectl reads of `devops k8s logs` pass them too. The two keys give the address of the API server in a pod. With no kubeconfig, `kubectl` then uses the ServiceAccount of the pod (#9740). The keys can also change the default namespace of `kubectl`. This occurs in a pod that mounts a ServiceAccount token, when the kubeconfig context names no namespace: `kubectl` then uses the namespace of the pod. Neither key holds a credential.
- **Uv and npm child environment**: The guard refuses `UV_PYTHON`, `UV_PYTHON_INSTALL_DIR`, `UV_PROJECT_ENVIRONMENT`, `UV_TOOL_DIR`, `UV_ENV_FILE`, `VIRTUAL_ENV`, `npm_config_script_shell`, `npm_config_node_options`, `npm_config_git`, `npm_config_editor`, `npm_config_init_module`, `npm_config_shell`, `npm_config_python` and `PYTHON` from a caller (#2673). `uv` starts the interpreter or the environment that `UV_PYTHON`, `UV_PYTHON_INSTALL_DIR`, `UV_PROJECT_ENVIRONMENT` and `VIRTUAL_ENV` name. `uv tool run` and `uvx` start the executable of a tool environment in the directory of `UV_TOOL_DIR` (#2750). `UV_ENV_FILE` runs no file, but uv puts the keys of the file into the program that `uv run` starts. A file with `LD_PRELOAD`, `NODE_OPTIONS` or `PYTHONSTARTUP` skips the refusal of those keys, so the guard refuses the key that names the file. `npm` starts the shell, the git program or the editor that its keys name, passes the options of `npm_config_node_options` to `node`, and loads the module of `npm_config_init_module`. node-gyp, which `npm install` runs for a native package, starts the interpreter of `npm_config_python` and of `PYTHON`. npm reads the spelling with a hyphen, as `npm_config_script-shell`, as the same key, so the guard refuses it too. The guard accepts the other `npm_config_` keys: a caller that sets one names a value that it controls. Since #4363 no devops-cli caller sets them. `npm_config_userconfig`, `npm_config_globalconfig` and `UV_CONFIG_FILE` name a file that can start a program, and a caller names a file that it controls. A caller that takes such a path from an untrusted source must check it first. An isolated child gets no `VIRTUAL_ENV`, no `UV_PROJECT_ENVIRONMENT`, no `UV_TOOL_DIR`, no `UV_ENV_FILE` and no `npm_config_` key from the environment. It still gets the other `UV_` keys of the person, `UV_PYTHON` and `UV_PYTHON_INSTALL_DIR` included, although the guard refuses both from a caller: the gate of a CI runner needs them to keep the environment that `uv sync` built (#1735). The environment of the person is as trusted as `PATH` for these two keys. A key that `uv` or `npm` adds later is not refused until a person reviews it.
- **Go and Yarn child environment**: The guard refuses `GOFLAGS` and `YARN_YARN_PATH` from a caller (#2750). With `GOFLAGS=-toolexec=<program>`, go 1.24.7 ran the program for each compile step. `go help build` documents `-toolexec`. Yarn 4 maps the setting `yarnPath` to `YARN_YARN_PATH` and runs the file that it names. This comes from a reading of the bundle of Yarn 4.9.2, not from a live run. An agent confirms it with one run of Yarn 4 in a sandbox, and files an issue with `devops roadmap intake` when the run disagrees. Yarn 1.22.22 ignored the key and reads `yarn-path` from a `.yarnrc` file only. The guard refuses exact keys, not the patterns `GO*` and `YARN_*`, because `GOPATH`, `GOCACHE` and `YARN_ENABLE_TELEMETRY` start no program. The guard handles environment keys only: a tool still reads `.yarnrc` from the working tree. `devops` starts no `yarn`. A key that go or Yarn adds later is not refused until a person reviews it.
- **File-write child environment**: The guard refuses `SSLKEYLOGFILE`, `QLOGDIR`, `NODE_V8_COVERAGE`, `NODE_REDIRECT_WARNINGS` and each `LD_` key from a caller (#2674). These keys load no code. They make the child write a file that the caller names. `SSLKEYLOGFILE` makes `curl`, `git` over HTTPS and the `ssl` module of Python write the TLS secrets of each connection, and a person who reads the file can decrypt the recorded traffic. `QLOGDIR` makes `curl` write a QUIC log. `NODE_V8_COVERAGE` and `NODE_REDIRECT_WARNINGS` make Node.js write coverage data and its warnings. `LD_DEBUG_OUTPUT` and `LD_PROFILE_OUTPUT` make the glibc loader write debug text and a profile. The pattern `LD_*` also refuses the other loader keys. The guard also refuses `PYTEST_ADDOPTS` and `npm_config_logs_dir` (#2747). With `--junitxml=<path>` in `PYTEST_ADDOPTS`, pytest wrote a JUnit file at the path. With `npm_config_logs_dir` or `npm_config_logs-dir`, npm wrote its debug log into the directory. `npm_config_cache` stays accepted: a caller that sets it names a directory that it controls. npm writes cache files and, when `npm_config_logs_dir` is not set, its debug log below that directory. A caller that takes the cache path from an untrusted source must check the path first. A probe of #2750 also showed that `npx` starts the `bin` script of a package from a cache that the caller prepared, so a caller must not run `npx` with a cache that it does not control. `devops` runs no `npx`, and `npm ci` starts no cached package. `PYTHONDUMPREFSFILE` and `GPGRT_TRACE_FILE` stay accepted: no probe made a child write a file with them. A key that a tool adds later is not refused until a person reviews it.
- **Library child environment**: The guard refuses each `OPENSSL` key and each `KRB5` key of a caller (#2503). The OpenSSL keys `OPENSSL_CONF`, `OPENSSL_CONF_INCLUDE`, `OPENSSL_MODULES` and `OPENSSL_ENGINES` choose the provider or engine that each program with OpenSSL loads. `KRB5_CONFIG` can name plug-in modules in the same way. The guard also refuses `GSS_MECH_CONFIG`, `SASL_PATH`, `PYTHONEXECUTABLE` and `__PYVENV_LAUNCHER__`. A key that a library adds later stays refused until a person reviews it. A key that loads no module, for example `SSL_CERT_FILE`, stays accepted.
- **Subprocess spans**: A subprocess span holds the program and the number of its arguments. It holds the arguments only when `telemetry.capture_command_args` turns them on ([docs/TELEMETRY.md](docs/TELEMETRY.md)).
- **LLM inference spans**: AI inference spans and pydantic-ai agent, model and tool spans omit prompt, reply and tool text by default. They record the text only when `telemetry.capture_llm_content` turns it on ([docs/TELEMETRY.md](docs/TELEMETRY.md)).
- **Library spans**: A library span (pydantic-ai, the MCP client, the gateway client) goes through `telemetry/library_spans.py` to the exporter of the process's tracer, as OTLP protobuf. Do not set `OTEL_EXPORTER_OTLP_ENDPOINT` or use a stock OTLP exporter for them: these send past the egress-checked client and the dry-run rule. Trace context goes to the LLM gateway only: the global propagator of the OpenTelemetry API injects nothing, so a library such as the MCP client sends none, and the gateway client injects with its own propagator. Do not instrument every httpx client or set a global propagator that injects.
- **Process groups**: Start a child with `start_new_session=True`, and stop it through `terminate_process_group` in `src/devops_cli/core/process.py`, which signals a process group (`os.killpg`) only when `pid` is the group leader (`os.getpgid(pid) == pid`) and signals only `pid` (`os.kill`) when `pid` does not lead its group. When `start_ticks` is given, the seam binds identity verification and signaling through `os.pidfd_open` and `signal.pidfd_send_signal` (falling back to `getpgid`/`killpg` on `EINVAL`). Do not signal a pid below 2, the own process, or the own process group (`os.getpgrp()`): the ast-grep rule `process-killpg-guarded` holds this in the hook `ast-grep-scan`. All child spawns in `src/` go through `core/process.py` (`process-seam-subprocess`). A timeout, a Ctrl+C or another error during a sync `run_subprocess` stops the child and each descendant that psutil finds, also a descendant in another session, and the group of a child in its own session (#8401). A caller gives `interrupt_grace` to a child that saves its work at the first signal and gives up at the second, as `tofu` does. Each stop of such a child then starts with one SIGINT and that time to end, and a captured child runs in a session of its own, so that the Ctrl+C of the terminal does not reach it as well. It writes to files with no name and not to pipes, so that it also saves its work when nobody reads its output. Only `core/process.py` imports psutil: Ruff rule `TID251` holds this. A SIGTERM stop signals the tree of each child that the seam recorded, and each child start after it is refused outside an attempt (#8514). `SigtermExport` runs the stop itself, on the main thread, holds SIGINT during it, and ends the process only after the stop (#9816). No step of the stop takes a lock (#9818). So a SIGTERM stops the children also when it comes while the main thread writes their registry.
- **Private TMPDIR**: With `private_tmpdir=True`, `run_subprocess` gives the child a `TMPDIR` folder with the prefix `CONST_CHILD_TMPDIR_PREFIX`, on top of the `env` of the caller. The runner removes the folder when the call ends, and `stop_children` removes the folder of each call that has not ended. Before each removal, the runner stops with SIGKILL each process that started with the folder as its `TMPDIR` and that the user can read, because a child can leave a process that writes, as `kustomize` can leave a `git` (#10439). A SIGKILL leaves the folder. A SIGTERM that `SigtermExport` handles ends the process only after the SIGKILL of each survivor and the removal of the folders (#9816). The handler of `sigterm_raises` sets the default action first, so a second SIGTERM during its stop ends the process and leaves the folder. Because kubectl, kustomize and kube-linter can keep a clone of a remote base in `TMPDIR`, each child that builds a kustomization uses it (#9775). These are `build_manifest_path`, `devops kustomize`, the `-k` calls of the stacks and the direct tool executor. The sandbox executor gives each tool its own `/tmp`, so it does not use the option.
- **Shared container**: Never set `RLIMIT_NPROC`: Linux counts it for the real user across the container, so it starves VS Code Server and the shells (the ast-grep rule `process-setrlimit-nproc` holds this in the hook `ast-grep-scan`). Never set `O_NONBLOCK` on descriptors 0, 1 or 2: it corrupts the terminal (the ast-grep rule `process-nonblocking-std-fd` holds this in the hook `ast-grep-scan`).

### 4. Multi-Stage Workflow architecture
The review workflow runs as `ReviewPipelineOrchestrator` methods (pre-analysis, payloads, group analysis, report):
- **The report**: `review/report.py` renders review.md (`render_markdown`) and the terminal view (`render_console`) from one frozen `ReportInput`. It reads no orchestrator attribute and opens no file. `generate_consolidated_report` collects, deduplicates and persists the session, reads the review history and the knowledge-base drift that the report shows, and builds the input one time.
- The implement job checks a plan with `openspec validate` before it takes the item, and it leaves out a plan that fails it (#3393, #8040).
- A roadmap stage job plans on the commit that it fetched from `origin`, never on a local branch that may be behind it (#3301).
- **Workspace from the caller**: the command layer reads the working directory one time and gives it down. The orchestrator takes the absolute path of the reviewed directory (`target_dir`) and the `ToolExecutor` of its analyzers, evidence tools and canaries through its constructor, and no stage takes them again. The command layer makes one `SandboxToolExecutor` for each review, and an orchestrator that gets no executor makes one (`SECURITY.md`, item 7). A scanner takes the tree, the target or the directory that it starts in from its caller, and a scanner entry point has no default for it. No module under `ai/review/`, `review/` or `security/` reads `Path.cwd()` or `os.getcwd()`, names `DEFAULT_CURRENT_PATH`, or gives a parameter the default `Path(".")`: the ast-grep rule `review-cwd-read` holds this in the hook `ast-grep-scan`. `get_repo_origin_name` takes the root of its repository from its caller and reads only the origin remote of that root. A command that has no `--repo` gives it `find_repo_root(Path.cwd())`, and an invariant test holds the parameter to no default. An allowed root of a boundary check, such as the review boundary of `devops review path` and the paths of `devops review export-feedback`, is the directory that the command gives.

### 5. HTTP connection management & security
`devops_cli.http.entry` is the one entry point that builds httpx2 clients: `http_client` and `async_http_client` build them unpooled, or pooled when the caller names a `key` (`devops_cli.http.pool` keeps the pool, with its public reset `close_shared_clients` and its `atexit` close). Each client takes its transport from one seam, `devops_cli.http.client`: the egress transport of its level, so each address it dials is checked at the connect and on every redirect hop (see SSRF Guardrails above), or the transport that a test installed with `install_transport`. The seam's type is httpx2's own transport interface (`httpx2.BaseTransport`, `httpx2.AsyncBaseTransport`). `install_transport` and `remove_transport` close the pooled clients first, so no client built earlier keeps the old transport. Nothing in `http/` builds a client or reads a setting at import: the egress level is read when a client is built. `request_headers` and `veto_request` add the User-Agent and `traceparent` header, and the veto of a scheme other than http and https, for a caller that sends a request itself, as Vault's does (`security/vault_http.py`). For every client:
- Native HTTP/2 connection pooling with persistent keepalive and backoff retries where supported.
- The provider of a Pydantic AI model owns the client that the entry point builds for it (`provider_of_own_client` in `devops_cli.ai.providers`), because a connection works only on the event loop that opened it. A run on a new event loop gets a new client. A caller that ends its event loop closes the client first, with `async with agent` or `close_model_http_client`. Both close the clients of a fallback model too.
- Connect-time egress checks by level (public, loopback-allowed, private-allowed), with cloud metadata addresses refused at every level.
- `request_headers` adds the W3C `traceparent` header for a caller that sends a request itself. Of the other clients, only the LLM gateway client sends trace context (section 7.3, Library spans).
- A client backs off with jitter on HTTP 429 and obeys `Retry-After`. It caches idempotent reads under `.data/` or in Valkey.
- A client of a cluster service (Prometheus, Loki, Grafana, `get_json`) reads with `SERVICE_READ_RETRY` (`devops_cli.http.retry`), through the `retries` option of `http_client`. It sends a GET, HEAD or OPTIONS request again after 429, 502, 503, 504 or a failed connect or read, at most 4 times, with jittered backoff, and starts no attempt after 20 s. It sends no other method again, and it gives the last reply or error as one attempt does. An embedding batch client uses a `ReadRetryPolicy` on `POST` within a 30 s budget (network errors only for the gateway, and also 429/502/503/504 for a direct OpenAI-compatible API). An engine that is made with `wait_for_rate_limit` also sends a gateway batch again after HTTP 429. It waits the `Retry-After` delay, or 60 s when the reply gives none (`retry_after_fallback_seconds`), within 300 s (`reply_budget_seconds`). Only the engines of the intake comparison set and of `devops ai rag ingest` ask for this wait. A query embedding does not, because its caller has a limit of seconds. `service_error` maps the last failure to one `ServiceRequestError` line: the service, the status or the network error, the attempts, the time and a hint. A probe that must report down fast sends one attempt: `reaches_service`, the forward poll of `service_probe` and the telemetry panel of the dashboard.

### 6. files
Check the size of a file before you read it into memory (`MAX_REPOMAP_FILE_SIZE_BYTES`, 50 MiB). Resolve a path inside a root with `safe_resolve_subpath` (`devops_cli.core.paths`), which refuses a symlink or `..` that leaves the root.

### 6a. RAG index & provenance
`WorkspaceIndexer` (`src/devops_cli/ai/rag/indexer.py`) and `ingest_repository` (`src/devops_cli/ai/rag/ingest.py`) store chunks into the one `devops_rag` collection in Qdrant (`rag_collection_name`: `<qdrant.collection_prefix>_rag`) from the repository tree copy alone (including `src/devops_cli/ai/knowledge_base/` and explicit `.agents/skills/**/SKILL.md` files). Each point requires a non-empty `visibility` before upsert, carries a named `dense` vector alongside a `content` full-text payload index (`code` tokenizer and BM25 scoring on Qdrant 1.20.0+), and records `commit`, `doc_class` (`document_class()`), `generated_from` (`src/devops_cli/docs/generator.py`), `adr_status` (`roadmap/adr.py`), and `default_excluded` for `openspec/changes/`, `docs/agent/archive/`, and `tests/fixtures/`. `SemanticRetriever` (`src/devops_cli/ai/rag/retriever.py`) excludes `default_excluded: true` points via a Qdrant `must_not` filter by default, fuses `dense`, `content` text, and optional identifier prefetches on Qdrant with weighted RRF (`k = 61`), and outputs `commit`, `doc_class`, `generated_from`, and `adr_status` in retrieved context blocks. A fused RRF score has no absolute meaning, so a search has no score threshold. A hybrid search asks Qdrant for `top_k` plus the tie margin (`CONST_RAG_RRF_TIE_MARGIN`) hits and breaks equal-score ties stably by `(file_path, start_line, id)` before cutting to `top_k` (#9662), while a dense-only search asks for `top_k` hits; both request only the payload fields that the result reader uses. A `doc_class` filter is a server-side `MatchAny` condition, so the search drops no hit after Qdrant answers.

- **Ingest state**: The metadata of the collection holds one object for each project: `{<project_name>: {head, branch}}`. `write_project_state` replaces the object of one project (`update_collection_metadata`), which touches no point. `index_workspace` removes the object of each project before it stores a point, and `ingest_repository` records the new one after `index_workspace` returns. A pass that stops midway thus leaves no `head` that a later pass skips. `visibility` is on the points only, because the access filter reads it there. Each pass sends one `set_payload` that matches only the points with another `visibility` (`update_points_visibility`), so it writes no point when each label is correct.

### 6b. RAG access
Public and private repositories share the one collection. One access filter in `SemanticRetriever.search` decides which points a search reads.

- **Access filter**: A search sees the points with `visibility = public` and the points with `project_name` equal to the task repository. It sees no other point. A point with no `visibility`, or with another value, stays hidden. The filter is `must[should[visibility = public, project_name = <task repository>]]`. The same filter is in every prefetch of the fusion query and in the query of a dense-only search. Qdrant concatenates the `should` lists of the root filter and of a prefetch filter, so two flat `should` groups join by OR (qdrant/qdrant#10594). A `should` group nested inside `must` joins by AND. So the access group sits inside `must`, and the root of the fusion query holds no `should`. The filters `project`, `language`, `category`, `file_filter` and `doc_classes` join the access filter with AND. None of them can widen access. A search for a private project that is not the task repository returns no point. An `any_of`, `match_any`, `must_not` or `must_range` of the wrong shape raises `ValidationError`, so no malformed condition reaches Qdrant.
- **Task repository**: `task_repository()` (`src/devops_cli/ai/rag/scope.py`) is the one source. It reads the repository of the run first. That is `current_repo()` of `devops_cli.telemetry.repo_context`, which a worker of the Service or the entry point of a Job sets. Then it reads the setting `service.github_app.token_repository`. The setting follows the layers of the settings loader. In a cluster Job it comes from the pinned config file and from the environment variable that the Service sets. The variable `DEVOPS_CLI_CONFIG` pins the file, and the admission policy enforces it. It never comes from the working copy of a Job. An unpinned local run also reads the project config of its working directory. There the person who runs the command owns the key and the repositories. The result has the spelling of `service.repos`, because ingest stores that spelling as `project_name`. When both sources are empty, a search reads public points only. A caller cannot pass a task repository. No tool schema, MCP option or CLI option names one, and `rag_search` has no `project` argument. A git remote in the working copy is never a source.
- **Where a task repository applies**: A runner Job holds no Qdrant key, so it runs no RAG search. The `mcp-server` holds the read-only key and sets no task repository, so it reads public points only. The Service worker and a workstation are the two places where a task repository applies.
- **What a person must know**: A search that a person or an MCP client starts sees public points. This holds for `devops ai rag query` and for the MCP tool `ai_rag_query`. It changes only when the process has a task repository. `--project` narrows the search and does not add access. The project brain (`brain_search`, `devops brain search`) passes `project` and `doc_classes`, and no task repository. It reads public points. It also reads the points of the task repository when a worker of the Service has set the run scope. The `repo` argument of `brain_search` comes from the model, so the brain never sets the task repository itself.
- **Missing index**: `search_points` raises `QdrantCollectionNotFoundError` when Qdrant answers HTTP 404. It decides on the status code, not on the message text. The message is one fixed text for every collection. It states that Qdrant answered 404 for the collection, and that the collection does not exist or the Qdrant address is wrong. Then it names `devops ai rag index` for the RAG index and the setting `qdrant.url` for the address. It does not pick the fix for the kind of collection, because a 404 can come from a wrong address. A collection with no point gives an empty list. Each caller decides what a missing index means. `rag_search` replies "RAG index unavailable: run devops ai rag index". `devops ai rag query` exits with the same error. The project brain reports that it did not answer. The investigator does not count a missing index toward its breaker. It remembers the missing index for the pause time of the breaker. It warns once for each process of a missing index, and the warning keeps the whole text of the error. A failed lookup of another kind has its own warning, once for each process, so the order of the two failures hides neither. A count, a scroll or a facet call on a missing collection gives an empty result. The index state code reads them before the first index run. `facet` and the scroll reads decide on the HTTP 404 status, as `search_points` does. The local mode of the client has no status. There a scroll accepts a `ValueError` of exactly that class with the words "not found". A scroll that fails with another status or another class of error raises `QdrantClientError`, whatever its text says. A 404 gives `0` from `count_points`, `{}` from `get_collection_info` and `True` from `delete_collection`. Each other failure of those reads raises `QdrantClientError`, whatever its text says. A `ValueError` of exactly that class with the words "not found", which the local mode raises, gives the missing result of the count and of the info. The check of the embedding model caches no collection with no recorded model, so a later search finds the model of the built index.
- **Failed reads and writes**: `QdrantClient.set_payload` and `QdrantClient.update_collection_metadata` raise on every failure. An HTTP 404 gives `QdrantCollectionNotFoundError`, and any other failure gives `QdrantClientError`. At its time limit Qdrant answers HTTP 200 with the status `wait_timeout`. `set_payload` sends that write again, and it raises when the last attempt is not finished. `update_points_visibility` and `write_project_state` raise, so a failed write fails the ingest pass of that repository. `read_project_state` raises `QdrantClientError` on a failed read. A missing collection, or a project with no recorded state, gives an empty state. A failed read of the stored state fails the ingest pass, and the pass exits 75 when the cause is transient. A failed delete of the points of a removed repository (`cleanup_removed_repos`) keeps the local checkout and fails the pass the same way, but only after each configured repository got its turn, so a repository that turned private still gets its visibility rewrite. A failed read of the GitHub visibility (`read_repo_visibility`) fails nothing. It gives `private`, so a private repository never reads as public, and the pass goes on. Drift reads the visibility from a point of the project, and a failed read is an unknown visibility. It stamps `private` and logs a warning. `list_project_names` asks for 10,000 names and logs a warning when Qdrant returns as many names as the limit.
- **Visibility of local projects**: `devops ai rag index` asks GitHub for the visibility only when the origin is on a GitHub host. The GitHub hosts are `github.com`, `www.github.com` and `ssh.github.com` (`CONST_GITHUB_HOSTS`). The command compares a host in lower case, with one trailing dot removed. An origin in SSH form (scp form, or a URL scheme that holds `ssh`) can name an alias of the SSH configuration of the user. For such an origin on another host, the command runs `ssh -G -- <host>` (OpenSSH, no network, 5 seconds at most). The `hostname` line of the output gives the real host. A GitHub host asks GitHub. Another host is foreign. A web, git or path origin has no alias, so a host that is not on GitHub is foreign at once. A foreign origin stays `public`, and the command asks GitHub nothing. The host must match a plain host name before `ssh` runs, so a host name never becomes an option of `ssh`. `ssh -G` that cannot answer gives `private`, and a warning names the cause. The causes are a status other than 0, no `ssh`, a time-out, no `hostname` line and a host that is no plain host name. A failed git call inside a path that holds a `.git` entry gives `private`. A path with no `.git` entry, and a checkout with no origin, stay `public`. A `private` stamp on a project name with no slash prints a warning that names the project (the value of `--project`, or the name of the indexed folder). No task repository has that name, so no search reads those points.
- **Visibility window**: A repository that turns private keeps `visibility = public` on its points until a pass reaches it. A pass indexes the repositories one after another, and it reads the visibility of a repository at its turn. Normally that is within one pass, about 4 minutes. It takes longer after a long reindex of an earlier repository. A retry after exit 75 adds a backoff. A pass that runs out of time stops the reindex before the deadline of its pod, and then reads the visibility of each later repository (`rag-ingest`, [k8s/README.md](k8s/README.md#rag-ingest-rag-ingest)). No layout closes this window. A longer cache of the visibility read would stretch it, so every pass reads the visibility again. A pass and a `devops ai rag index` run of the same project are not serialized. Such a run can store points with an older visibility after the rewrite of the pass, and the first pass that starts after the run ends repairs them.
- **Limit**: Qdrant cannot enforce this rule for each credential, because every Job sends the same read-only key. The access filter is the boundary for each code path that returns chunk text. Code that counts, scrolls or sets a payload is index and admin code, and it sees private points. The shared brain index in Valkey is outside this rule. It holds item numbers, verdicts, tool names and URLs, and no chunk text. `tests/ai/rag/test_rag_dense_bm25_fusion.py` checks the nested shape of the filter in each prefetch.

### 7. Service work and shared state
- **Service design patterns**: [docs/SERVICE_PATTERNS.md](docs/SERVICE_PATTERNS.md) gives the rules of each service and workload in the cluster, with the reason and the check of each rule. The bullets below are the rules of the code.
- **Jobs and Workflows**: Design new Service work as a Kubernetes Job or an Argo Workflow that an event or a CronWorkflow starts. Do not add a loop to the Service pod ([ADR 0049](docs/adr/0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md)).
- **Service tasks**: Each automated task is a unit of its own. It selects its own items and needs no coordinator. It is idempotent, and each comment that it writes holds its marker. It has a limit on the items of a run, on the model spend and on the time, and its time limit is shorter than its deadline. It keeps an audit trail that a person can read, and it stays consistent when it stops before its end.
- **Source of truth**: GitHub holds the truth of the roadmap, and the issues, the labels and the releases show the state of the project. A person decision binds only from its record on GitHub. Valkey is a cache and a coordination store, and it never holds the only copy of a person decision. `valkey-roadmap` also keeps the durable brain insights of agents (#9691 adds them). A durable insight needs AOF, a backup off the node and a tested restore (dan-petty/homelab#1401; [ADR 0047](docs/adr/0047-valkey-keys-are-coordination-keys-or-cache-keys.md), section Derived insights; [ADR 0072](docs/adr/0072-agents-keep-a-hosted-shared-project-brain-in-valkey-roadmap.md), item 2).
- **Shared capabilities**: A shared capability, such as the Valkey cache, Gitea, the cluster or a content store, is eventually consistent, and it falls back to a local tier when its shared part is down. Its design gives the tiers, the read path and the write path, the behavior in an outage, the rule of convergence and conflict, the versions of its keys, the TTLs, the size limits, the cleanup and a test of the fallback.
- **Repository names**: Each name, label, annotation, Valkey key, Qdrant `project_name` or telemetry value that holds a repository comes from one `RepoRef` (`src/devops_cli/github/repo_ref.py`, [ADR 0022](docs/adr/0022-one-repository-reference-names-the-objects-labels-and-keys-of-each-repository.md)). Code does not parse `owner/name` itself.

### 8. tool adapters
Tool-specific code stays behind one adapter, so a replacement changes that adapter and the configuration, not the callers. A decision record that picks a tool says how to replace it (`## Leaving the Tool`, [docs/adr/README.md](docs/adr/README.md)).

### 9. local workstation model
- **Timeouts**: High timeouts support local LLM inference (Ollama on a CPU or a GPU) and corporate proxies. The defaults are 3600 s for an LLM request (`DEFAULT_HTTP_TIMEOUT_SECONDS`), 1200 s for a review request (`DEFAULT_REVIEW_TIMEOUT_SECONDS`) and 1800 s for a subprocess (`DEFAULT_SUBPROCESS_TIMEOUT_SECONDS`). `ai.timeout` or `ai.tasks.<task>.timeout` sets another value for the first two.
- **SSH keys**: The dev container bind-mounts `${localEnv:HOME}/.ssh` by design, for the local generation of SSH keys and their rotation after 90 days.
- **Workspace boundary**: Path traversal checks (`_is_safe_workspace_path`) keep file commands inside the repository.
- **One source of tools**: The [devtools image](https://github.com/dan-petty/devtools) installs each command-line tool, and the dev container and the runner image build from it. devops-cli is no package manager: it finds each tool on `PATH` and reads the version that the installed tool states. It holds no tool version, digest or checksum (#4363). On another host, such as macOS, run `mise install` with the `mise.toml` of the devtools repository. The root `package.json` pins OpenSpec and the packages of the UI bundle, and `npm ci --ignore-scripts` installs them. Style Dictionary comes only from the image ([DESIGN](docs/DESIGN.md#install-style-dictionary)).
- **Design justification**: An inline comment `# NOTE (Design Justification - <REF>): ...` above a code construct gives the reason of an intentional trade-off, with its reference.
