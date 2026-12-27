# subprocess-environment Specification

## Purpose
Which caller overrides of the environment of a child process devops-cli refuses, and what a refusal reports. Each refused key makes the dynamic loader, the shell, the interpreter, git, ssh, gh, kubectl, uv, npm or a library load or run code that the caller did not choose, or write a file that the caller names, such as TLS secrets, a log or a profile. An isolated child does not get a refused key from the environment, unless the caller names the key in `extra_allowed_keys`.

## Requirements

### Requirement: A caller override that loads code into the child is refused
`build_subprocess_env` SHALL raise `SecurityError` with the message "Prohibited dangerous environment variable override: '<key>'" and the error code `SECURITY_ERROR` when the upper-case form of a key of the caller override is a loader, gconv, shell or interpreter key that a scenario of this requirement names, or starts with `DYLD_` or `BASH_FUNC_`. It SHALL do this with environment isolation on and off.

#### Scenario: A glibc audit library
- **WHEN** a caller builds a child environment with the override `LD_AUDIT` or `ld_audit`
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A glibc loader path or preload
- **WHEN** a caller builds a child environment with the override `LD_LIBRARY_PATH`, `LD_ORIGIN_PATH` or `LD_PRELOAD`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A glibc gconv module path
- **WHEN** a caller builds a child environment with the override `GCONV_PATH` or `gconv_path`
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A macOS loader key
- **WHEN** a caller builds a child environment with the override `DYLD_FRAMEWORK_PATH`, `DYLD_FALLBACK_LIBRARY_PATH`, `DYLD_FALLBACK_FRAMEWORK_PATH`, `DYLD_VERSIONED_LIBRARY_PATH`, `DYLD_IMAGE_SUFFIX` or `DYLD_EXAMPLE_KEY`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: An exported bash function
- **WHEN** a caller builds a child environment with the override `BASH_FUNC_x%%`, `bash_func_x%%`, `BASH_FUNC_x()` or `BASH_FUNC_git%%`
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A shell start-up file
- **WHEN** a caller builds a child environment with the override `BASH_ENV` or `ENV`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A bash option or trace prompt
- **WHEN** a caller builds a child environment with the override `SHELLOPTS`, `BASHOPTS` or `PS4`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A zsh start-up, function or null-command key
- **WHEN** a caller builds a child environment with the override `ZDOTDIR`, `FPATH`, `NULLCMD` or `READNULLCMD`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A Python path or start-up key
- **WHEN** a caller builds a child environment with the override `PYTHONPATH`, `PYTHONHOME`, `PYTHONSTARTUP`, `PYTHONUSERBASE`, `PYTHONPLATLIBDIR` or `PYTHONPYCACHEPREFIX`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A Node.js, Perl or Ruby key that loads code
- **WHEN** a caller builds a child environment with the override `NODE_OPTIONS`, `NODE_PATH`, `NODE_COMPILE_CACHE`, `NODE_REPL_EXTERNAL_MODULE`, `PERL5OPT`, `PERL5LIB`, `PERLLIB`, `PERL5DB`, `RUBYOPT` or `RUBYLIB`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A Java option or class path
- **WHEN** a caller builds a child environment with the override `JAVA_TOOL_OPTIONS`, `JDK_JAVA_OPTIONS`, `_JAVA_OPTIONS` or `CLASSPATH`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

### Requirement: A caller override outside the refused families reaches the child
`build_subprocess_env` SHALL put each other key of the caller override in the child environment with its value: a key that contains a refused name but does not start with it, and an interpreter key that loads no code.

#### Scenario: Usual keys and keys that look like a refused key
- **WHEN** a caller builds a child environment with the overrides `PATH`, `HOME`, `ENVIRONMENT`, `EXAMPLE_DYLD_FLAG`, `BASH_FUNCTIONS`, `PYTHONUNBUFFERED`, `PYTHONDONTWRITEBYTECODE` and `NODE_ENV`
- **THEN** the child environment holds each of these keys with its value

### Requirement: The rule pack test gives Semgrep only its own setting
`run_rule_pack_tests` SHALL give `semgrep --version` and `semgrep --test` the override `SEMGREP_ENABLE_VERSION_CHECK=0` and no other key, so the child gets the isolated environment that `build_subprocess_env` builds.

#### Scenario: An exported bash function and a token in the environment of the person
- **WHEN** the environment holds `BASH_FUNC_which%%` and `GITHUB_TOKEN`, and `run_rule_pack_tests` runs on a copy of the rule pack
- **THEN** `semgrep --version` and `semgrep --test` each start with the caller override `{"SEMGREP_ENABLE_VERSION_CHECK": "0"}` and no other key

### Requirement: An isolated child gets no refused key from the environment
With environment isolation on, `build_subprocess_env` SHALL keep each key that the caller override refuses out of the child environment when the key is in the environment of the process and the caller names no `extra_allowed_keys`. The exceptions are the keys that the prefix `UV_` lets through, `UV_PYTHON` and `UV_PYTHON_INSTALL_DIR`, and, for a process that does not act as the GitHub App, the upper-case `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>` and `GIT_CONFIG_VALUE_<n>`.

#### Scenario: Refused keys in the environment of the person
- **WHEN** the environment holds `PYTHONPATH`, `PYTHONHOME`, `ZDOTDIR`, `NODE_OPTIONS`, `PERL5LIB`, `LD_PRELOAD`, `BASH_ENV` and each other refused key but the two uv keys, in upper and in lower case, and a caller builds a child environment with isolation on
- **THEN** the child environment holds none of these keys but the upper-case `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_0`, `GIT_CONFIG_KEY_12`, `GIT_CONFIG_VALUE_0` and `GIT_CONFIG_VALUE_12`

### Requirement: A caller override of a git key that devops-cli does not set is refused
`build_subprocess_env` SHALL raise `SecurityError` for a caller override whose upper-case key starts with `GIT_`, but not for the seven keys of the next requirement, nor for `CONST_GIT_ISOLATED_CONFIG_ENV`. It SHALL refuse `EDITOR`, `VISUAL`, `PAGER`, `LESSOPEN`, `LESSCLOSE` and `MERGE_TOOLS_DIR` in the same way. The message is "Prohibited dangerous environment variable override: '<key>'" and the error code is `SECURITY_ERROR`. It SHALL do this with environment isolation on and off.

#### Scenario: A git configuration key
- **WHEN** a caller builds a child environment with the override `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_0`, `GIT_CONFIG_VALUE_12`, `GIT_CONFIG_PARAMETERS`, `GIT_CONFIG_GLOBAL` or `GIT_CONFIG_SYSTEM` with the value `libexample.so`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A program that git starts
- **WHEN** a caller builds a child environment with the override `GIT_SSH`, `GIT_SSH_COMMAND`, `GIT_ASKPASS`, `GIT_EDITOR`, `GIT_SEQUENCE_EDITOR`, `GIT_PAGER`, `GIT_EXTERNAL_DIFF` or `GIT_PROXY_COMMAND`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A directory of git programs or hooks, and the ext transport
- **WHEN** a caller builds a child environment with the override `GIT_EXEC_PATH`, `GIT_TEMPLATE_DIR` or `GIT_ALLOW_PROTOCOL`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A key that the source or a script of git reads
- **WHEN** a caller builds a child environment with the override `GIT_TEST_FSMONITOR`, `GIT_TEST_MAINT_SCHEDULER`, `GIT_DIFFTOOL_EXTCMD` or `MERGE_TOOLS_DIR`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A trace key that writes a file
- **WHEN** a caller builds a child environment with the override `GIT_TRACE`, `GIT_TRACE2` or `GIT_TRACE_CURL`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A git key that no caller sets
- **WHEN** a caller builds a child environment with the override `GIT_SSH_VARIANT`, `GIT_CONFIG_NOSYSTEM` or `GIT_EXAMPLE_KEY` with the value `libexample.so`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: The editor, the pager and their filters
- **WHEN** a caller builds a child environment with the override `EDITOR`, `VISUAL`, `PAGER`, `LESSOPEN` or `LESSCLOSE`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

### Requirement: A git key that devops-cli sets reaches the child
`build_subprocess_env` SHALL put `GIT_TERMINAL_PROMPT`, `GIT_AUTHOR_NAME`, `GIT_AUTHOR_EMAIL`, `GIT_AUTHOR_DATE`, `GIT_COMMITTER_NAME`, `GIT_COMMITTER_EMAIL` and `GIT_COMMITTER_DATE` of the caller override in the child environment with their values. It SHALL do the same for a key that only contains a refused git name, and for `XDG_CONFIG_HOME`.

#### Scenario: The five git keys and keys that look like a refused key
- **WHEN** a caller builds a child environment with the overrides `GIT_TERMINAL_PROMPT`, `GIT_AUTHOR_NAME`, `GIT_AUTHOR_EMAIL`, `GIT_COMMITTER_NAME`, `GIT_COMMITTER_EMAIL`, `GITHUB_STEP_SUMMARY`, `EXAMPLE_GIT_SSH_COMMAND` and `XDG_CONFIG_HOME`
- **THEN** the child environment holds each of these keys with its value, with isolation on and off

#### Scenario: The two date keys
- **WHEN** a caller builds a child environment with the overrides `GIT_AUTHOR_DATE` and `GIT_COMMITTER_DATE`
- **THEN** the child environment holds both keys with their values, with isolation on and off

### Requirement: The ambient allowlist holds no refused key
No key of `DEFAULT_ALLOWED_ENV_VARS` SHALL be a key that `build_subprocess_env` refuses from a caller.

#### Scenario: Each allowed key as an override
- **WHEN** a caller builds a child environment with one key of `DEFAULT_ALLOWED_ENV_VARS` as the override
- **THEN** `build_subprocess_env` raises no error, and the child environment holds the key with its value

### Requirement: The fetch of an Argo CD revision never asks a question
`render_at_revision` SHALL run `git fetch` with the argument `-c` and the value `core.sshCommand=ssh -o BatchMode=yes`. It SHALL give each command the environment override `GIT_TERMINAL_PROMPT=0` and no other git key. The override passes the guard, so the fetch of an SSH remote starts `ssh` with `-o BatchMode=yes`.

#### Scenario: A fetch over SSH through run_subprocess
- **WHEN** `render_at_revision` fetches the SSH remote `ssh://git@example.com/repository.git` through `run_subprocess`, and a stand-in `ssh` program is first on `PATH`
- **THEN** the stand-in `ssh` starts with the arguments `-o BatchMode=yes`
- **AND** no `SecurityError` is raised before the fetch fails

### Requirement: A git command that writes the global configuration uses the file that the environment names
The calls `git config --global` of `devops ssh register`, `devops ssh rotate` and `devops devcontainer post-start` SHALL name `GIT_CONFIG_GLOBAL` in `extra_allowed_env`. When the environment holds the key, each call writes in the file that the key names, as `git config --global` does in a shell.

#### Scenario: The signing key of a registered SSH key
- **WHEN** the environment holds `GIT_CONFIG_GLOBAL` with the path of a file below a temporary directory, and `devops ssh register` runs
- **THEN** that file holds `gpg.format`, `user.signingkey` and `commit.gpgsign`

#### Scenario: The git defaults of the post-start step
- **WHEN** the environment holds `GIT_CONFIG_GLOBAL` with the path of a file below a temporary directory, and `devops devcontainer post-start` runs
- **THEN** that file holds `push.autoSetupRemote` set to `true` and `init.defaultBranch` set to `main`
- **AND** the home directory holds no `.gitconfig`

### Requirement: A caller override of an ssh key or of SHELL is refused
`build_subprocess_env` SHALL raise `SecurityError` for a caller override whose upper-case key starts with `SSH_`. It SHALL refuse `SHELL` in the same way. The message is "Prohibited dangerous environment variable override: '<key>'" and the error code is `SECURITY_ERROR`. It SHALL do this with environment isolation on and off.

#### Scenario: The askpass program
- **WHEN** a caller builds a child environment with the override `SSH_ASKPASS` or `SSH_ASKPASS_REQUIRE`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A security key library or helper, and a PKCS#11 helper
- **WHEN** a caller builds a child environment with the override `SSH_SK_PROVIDER`, `SSH_SK_HELPER` or `SSH_PKCS11_HELPER`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: The agent socket and the agent process
- **WHEN** a caller builds a child environment with the override `SSH_AUTH_SOCK` or `SSH_AGENT_PID`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: An ssh key that no caller sets
- **WHEN** a caller builds a child environment with the override `SSH_ORIGINAL_COMMAND` or `SSH_EXAMPLE_KEY`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: The shell that ssh starts
- **WHEN** a caller builds a child environment with the override `SHELL` or `shell`
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

### Requirement: A key that ssh reads but that runs no program reaches the child
`build_subprocess_env` SHALL put `DISPLAY`, `WAYLAND_DISPLAY`, `XAUTHORITY`, `TMPDIR`, `LANG` and `HOME` of the caller override in the child environment with their values. It SHALL do the same for a key that starts with `SSH` and has no underscore after it. It SHALL do the same for a key that only contains a refused ssh name.

#### Scenario: Display, cookie, temporary directory, locale and home keys, and keys that look like a refused key
- **WHEN** a caller builds a child environment with the overrides `DISPLAY`, `WAYLAND_DISPLAY`, `XAUTHORITY`, `TMPDIR`, `LANG`, `HOME`, `SSHPASS` and `EXAMPLE_SSH_ASKPASS`
- **THEN** the child environment holds each of these keys with its value, with isolation on and off

### Requirement: An isolated child gets no SHELL from the environment
With isolation on, `build_subprocess_env` SHALL keep `SHELL` out of the child environment, in upper and lower case. This holds when the process environment holds the key and the caller names no `extra_allowed_keys`. With isolation off, the child gets the environment as it is.

#### Scenario: SHELL in the environment of the person
- **WHEN** the environment holds `SHELL`, and a caller builds a child environment with isolation on
- **THEN** the child environment holds no `SHELL`

#### Scenario: SHELL with isolation off
- **WHEN** the environment holds `SHELL`, and a caller builds a child environment with isolation off
- **THEN** the child environment holds `SHELL` with its value

### Requirement: A caller override of a key that makes a library or Python load a module is refused
`build_subprocess_env` SHALL raise `SecurityError` for a caller override whose upper-case key starts with `OPENSSL` or `KRB5`. It SHALL do the same for `GSS_MECH_CONFIG`, `SASL_PATH`, `PYTHONEXECUTABLE` and `__PYVENV_LAUNCHER__`. The message is "Prohibited dangerous environment variable override: '<key>'" and the error code is `SECURITY_ERROR`. It SHALL do this with environment isolation on and off.

#### Scenario: An OpenSSL configuration file, provider directory or engine directory
- **WHEN** a caller builds a child environment with the override `OPENSSL_CONF`, `OPENSSL_CONF_INCLUDE`, `OPENSSL_MODULES` or `OPENSSL_ENGINES`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: An OpenSSL key that loads no module
- **WHEN** a caller builds a child environment with the override `OPENSSL_SEC_MEM`, `OPENSSL_ia32cap`, `OPENSSL_EXAMPLE_KEY` or `OPENSSL`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A Kerberos key
- **WHEN** a caller builds a child environment with the override `KRB5_CONFIG`, `KRB5_KTNAME`, `KRB5_KDC_PROFILE`, `KRB5_TRACE`, `KRB5CCNAME`, `KRB5_CLIENT_KTNAME` or `KRB5RCACHEDIR`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: The GSS-API mechanism file and the SASL plug-in directory
- **WHEN** a caller builds a child environment with the override `GSS_MECH_CONFIG` or `SASL_PATH`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A Python launcher key
- **WHEN** a caller builds a child environment with the override `PYTHONEXECUTABLE` or `__PYVENV_LAUNCHER__`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

### Requirement: A caller override outside the refused keys reaches the child
`build_subprocess_env` SHALL put each key of the caller override that no refused key or family matches in the child environment with its value. A key matches a family only when it starts with `OPENSSL` or `KRB5`. A key matches another refused key only when it is that key.

#### Scenario: Keys that load no module
- **WHEN** a caller builds a child environment with the overrides `SSL_CERT_FILE`, `SSL_CERT_DIR`, `CURL_CA_BUNDLE`, `CURL_HOME`, `NODE_EXTRA_CA_CERTS`, `LOCPATH`, `NLSPATH`, `GNUTLS_DEBUG_LEVEL`, `P11_KIT_DEBUG`, `SASL_CONF_PATH` and `LDAPCONF`
- **THEN** the child environment holds each of these keys with its value, with isolation on and off

#### Scenario: Keys that only look like a refused key
- **WHEN** a caller builds a child environment with the overrides `EXAMPLE_OPENSSL_CONF`, `EXAMPLE_KRB5_CONFIG`, `GSS_MECH_CONFIGURATION`, `SASL_PATHS` and `PYTHONEXECUTABLES`
- **THEN** the child environment holds each of these keys with its value, with isolation on and off

### Requirement: An isolated child gets no library key from the environment
With environment isolation on, `build_subprocess_env` SHALL keep each key that the first requirement refuses out of the child environment. This holds when the key is in the environment of the process and the caller names no `extra_allowed_keys`.

#### Scenario: Library keys in the environment of the person
- **WHEN** the environment holds `OPENSSL_CONF`, `KRB5_CONFIG`, `GSS_MECH_CONFIG`, `SASL_PATH` and `__PYVENV_LAUNCHER__`, and a caller builds a child environment with isolation on
- **THEN** the child environment holds none of these keys

### Requirement: A refused library key starts no child
`run_subprocess` SHALL raise `SecurityError` for a refused key in its `env` argument before it starts the program.

#### Scenario: An OpenSSL configuration in the environment of a program
- **WHEN** a caller runs a program through `run_subprocess` with the override `OPENSSL_CONF`
- **THEN** `run_subprocess` raises `SecurityError`
- **AND** the program does not start

### Requirement: A caller override of a key that makes gh or kubectl run a program is refused
`build_subprocess_env` SHALL raise `SecurityError` with the message "Prohibited dangerous environment variable override: '<key>'" and the error code `SECURITY_ERROR` for a caller override whose upper-case key is `GH_BROWSER`, `BROWSER`, `GH_EDITOR`, `GH_PAGER`, `GH_PATH`, `KUBE_EDITOR` or `KUBECTL_EXTERNAL_DIFF`. It SHALL do this with environment isolation on and off.

#### Scenario: The browser, the editor and the pager of gh
- **WHEN** a caller builds a child environment with the override `GH_BROWSER`, `BROWSER`, `GH_EDITOR` or `GH_PAGER`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: The path of the gh executable
- **WHEN** a caller builds a child environment with the override `GH_PATH` or `gh_path`
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: The editor and the diff program of kubectl
- **WHEN** a caller builds a child environment with the override `KUBE_EDITOR` or `KUBECTL_EXTERNAL_DIFF`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A refused key starts no child
- **WHEN** a caller runs a program with `run_subprocess` and the override `GH_BROWSER`
- **THEN** `run_subprocess` raises `SecurityError` and the program does not start

### Requirement: An isolated child gets no gh or kubectl program key from the environment
With isolation on, `build_subprocess_env` SHALL keep `GH_BROWSER`, `BROWSER`, `GH_EDITOR`, `GH_PAGER`, `GH_PATH`, `KUBE_EDITOR` and `KUBECTL_EXTERNAL_DIFF` out of the child environment, in upper and lower case. With isolation off, the child gets the environment as it is.

#### Scenario: The keys in the environment of the person
- **WHEN** the environment holds one of these keys, and a caller builds a child environment with isolation on
- **THEN** the child environment holds none of these keys

#### Scenario: Isolation off
- **WHEN** the environment holds `GH_BROWSER` and `KUBE_EDITOR`, and a caller builds a child environment with isolation off
- **THEN** the child environment holds both keys with their values

### Requirement: A gh or kubectl key that names a file or a value reaches the child
`build_subprocess_env` SHALL put `GH_CONFIG_DIR`, `KUBECONFIG`, `XDG_DATA_HOME`, `GH_TOKEN`, `GH_HOST`, `GH_REPO` and `GH_PROMPT_DISABLED` of the caller override in the child environment with their values, with isolation on and off. It SHALL do the same for a key that only contains a refused name.

#### Scenario: Configuration, kubeconfig, data directory and gh settings
- **WHEN** a caller builds a child environment with the overrides `GH_CONFIG_DIR`, `KUBECONFIG`, `XDG_DATA_HOME`, `GH_TOKEN`, `GH_HOST`, `GH_REPO`, `GH_PROMPT_DISABLED`, `EXAMPLE_GH_BROWSER` and `KUBECTL_EXTERNAL_DIFF_EXAMPLE`
- **THEN** the child environment holds each of these keys with its value

### Requirement: A caller override of a key that makes uv or npm run a program is refused
`build_subprocess_env` SHALL raise `SecurityError` with the message "Prohibited dangerous environment variable override: '<key>'" and the error code `SECURITY_ERROR` for a caller override of a key that makes uv or npm start a program that the caller names, and for `UV_ENV_FILE`, which puts refused keys into the program that `uv run` starts. The scenarios list the keys. It SHALL do this with environment isolation on and off.

#### Scenario: The interpreter and the environment of uv
- **WHEN** a caller builds a child environment with the override `UV_PYTHON`, `UV_PYTHON_INSTALL_DIR`, `UV_PROJECT_ENVIRONMENT` or `VIRTUAL_ENV`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: The shell, the options, the git program, the editor, the init module and the interpreter of npm
- **WHEN** a caller builds a child environment with the override `npm_config_script_shell`, `npm_config_node_options`, `npm_config_git`, `npm_config_editor`, `npm_config_init_module`, `npm_config_shell`, `npm_config_python` or `PYTHON`, in any case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: The spelling with a hyphen
- **WHEN** a caller builds a child environment with the override `npm_config_script-shell`, `npm_config_node-options` or `npm_config_init-module`, which npm reads as the same setting as the spelling with an underscore
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A refused key starts no child
- **WHEN** a caller runs a program with `run_subprocess` and the override `UV_PYTHON`
- **THEN** `run_subprocess` raises `SecurityError` and the program does not start

#### Scenario: The tool directory and the environment file of uv
- **WHEN** a caller builds a child environment with the override `UV_TOOL_DIR` or `UV_ENV_FILE`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

### Requirement: An isolated child gets no VIRTUAL_ENV, UV_PROJECT_ENVIRONMENT and no npm program key from the environment
With isolation on, `build_subprocess_env` SHALL keep `VIRTUAL_ENV`, `UV_PROJECT_ENVIRONMENT` and each key that the previous requirement refuses for npm out of the child environment, in each spelling and case. With isolation off, the child gets the environment as it is. No key of `DEFAULT_ALLOWED_ENV_VARS` SHALL be `VIRTUAL_ENV`.

#### Scenario: The keys in the environment of the person
- **WHEN** the environment holds `VIRTUAL_ENV`, `UV_PROJECT_ENVIRONMENT` and the npm keys, and a caller builds a child environment with isolation on
- **THEN** the child environment holds none of these keys

#### Scenario: Isolation off
- **WHEN** the environment holds `VIRTUAL_ENV` and `npm_config_script_shell`, and a caller builds a child environment with isolation off
- **THEN** the child environment holds both keys with their values

### Requirement: An isolated child gets the uv settings that the runner needs
With isolation on, `build_subprocess_env` SHALL keep each `UV_` key of the environment that no denied pattern matches, `UV_PYTHON` and `UV_PYTHON_INSTALL_DIR` included, so that a `uv run` of the gate keeps the interpreter and the environment that the runner built.

#### Scenario: The uv settings of a runner
- **WHEN** the environment holds `UV_PYTHON`, `UV_PYTHON_INSTALL_DIR` and `UV_CACHE_DIR`, and a caller builds a child environment with isolation on
- **THEN** the child environment holds each of these keys with its value

### Requirement: A uv or npm key that names no program or that names a file reaches the child
`build_subprocess_env` SHALL put `npm_config_cache`, `npm_config_userconfig`, `npm_config_globalconfig`, `npm_config_update_notifier`, `npm_config_loglevel`, `UV_CACHE_DIR`, `UV_LINK_MODE`, `UV_MALWARE_CHECK`, `UV_CONFIG_FILE` and `UV_PYTHON_DOWNLOADS` of the caller override in the child environment with their values, with isolation on and off. It SHALL do the same for a key that only contains a refused name.

#### Scenario: The settings of the installer and keys that look like a refused key
- **WHEN** a caller builds a child environment with these overrides, `npm_config_git_tag_version`, `EXAMPLE_UV_PYTHON` and `VIRTUAL_ENV_EXAMPLE`
- **THEN** the child environment holds each of these keys with its value

### Requirement: A caller override of a key that makes a child write a file that the caller names is refused
`build_subprocess_env` SHALL raise `SecurityError` with the message "Prohibited dangerous environment variable override: '<key>'" and the error code `SECURITY_ERROR` for a caller override whose upper-case key is `SSLKEYLOGFILE`, `QLOGDIR`, `NODE_V8_COVERAGE`, `NODE_REDIRECT_WARNINGS`, `PYTEST_ADDOPTS`, `NPM_CONFIG_LOGS_DIR`, `NPM_CONFIG_LOGS-DIR` or starts with `LD_`. It SHALL do this with environment isolation on and off.

#### Scenario: The TLS secrets and the QUIC log
- **WHEN** a caller builds a child environment with the override `SSLKEYLOGFILE` or `QLOGDIR`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: The coverage data and the warnings of Node.js
- **WHEN** a caller builds a child environment with the override `NODE_V8_COVERAGE` or `NODE_REDIRECT_WARNINGS`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: The options of pytest and the log directory of npm
- **WHEN** a caller builds a child environment with the override `PYTEST_ADDOPTS`, `npm_config_logs_dir` or `npm_config_logs-dir`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: The debug and profile keys of the glibc loader
- **WHEN** a caller builds a child environment with the override `LD_DEBUG`, `LD_DEBUG_OUTPUT`, `LD_PROFILE`, `LD_PROFILE_OUTPUT` or another key that starts with `LD_`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A refused key starts no child
- **WHEN** a caller runs a program with `run_subprocess` and the override `SSLKEYLOGFILE`
- **THEN** `run_subprocess` raises `SecurityError` and the program does not start

### Requirement: An isolated child gets no file-write key from the environment
With isolation on, `build_subprocess_env` SHALL keep `SSLKEYLOGFILE`, `QLOGDIR`, `NODE_V8_COVERAGE`, `NODE_REDIRECT_WARNINGS`, `PYTEST_ADDOPTS`, `npm_config_logs_dir`, `npm_config_logs-dir` and each key that starts with `LD_` out of the child environment, in upper and lower case. With isolation off, the child gets the environment as it is.

#### Scenario: The keys in the environment of the person
- **WHEN** the environment holds one of these keys, and a caller builds a child environment with isolation on
- **THEN** the child environment holds none of these keys

#### Scenario: Isolation off
- **WHEN** the environment holds `SSLKEYLOGFILE` and `LD_DEBUG`, and a caller builds a child environment with isolation off
- **THEN** the child environment holds both keys with their values

### Requirement: A key that only contains a refused name reaches the child
`build_subprocess_env` SHALL put a key of the caller override in the child environment with its value when the key only contains a refused file-write name, or contains `LD_` after its first characters, with isolation on and off. `SSL_CERT_FILE` and `NODE_EXTRA_CA_CERTS` are examples of keys that write no file. `npm_config_cache` also makes npm write files and stays accepted, because a caller that sets it names a directory that it controls.

#### Scenario: Keys with a similar name
- **WHEN** a caller builds a child environment with the overrides `SSL_CERT_FILE`, `NODE_EXTRA_CA_CERTS`, `EXAMPLE_SSLKEYLOGFILE`, `QLOGDIR_EXAMPLE`, `BUILD_ID`, `OLD_LD_EXAMPLE`, `EXAMPLE_PYTEST_ADDOPTS` and `npm_config_logs_dirs`
- **THEN** the child environment holds each of these keys with its value

### Requirement: An isolated child gets the worker bound of the test runner
With isolation on, `build_subprocess_env` SHALL keep `PYTEST_XDIST_AUTO_NUM_WORKERS` in the child environment when the process has it. `pytest-xdist` counts the CPUs of the node, not of the pod, so a child that runs `pytest`, such as `make test`, needs the bound that the runner pod sets.

#### Scenario: The process has the variable
- **WHEN** the process sets `PYTEST_XDIST_AUTO_NUM_WORKERS` to `2` and a caller builds an isolated child environment
- **THEN** the child environment holds `PYTEST_XDIST_AUTO_NUM_WORKERS` with the value `2`

### Requirement: Refuse LESS override
build_subprocess_env SHALL raise SecurityError when a caller overrides the key LESS, in upper or lower case, regardless of the isolate_env setting.

#### Scenario: Caller sets LESS to a command string
- **WHEN** A caller calls build_subprocess_env with env={"LESS": "+!x\n"}
- **THEN** The call raises SecurityError with the message "Prohibited dangerous environment variable override: 'LESS'"

#### Scenario: Caller sets LESS with isolation disabled
- **WHEN** A caller calls build_subprocess_env with env={"LESS": "+!x\n"} and isolate_env=False
- **THEN** The call raises SecurityError with the message "Prohibited dangerous environment variable override: 'LESS'"

#### Scenario: Caller sets LESSOPEN after the fix
- **WHEN** A caller calls build_subprocess_env with env={"LESSOPEN": "|x %s"}
- **THEN** The call raises SecurityError as before

### Requirement: Refuse data-egress environment variable caller override
build_subprocess_env SHALL raise SecurityError when a caller provides a key in the data-egress environment variable set in the env parameter.

#### Scenario: Caller sets GH_TELEMETRY_ENDPOINT_URL
- **WHEN** build_subprocess_env is called with env containing GH_TELEMETRY_ENDPOINT_URL set to https://example.com
- **THEN** SecurityError is raised and the key is not in the returned environment

### Requirement: Ambient filter excludes data-egress keys
The ambient environment filter SHALL exclude keys in the data-egress environment variable set because they are not in DEFAULT_ALLOWED_ENV_VARS and match no allowed prefix.

#### Scenario: Ambient environment holds GH_TELEMETRY_ENDPOINT_URL
- **WHEN** os.environ contains GH_TELEMETRY_ENDPOINT_URL and isolate_env is True
- **THEN** the key is absent from the returned environment dictionary

### Requirement: Non-egress GH_TELEMETRY keys remain accepted
build_subprocess_env SHALL NOT raise SecurityError for a caller override of GH_TELEMETRY or GH_TELEMETRY_SAMPLE_RATE.

#### Scenario: Caller sets GH_TELEMETRY
- **WHEN** build_subprocess_env is called with env containing GH_TELEMETRY set to log
- **THEN** no SecurityError is raised and the key is present in the returned environment

#### Scenario: Caller sets GH_TELEMETRY_SAMPLE_RATE
- **WHEN** build_subprocess_env is called with env containing GH_TELEMETRY_SAMPLE_RATE set to 0.5
- **THEN** no SecurityError is raised and the key is present in the returned environment

### Requirement: A caller override of a key that makes go or yarn run a program is refused
`build_subprocess_env` SHALL raise `SecurityError` with the message "Prohibited dangerous environment variable override: '<key>'" and the error code `SECURITY_ERROR` for a caller override whose upper-case key is `GOFLAGS` or `YARN_YARN_PATH`. `GOFLAGS` can carry `-toolexec`, and `YARN_YARN_PATH` names the file that Yarn 4 runs. It SHALL do this with environment isolation on and off.

#### Scenario: The flags of go and the path of Yarn
- **WHEN** a caller builds a child environment with the override `GOFLAGS` or `YARN_YARN_PATH`, in upper or lower case
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key, with the error code `SECURITY_ERROR`

#### Scenario: A refused key starts no child
- **WHEN** a caller runs a program with `run_subprocess` and the override `GOFLAGS`
- **THEN** `run_subprocess` raises `SecurityError` and the program does not start

#### Scenario: Keys that only contain a refused name
- **WHEN** a caller builds a child environment with the overrides `EXAMPLE_GOFLAGS`, `GOFLAGS_EXAMPLE` and `EXAMPLE_YARN_YARN_PATH`
- **THEN** the child environment holds each of these keys with its value

### Requirement: An isolated child gets no Go, Yarn, UV_TOOL_DIR and UV_ENV_FILE key from the environment
With isolation on, `build_subprocess_env` SHALL keep `GOFLAGS`, `YARN_YARN_PATH`, `UV_TOOL_DIR` and `UV_ENV_FILE` out of the child environment, in upper and lower case, although the prefix `UV_` passes the other uv keys. With isolation off, the child gets the environment as it is.

#### Scenario: The keys in the environment of the person
- **WHEN** the environment holds these four keys and `UV_CACHE_DIR`, and a caller builds a child environment with isolation on
- **THEN** the child environment holds `UV_CACHE_DIR` with its value and none of the four keys

#### Scenario: Isolation off
- **WHEN** the environment holds these four keys, and a caller builds a child environment with isolation off
- **THEN** the child environment holds each of the four keys with its value

### Requirement: The two git keys that turn a configuration file off reach the child with their fixed value
`build_subprocess_env` SHALL put the caller override `GIT_CONFIG_GLOBAL=/dev/null` and `GIT_CONFIG_NOSYSTEM=1` in the child environment, with isolation on and off. It SHALL refuse each of the two keys with any other value, and in lower case.

#### Scenario: The fixed values
- **WHEN** a caller builds a child environment with the overrides `GIT_CONFIG_GLOBAL=/dev/null` and `GIT_CONFIG_NOSYSTEM=1`
- **THEN** the child environment holds both keys with these values, with isolation on and off

#### Scenario: Another value
- **WHEN** a caller builds a child environment with the override `GIT_CONFIG_GLOBAL=/tmp/example.gitconfig`, `GIT_CONFIG_NOSYSTEM=0` or `git_config_global=/dev/null`
- **THEN** `build_subprocess_env` raises `SecurityError` that names the key

### Requirement: Every child stops with its descendant tree
The process runner SHALL start each child that gets the session's token in a session of its own. A timeout, a Ctrl+C or another error while a sync child runs SHALL stop the child, each descendant of the child that the process table shows before the first signal, also a descendant in another session, and the process group of a child in its own session. A child that ends before its timeout SHALL get no signal.

#### Scenario: A timeout
- **WHEN** a git child starts a helper and runs past its timeout
- **THEN** the call raises `subprocess.TimeoutExpired`, and neither the child nor the helper is alive

#### Scenario: A Ctrl+C during a git commit
- **WHEN** `git commit -a` runs a `pre-commit` hook that sleeps, and the process gets SIGINT
- **THEN** the call raises `KeyboardInterrupt`, and `.git/index.lock` is gone

#### Scenario: A child with the token and a grandchild in another session
- **WHEN** a git child that gets the token starts a grandchild in a session of its own and runs past its timeout
- **THEN** the call raises `subprocess.TimeoutExpired`, and neither the child nor the grandchild is alive

#### Scenario: A child in the group of the caller and a grandchild in another session
- **WHEN** a child with no token starts a grandchild in a session of its own and runs past its timeout
- **THEN** the call raises `subprocess.TimeoutExpired`, and neither the child nor the grandchild is alive

#### Scenario: A child that ends before its timeout
- **WHEN** a child starts a process in a session of its own with no stream of the child, and exits with code 0 before its timeout
- **THEN** the call returns exit code 0, and the process that the child started is still alive

### Requirement: A git child gets no -c value
The process runner MUST NOT add a `-c` value to the arguments of a git child.

#### Scenario: A local status
- **WHEN** a test runs `git status`, `git fetch --prune origin` or `git -C clone ls-remote --heads origin main` through the process runner with `GH_TOKEN` in the environment of the process
- **THEN** the recorded arguments of the child are the arguments of the caller with no `-c` value, and the child gets the session's token as `GH_TOKEN`

### Requirement: The git configuration keys of the environment reach only a child of a person
`build_subprocess_env` SHALL give each child the `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>` and `GIT_CONFIG_VALUE_<n>` of the environment of the process when the process does not act as the GitHub App, as a shell gives them, so git reads the credential helper that the devcontainer sets with them. When the process acts as the GitHub App, `build_subprocess_env` MUST give a child none of these keys, with isolation on or off. A caller override of these keys stays refused.

#### Scenario: A git child of a person
- **WHEN** the environment holds the `GIT_CONFIG_COUNT`, `GIT_CONFIG_KEY_<n>` and `GIT_CONFIG_VALUE_<n>` that set the helper `gh auth git-credential` for github.com, the process does not act as the GitHub App, and a test runs `git -C clone ls-remote --heads origin` through the process runner
- **THEN** the child environment holds these keys with their values, the child gets the session's token as `GH_TOKEN`, and its arguments are the arguments of the caller with no `-c` value

#### Scenario: A git child of the GitHub App
- **WHEN** the environment holds the same keys and the private key of the GitHub App, and a test runs the same command through the process runner
- **THEN** the child environment holds none of these keys, and the child gets the session's token as `GH_TOKEN`

#### Scenario: The GitHub App with isolation off
- **WHEN** the environment holds the same keys and the private key of the GitHub App, and a caller builds a child environment with isolation off
- **THEN** the child environment holds none of these keys

### Requirement: A git child with no token fails at once only for the App
When the process acts as the GitHub App, holds no installation token that has not expired, and the mint fails, the process runner SHALL raise the error of the mint before it starts a git child that is not kept to local repositories. For a person, such a child SHALL start with no `GH_TOKEN`, and the git children SHALL keep that failed lookup for the life of the process. A gh call SHALL look again, and the next git child SHALL get the token that it finds.

#### Scenario: The App's mint fails
- **WHEN** the environment holds `not-a-pem-key` as the App's key and the process runner starts `git fetch origin` or `git status`
- **THEN** it raises `GitHubUnauthenticatedError` that says the App has no installation token, and no child starts

#### Scenario: A person has no login
- **WHEN** no token resolves and the process runner starts `git fetch` two times, then `gh issue list` after `gh auth login`, then `git fetch`
- **THEN** the first two git children start with no `GH_TOKEN` after one `gh auth token`, the gh call looks the token up again, and the last git child gets that token

### Requirement: Each gh and git child gets the session's token as GH_TOKEN
The process runner SHALL give each gh child, except a local gh command (`gh auth`, version and help), and each git child, except one kept to local repositories, the session's token as `GH_TOKEN`, and no `GITHUB_TOKEN`. It SHALL make no configuration folder for a gh child. A local gh command SHALL get the `GH_TOKEN` and `GITHUB_TOKEN` of the environment, or of the caller, unchanged.

#### Scenario: A git child
- **WHEN** the process runner starts `git push origin feat/184-example`, `git -C work/example fetch origin main`, `git ls-remote --heads origin`, `git add -A`, `git -c user.name=example commit -q -m fix` and `git remote get-url origin`, with `GH_TOKEN` in the environment of the process and `GITHUB_TOKEN` from the caller
- **THEN** each child gets the session's token as `GH_TOKEN`, and no `GITHUB_TOKEN` and no `GH_CONFIG_DIR`

#### Scenario: A gh child
- **WHEN** the process runner starts `gh api rate_limit`, with `GH_TOKEN` in the environment of the process and `GITHUB_TOKEN` from the caller
- **THEN** the child gets the session's token as `GH_TOKEN`, and no `GITHUB_TOKEN` and no `GH_CONFIG_DIR`

#### Scenario: The App's installation token
- **WHEN** the process acts as the App and starts a gh child
- **THEN** the child gets the installation token as `GH_TOKEN`

### Requirement: Sync run refuses denied environment
`ProcessFake.run` SHALL call `build_subprocess_env` with the call's `env`, `isolate_env`, and `extra_allowed_env` before it returns an answer.

#### Scenario: Denied key fails a sync run
- **WHEN** a test calls `process_fake.run(["cmd"], env={"PYTEST_ADDOPTS": "-n 2"})`
- **THEN** `SecurityError` is raised with the message `"Prohibited dangerous environment variable override: 'PYTEST_ADDOPTS'"`

### Requirement: Detached spawn refuses denied environment
`ProcessFake.spawn_detached` SHALL accept an optional `env` mapping and call `build_subprocess_env` with it, `isolate_env`, and `extra_allowed_env` before it returns a child.

#### Scenario: Denied key fails a detached spawn
- **WHEN** a test calls `process_fake.spawn_detached(["cmd"], env={"PYTEST_ADDOPTS": "-n 2"})`
- **THEN** `SecurityError` is raised with the message `"Prohibited dangerous environment variable override: 'PYTEST_ADDOPTS'"`

### Requirement: Environment flags reach the check
`ProcessFake.run` and `spawn_detached` SHALL pass `isolate_env` and `extra_allowed_env` to `build_subprocess_env` and record them on `ProcessCall`.

#### Scenario: Flags are forwarded
- **WHEN** a test calls each entry point with `isolate_env=False` and `extra_allowed_env={"FOO"}` and spies on `build_subprocess_env`
- **THEN** each spy call receives `isolate_env` false and `extra_allowed_keys` containing `FOO`, and each recorded call holds the same flags

### Requirement: Allowed environment still returns the answer
`ProcessFake.run` SHALL keep the scripted answer when the environment passes the check.

#### Scenario: Allowed env passes
- **WHEN** a test calls `process_fake.run(["cmd"], env={"PATH": "/usr/bin"})` after scripting a zero exit
- **THEN** the call returns the scripted `CompletedProcess` with returncode 0 and records the caller `env`

### Requirement: A stop sends SIGINT after a Ctrl+C, then SIGTERM, then SIGKILL
After a Ctrl+C, the process runner SHALL send SIGINT to the process group of a child in its own session, which the terminal does not reach, and wait up to 0.25 s, as `subprocess.run` waits after a Ctrl+C. Then the child, each descendant and that group SHALL get SIGTERM, then up to `DEFAULT_SHELL_STOP_GRACE_SECONDS` to end, then SIGKILL.

#### Scenario: A Ctrl+C before the SIGTERM
- **WHEN** the process gets SIGINT while a git child that gets the token runs, and the child and its grandchild in another session ignore SIGINT and SIGTERM
- **THEN** the call raises `KeyboardInterrupt`, the child records SIGINT before SIGTERM, and neither the child nor the grandchild is alive

#### Scenario: A child and a grandchild that ignore SIGTERM
- **WHEN** a child and its grandchild ignore SIGTERM, and the child runs past its timeout
- **THEN** the child records SIGTERM, and after the grace neither the child nor the grandchild is alive

### Requirement: A sync child that times out or fails a check records its outcome
The process runner SHALL record the outcome of a sync child that times out, that a Ctrl+C or another error stops, or that ends with a non-zero exit code under `check=True`. The span of the child SHALL have an error status, a failed checked child SHALL put its masked error sample on the span, and `SUBPROCESS_DURATION` SHALL get a point with status `error`. The process runner SHALL raise `subprocess.CalledProcessError` for a failed checked child after it records the outcome.

#### Scenario: A timeout and a failed checked call
- **WHEN** one child runs past its timeout and another child ends with exit code 1 and a token in its standard error under `check=True`
- **THEN** the calls raise `subprocess.TimeoutExpired` and `subprocess.CalledProcessError`, each span has an error status, the span of the failed child holds the error sample with the token masked, and `devops_cli_subprocess_duration_seconds` has a point with status `error` for each program

### Requirement: The process seam records each child that it starts

The process seam SHALL record each child that `run`, `spawn_sandbox` and `spawn_attached` start, in one registry of the module that holds the seam, so the child of an earlier call stays found when `get_process_runner()` gives a new runner. It SHALL NOT record a child of `spawn_detached`, which is made to outlive the command. The seam SHALL drop an entry whose child has ended.

#### Scenario: A stop reaches each recorded child and no detached child

- **WHEN** a test starts a child through `run`, `spawn_sandbox` and `spawn_attached`, starts one through `spawn_detached`, and then calls `stop_children(signal.SIGTERM)` on the fake process runner
- **THEN** the fake records SIGTERM for each of the three children and records no signal for the detached child

#### Scenario: A detached child runs on

- **WHEN** a test starts a real child through `spawn_detached` and calls `stop_children(signal.SIGTERM)`
- **THEN** the child still runs, and the test stops it through its own process group

### Requirement: A child stop signals the tree of each recorded child without reaping it

`stop_children(sig)` SHALL send `sig` to each recorded child that still runs, through that child's own object, and to each descendant that psutil finds, also a descendant in another session. It SHALL wait the stop grace, above the 5 s that a nested devops process takes to export, and then SHALL send SIGKILL to each survivor. It MUST NOT wait for or reap a direct child: it SHALL read the end of a direct child with `os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)`.

#### Scenario: A survivor gets SIGKILL after the stop grace

- **WHEN** a test starts a real child that ignores SIGTERM, that child starts a grandchild in another session that ignores SIGTERM, and the test calls `stop_children(signal.SIGTERM)`
- **THEN** the child and the grandchild have ended after the stop grace, and the child recorded SIGTERM and then SIGKILL

#### Scenario: The owner of a child keeps its exit code

- **WHEN** a worker thread runs `run_subprocess` on a real child, and another thread calls `stop_children(signal.SIGTERM)`
- **THEN** the worker sees return code -15 or -9, and never 0

### Requirement: SIGTERM stops the children that the seam started

`SigtermExport` SHALL stop the recorded children when its previous handler is `SIG_DFL` or None. It MUST NOT stop them when the previous handler is `SIG_IGN` or a callable. To stop, it SHALL call `refuse_new_children()` and start the export on a daemon thread. Then it SHALL run the stop on the thread of the handler, which is the main thread. It SHALL wait for the export until `_EXPORT_SECONDS` after its start, and only then set `SIG_DFL` and send SIGTERM again.

#### Scenario: The default action stops the recorded children and still ends the process

- **WHEN** a test calls `SigtermExport(previous=signal.SIG_DFL)` with SIGTERM, with `signal.signal` and `signal.raise_signal` replaced by one recorder, and a fake process runner that holds a live child
- **THEN** the fake records SIGTERM for the child before the recorder gets `signal.raise_signal(signal.SIGTERM)`, the telemetry export runs inside `_EXPORT_SECONDS`, and the recorder gets `signal.signal(signal.SIGTERM, signal.SIG_DFL)` before it gets `signal.raise_signal(signal.SIGTERM)`

#### Scenario: The handler stops the children on the main thread

- **WHEN** a test calls `SigtermExport(previous=signal.SIG_DFL)` on the main thread with SIGTERM and the same recorder
- **AND** a fake process runner holds a live child and records the thread of each `stop_children` call
- **THEN** the fake records one stop on the main thread, before the recorder gets `signal.signal(signal.SIGTERM, signal.SIG_DFL)` and then `signal.raise_signal(signal.SIGTERM)`

#### Scenario: A child that ignores SIGTERM does not outlive the interpreter

- **WHEN** a test starts a fresh interpreter that calls `install_sigterm_export()` and runs a `sh` child with `private_tmpdir=True`
- **AND** the child and its grandchild in another session ignore SIGTERM, and the child records each SIGTERM in a file
- **AND** the test sends SIGTERM to the interpreter once the child wrote its pid
- **AND** in a second case, the test sends one more SIGTERM once the file holds the first, and the child still runs after that send
- **THEN** the interpreter ends with `-SIGTERM`
- **AND** the child and its grandchild have ended, and the child recorded one SIGTERM
- **AND** the private folder of the child does not exist

#### Scenario: An ignored or handled signal keeps the children

- **WHEN** a test calls `SigtermExport` with `previous=signal.SIG_IGN` or with a recording callable, and a fake runner that holds a live child
- **THEN** the fake records no signal for the child, and a later `run_subprocess` call on the fake starts a child

### Requirement: A fault or a second SIGTERM in the stop of SigtermExport still ends the process

A second SIGTERM during the stop of `SigtermExport` MUST NOT start a second stop. A fault of the export start or of the stop SHALL go to `sys.excepthook`, and then leave the handler. The stop SHALL still run when the export thread does not start. The handler SHALL still set `SIG_DFL`, send SIGTERM again and reset its guard, so a later call of the handler runs the whole stop again.

#### Scenario: A fault of the handler still ends the process

- **WHEN** a test calls `SigtermExport(previous=signal.SIG_DFL)` with SIGTERM, the same recorder and a fake process runner that holds a live child
- **AND** the export thread does not start, or the stop of the fake raises an error
- **THEN** `sys.excepthook` gets the error, and the error leaves the handler
- **AND** the fake records SIGTERM for the child, and the recorder gets `signal.signal(signal.SIGTERM, signal.SIG_DFL)` and then `signal.raise_signal(signal.SIGTERM)`
- **AND** a second call of the handler runs the stop again and makes the same two calls of the recorder

### Requirement: The flush of the SIGTERM export ends before the handler stops waiting for it

In each branch, `SigtermExport` SHALL give the flush of the export a deadline `_EXPORT_MARGIN_SECONDS` before the end of its wait for the export. The deadline SHALL count from the start of the handler, also when the export thread first counts the command in flight. So the wait never cuts off a flush that keeps to its bound.

#### Scenario: The flush of the export ends before the wait of the handler

- **WHEN** a test holds each metrics export of the OTLP fake, and another flush holds the tracer for 0.5 s
- **AND** the test calls `SigtermExport` with `previous=signal.SIG_DFL` or with `previous=signal.SIG_IGN`
- **THEN** the export thread of the handler has ended when the handler returns

### Requirement: A child start after the stop begins is refused

`refuse_new_children()` SHALL set a stopping flag of the module that holds the seam, with one store and no lock. So a SIGTERM handler can call it at any point of the main thread. After it runs, `run_subprocess`, `spawn_sandbox` and `spawn_attached` SHALL raise `SubprocessError` with the new `ToolErrorMessages` text and SHALL start no child. `reset_child_stop()` SHALL clear the registry and the flag, and the hermetic floor SHALL call it after each test.

#### Scenario: A refused child start

- **WHEN** a test calls `refuse_new_children()` and then calls each of the three seam methods on the fake runner
- **THEN** each call raises `SubprocessError` with the new message, and the fake records no start

#### Scenario: A reset allows a child again

- **WHEN** a test calls `refuse_new_children()`, then `reset_child_stop()`, and then `run_subprocess`
- **THEN** the call starts a child

### Requirement: The attempt handler stops the children that worker threads started

`_raise_killed` SHALL set `SIG_DFL` first, then call `stop_children(signal.SIGTERM)`, then raise `AttemptKilled`. The attempt path SHALL NOT call `refuse_new_children()`, so a child that starts after the kill still runs, as the check-in of the stage prepare phase needs.

#### Scenario: A worker child stops before the kill and a later child runs

- **WHEN** a worker thread holds a live fake child from `spawn_sandbox`, and SIGTERM arrives inside `sigterm_raises`
- **THEN** the fake records SIGTERM for that child before `AttemptKilled` reaches the caller, and a `run_subprocess` call after the kill starts a child

### Requirement: A Ctrl+C while a child starts stops its tree
The process runner SHALL hold SIGINT while it starts a child in the main thread, SHALL put the first handler back once the child is recorded or when the start raises, and SHALL send a held SIGINT again after the restore, so that the child tree stops as it does for a later Ctrl+C. The first handler SHALL be the same object after the call. A call in a worker thread, and a first handler that `signal.getsignal` gives as None, SHALL hold nothing.

#### Scenario: A Ctrl+C after a late exec
- **WHEN** `uv run pytest tests/core/test_process.py` presses Ctrl+C when the child has written its pid and the start returns 0.5 s after the exec
- **THEN** `run_subprocess` raises `KeyboardInterrupt`, the child and its grandchild stop, and the signal records start with `int` and hold `term`

#### Scenario: A Ctrl+C before the record of the child
- **WHEN** the same Ctrl+C comes and `_record_child` returns 0.5 s late
- **THEN** the same result holds

#### Scenario: The handler stays
- **WHEN** a call ends normally, or a Ctrl+C stops it, in the main thread
- **THEN** `signal.getsignal(signal.SIGINT)` is the object that it was before the call

#### Scenario: A worker thread
- **WHEN** `run_subprocess` runs in a worker thread
- **THEN** it returns the `CompletedProcess` and raises no `ValueError`

### Requirement: In-cluster OpenTofu child gets the API server variables

The child environment that `tf_child_env` builds for a root with `backend "kubernetes"` SHALL hold `KUBERNETES_SERVICE_HOST` and `KUBERNETES_SERVICE_PORT` from the environment when `KUBE_IN_CLUSTER_CONFIG` is `true` or `1`. It MUST NOT hold them for a root with no `backend "kubernetes"`, or when `KUBE_IN_CLUSTER_CONFIG` has another value. The child still gets no `KUBE_TOKEN` and no `KUBE_HOST`, and `DEFAULT_ALLOWED_ENV_VARS` does not hold the two names.

#### Scenario: In-cluster root with a Kubernetes backend

- **WHEN** the environment holds `KUBE_IN_CLUSTER_CONFIG=true`, `KUBERNETES_SERVICE_HOST=192.0.2.1`, `KUBERNETES_SERVICE_PORT=443`, `KUBE_TOKEN` and `KUBE_HOST`, and `build_subprocess_env` gets `tf_child_env` of a root with `backend "kubernetes"`
- **THEN** the child environment holds `KUBERNETES_SERVICE_HOST=192.0.2.1` and `KUBERNETES_SERVICE_PORT=443`, and holds neither `KUBE_TOKEN` nor `KUBE_HOST`

#### Scenario: Root with no Kubernetes backend

- **WHEN** the environment holds the same variables, and `build_subprocess_env` gets `tf_child_env` of a root with `backend "local"`
- **THEN** the child environment holds neither `KUBERNETES_SERVICE_HOST` nor `KUBERNETES_SERVICE_PORT`

#### Scenario: In-cluster configuration off

- **WHEN** the environment holds `KUBE_IN_CLUSTER_CONFIG=false` and the two API server variables, and `tf_child_env` runs for a root with `backend "kubernetes"`
- **THEN** the result holds neither `KUBERNETES_SERVICE_HOST` nor `KUBERNETES_SERVICE_PORT`

### Requirement: A child with a private TMPDIR gets a folder that the call removes

When `run_subprocess` gets `private_tmpdir=True`, the default process runner SHALL make a folder with the prefix `CONST_CHILD_TMPDIR_PREFIX` before it starts the child. It SHALL set `TMPDIR` of the child to that folder, on top of the caller `env`. The runner SHALL remove the folder when the call ends, also after an error. A call that the dry run only plans MUST NOT make a folder.

#### Scenario: The folder of a child goes away after a normal exit, a non-zero exit and a timeout

- **WHEN** a test installs `popen_answering` with an answer that makes a folder `kustomize-1` in the `TMPDIR` of the child
- **AND** the answer then exits 0, exits 3 or raises `TimeoutExpired`
- **AND** the test calls `run_subprocess(["kubectl", "kustomize", "app"], private_tmpdir=True)`
- **THEN** the child got a `TMPDIR` in the temporary folder of the test, with the prefix `CONST_CHILD_TMPDIR_PREFIX`
- **AND** the other keys of the caller `env` reach the child
- **AND** the folder does not exist after the call

#### Scenario: A dry run makes no folder

- **WHEN** a test turns dry-run mode on and calls `run_subprocess(["kubectl", "apply", "-k", "app"], private_tmpdir=True)`
- **THEN** the call returns a `PlannedProcessResult`
- **AND** the temporary folder of the test holds no entry with the prefix `CONST_CHILD_TMPDIR_PREFIX`

### Requirement: The stop of the recorded children removes the open private folders

`stop_children()` SHALL remove each private `TMPDIR` folder of a call that has not ended, after it stops the recorded children. It SHALL remove them also when it finds no live child. `SigtermExport` SHALL send SIGTERM again only after this stop returns. So a SIGTERM that `SigtermExport` handles SHALL remove the open folders before the process ends, also when a child outlives the stop grace.

#### Scenario: SIGTERM of a devops-cli process removes the folder of its child

- **WHEN** a test starts a fresh interpreter that calls `install_sigterm_export()`
- **AND** the interpreter calls `run_subprocess` with `private_tmpdir=True` and one line of input for a `sh` child that reads that line, writes its `TMPDIR` to a file and runs `sleep`
- **AND** the test sends SIGTERM to the interpreter once the file holds the path
- **THEN** the interpreter ends with `-SIGTERM`
- **AND** the folder was in the temporary folder of the test, and the folder does not exist

#### Scenario: A stop removes the folder of a call that has not ended

- **WHEN** a worker thread calls `run_subprocess` with `private_tmpdir=True` through `popen_answering`, with an answer that blocks until the test releases it
- **AND** the test calls `stop_children()` while the answer blocks
- **THEN** the folder does not exist when `stop_children()` returns
- **AND** the call of the worker ends after the release

### Requirement: The children that clone remote kustomize bases get a private TMPDIR

These children SHALL run with `private_tmpdir=True`: the `kubectl kustomize` build of `build_manifest_path` and `render_manifest_path`, and the children of `devops kustomize build`, `diff` and `apply`. The `kubectl apply -k` and `kubectl delete -k` calls of `deploy-stack` and `teardown-stack` SHALL run with it too. So SHALL each tool of the direct tool executor. The sandbox tool executor MUST NOT pass the option, so its tools keep the `TMPDIR` of the sandbox.

#### Scenario: A kustomize build runs with a private TMPDIR

- **WHEN** a test builds a kustomization folder through `build_manifest_path` with `process_fake`
- **THEN** the `kubectl kustomize` call has `private_tmpdir=True`

#### Scenario: The devops kustomize commands run with a private TMPDIR

- **WHEN** a test invokes `devops kustomize build`, `devops kustomize diff` and `devops kustomize apply` with `process_fake`
- **THEN** each child call has `private_tmpdir=True`

#### Scenario: The kustomization calls of the stack run with a private TMPDIR

- **WHEN** a test runs `deploy-stack` and `teardown-stack` with `process_fake`
- **THEN** each `kubectl apply -k` and `kubectl delete -k` call has `private_tmpdir=True`

#### Scenario: The direct executor gives each tool a private TMPDIR and the sandbox does not

- **WHEN** a test runs one tool through the direct tool executor and one through the sandbox tool executor with `process_fake`
- **THEN** the call of the direct executor has `private_tmpdir=True`
- **AND** the call of the sandbox executor has `private_tmpdir=False`

### Requirement: No SIGTERM handler waits on a lock of the child registry

The registries of the recorded children and of the open private folders, and the stopping flag, SHALL have no lock. Each read SHALL be one `dict.copy()`, and each write one store, `pop` or `clear`. `_private_tmpdir` SHALL remove its folder before it drops its record. So `SigtermExport` and `_raise_killed` SHALL stop the recorded children and remove the open folders also when SIGTERM comes while the main thread writes a registry.

#### Scenario: SigtermExport runs while the main thread ends a call with a private folder

- **WHEN** a test starts a fresh interpreter that calls `install_sigterm_export()`
- **AND** a worker thread of the interpreter runs a `sh` child with `private_tmpdir=True`, and the child and its grandchild in another session ignore SIGTERM
- **AND** the main thread runs a child with `private_tmpdir=True` that moves a tree of 60,000 hard links into its private folder and then writes to a FIFO
- **AND** a thread of the interpreter reads the FIFO, waits a random time below 0.3 s and sends SIGTERM to the interpreter, while the main thread ends the call and removes the folder
- **THEN** the interpreter ends with `-SIGTERM`
- **AND** the child and its grandchild have ended, and the child recorded one SIGTERM
- **AND** the temporary folder of the test holds no entry with the prefix `CONST_CHILD_TMPDIR_PREFIX`

#### Scenario: The attempt handler runs while the main thread ends a call with a private folder

- **WHEN** the same interpreter makes the main-thread call inside `sigterm_raises()` in place of `install_sigterm_export()`, and exits with the `exit_status` of the `AttemptKilled` that it catches
- **THEN** the interpreter exits with 143
- **AND** the child and its grandchild have ended, and the child recorded one SIGTERM
- **AND** the temporary folder of the test holds no entry with the prefix `CONST_CHILD_TMPDIR_PREFIX`

### Requirement: The stop of SigtermExport holds SIGINT

The stop of `SigtermExport` SHALL hold SIGINT from its start until it has sent SIGTERM again. So a Ctrl+C during the stop cuts off no step: the SIGKILL, the removal of the folders, the wait for the export, `SIG_DFL` and the reset of the guard. The handler SHALL send a held SIGINT again only when the process lives on after its SIGTERM.

#### Scenario: A Ctrl+C during the stop of a child that ignores SIGTERM

- **WHEN** a fresh interpreter with the handler runs a child that ignores SIGTERM, and the test sends SIGTERM and then SIGINT during the stop
- **THEN** the interpreter ends by SIGTERM after the stop sent SIGKILL to the child and its grandchild, and no private folder stays

#### Scenario: A Ctrl+C during the wait for the export

- **WHEN** a test holds the metrics export of the OTLP fake, calls `SigtermExport(previous=signal.SIG_DFL)` with the recorder, and sends SIGINT during the wait
- **THEN** the handler raises nothing, the recorder gets `SIG_DFL`, SIGTERM and then SIGINT, and a second call of the handler runs the stop again

### Requirement: Private tmpdir cleanup removes all remaining folders when one fails
`_remove_private_tmpdirs` SHALL attempt `cleanup()` on every recorded private `TMPDIR` folder even if one folder raises `OSError`, and SHALL re-raise the first `OSError` after attempting all folders.

#### Scenario: First folder raises ENOTEMPTY while second folder still cleans up
- **WHEN** two private `TMPDIR` folders are recorded and the first raises `OSError(ENOTEMPTY)` during `_remove_private_tmpdirs`
- **THEN** the second folder is removed from disk and `_remove_private_tmpdirs` raises the `OSError`

### Requirement: A private TMPDIR is removed after its processes end
Before `run_subprocess` or the stop of the recorded children removes a private `TMPDIR`, it SHALL
send SIGKILL to each process that has that folder as its `TMPDIR` and that the user can read. It
SHALL send no signal to another process.

#### Scenario: A child leaves a process that writes
- **WHEN** a child with `private_tmpdir=True` ends and leaves a process that writes to its `TMPDIR`
- **THEN** the process stops, no folder stays and the call gives the exit code of the child

### Requirement: A git child kept to local repositories gets no token
The process runner SHALL give a git child whose caller sets `GIT_ALLOW_PROTOCOL=file` and `GIT_SSH_COMMAND=false` no `GH_TOKEN` and no `GITHUB_TOKEN`, and SHALL start no token lookup for it.

#### Scenario: A local rev-parse
- **WHEN** the process runner starts `git -C clone rev-parse --verify HEAD` with `GIT_ALLOW_PROTOCOL=file` and `GIT_SSH_COMMAND=false` from the caller, and with `GH_TOKEN` and `GITHUB_TOKEN` in the environment of the process
- **THEN** the child gets no `GH_TOKEN` and no `GITHUB_TOKEN`, and no `gh auth token` starts

### Requirement: The listing of a git clone starts no token lookup
`list_repo_files` SHALL keep its `git ls-files` child to local repositories with `GIT_ALLOW_PROTOCOL=file` and `GIT_SSH_COMMAND=false`, so the listing of a git clone or of its subfolder starts no `gh auth token`.

#### Scenario: A clone and its subfolder with no token
- **WHEN** no GitHub token is in the environment, and `list_repo_files` lists a full clone and then its subfolder `sub`, each with a tracked file, a new file and a file that a `.gitignore` names
- **THEN** each listing gives the tracked and the new files and no ignored file, and the only children are two `git ls-files`

### Requirement: A SIGTERM while a child starts stops its tree
The process runner SHALL hold SIGTERM and SIGINT in the main thread from before the start of a child until it has the record of the child, for `run`, `spawn_sandbox` and `spawn_attached`. It SHALL then put the first handlers back and send each held signal again, one time and SIGTERM last, also when the start or a handler raises. So the handler stops this child as it stops each recorded child. A signal that the process ignores (`SIG_IGN`) SHALL stay ignored.

#### Scenario: A SIGTERM after the exec or before the record
- **WHEN** a fresh interpreter runs a child that ignores SIGTERM, with `install_sigterm_export()` or inside `sigterm_raises()`, and gets SIGTERM after the exec and before the start returns, or before `_record_child` runs
- **THEN** the interpreter ends with `-SIGTERM` or with 143, the child recorded one SIGTERM, and the child and its grandchild have ended

#### Scenario: A SIGTERM in a start that fails
- **WHEN** a SIGTERM or a SIGINT comes while `subprocess.Popen` starts a program that does not exist
- **THEN** the first handler of that signal runs, and it is in place after the call

#### Scenario: The handler stays
- **WHEN** a call ends normally in the main thread
- **THEN** `signal.getsignal(signal.SIGTERM)` is the object that it was before the call

#### Scenario: Both signals during one start
- **WHEN** SIGTERM and SIGINT come during one start, in each order, the start fails, and both first handlers raise
- **THEN** both handlers ran one time, the exception of the SIGTERM handler goes to the caller, and both first handlers are in place

#### Scenario: A signal while the first handlers go back
- **WHEN** a SIGINT or a SIGTERM comes just before the first handler of SIGTERM is back, and the first handler raises
- **THEN** both first handlers are in place after the call

### Requirement: An isolated child gets the proxy address without a credential
An isolated child SHALL get `HTTPS_PROXY` and `NO_PROXY` of the environment. A proxy URL that holds user information SHALL NOT reach the child. The shell of a phase agent SHALL get the same two variables, and SHALL NOT get `DEVOPS_CLI_EGRESS_PROXY_URL`.

#### Scenario: A proxy address
- **WHEN** the environment holds `HTTPS_PROXY=http://proxy.example.com:3128` and devops-cli starts a child
- **THEN** the child gets the variable

#### Scenario: A proxy address with a password
- **WHEN** the environment holds `HTTPS_PROXY` with a user name and a password in the URL
- **THEN** the child gets no `HTTPS_PROXY`
