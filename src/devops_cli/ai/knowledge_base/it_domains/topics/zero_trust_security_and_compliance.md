---
applies_to:
  - "python>=3.14"
sources:
  - "https://trivy.dev/"
  - "https://github.com/PyCQA/bandit"
reviewed: "2026-10-15"
tags:
  - "security"
  - "compliance"
  - "zero-trust"
---

# Knowledge Base Topic: Zero-Trust Security & Workstation Compliance

## 1. Overview & Domain Architecture

Zero-Trust Security operates on the principle of "never trust, always verify." In modern developer workstations, agentic developer tooling, and automated CI pipelines, zero-trust requires strict credential isolation, defense-in-depth vulnerability scanning, safe subprocess execution, cryptographic commit verification, and proactive egress protection.

```mermaid
flowchart TD
    A[Workstation / DevContainer] --> B[OS Keyring Secret Isolation]
    A --> C[SSH Key Hardening & Commit Signing]
    A --> D[AST Code Analysis: Bandit]
    A --> E[Dependency CVEs: uv audit, npm audit]
    A --> F[Container & Filesystem CVEs: Trivy]
    A --> G[SSRF Egress Validation & Subprocess Bounds]
```

---

## 2. Key Concepts & Theoretical Foundations

- **Credential Isolation with OS Keyring**: Eliminating plaintext API tokens, SSH passphrases, and passwords from Git repositories, `.env` files, and log streams by delegating secret storage to OS Keyring / DBus SecretService.
- **Egress Safety & SSRF Mitigation**: Enforcing destination endpoint validation before dispatching outbound HTTP requests from CLI tools or AI agents.
- **Defensive Subprocess Execution**: Preventing shell injection vulnerabilities by strictly executing subprocesses with explicit argument lists (`["kubectl", "get", "pods"]`) and bounded timeouts rather than `shell=True`.
- **Cryptographic Commit Verification**: Ensuring all Git commits and release tags are cryptographically signed using Ed25519 SSH keys registered in GitHub.

---

## 3. Operational Patterns & Workflows in DevOps CLI

### Keyring Secret Management
`devops config set <key> <val>` routes secrets to OS Keyring under the `devops-cli` service namespace, with automatic masking in all CLI outputs and REST configuration endpoints (`/api/v1/config`).

### Multi-Scanner Security Suite
- `devops ssh audit`: Audits `~/.ssh/` key permissions, RSA bit lengths, and Ed25519 adoption.
- `devops scan trivy <image> --type image`: Scans container images with Trivy for CVEs.
- `bandit -r src/`: Analyzes Python AST nodes for common security antipatterns.
- `uv audit`: Verifies third-party Python dependencies against known CVE databases.
- `npm audit`: Verifies the packages in the lockfile of a Node tool against npm's advisory database.

### Common Commands
```bash
# GitHub access is gh's own login, kept in the system keyring by gh
gh auth login

# Audit workstation SSH key permissions and configurations
devops ssh audit

# Run full workstation security scan
devops scan report src/

# Run Python package dependency vulnerability audit
uv audit
```

---

## 4. Best Practice Guidance

1. **Zero Plaintext Secrets & OS Keyring Exclusivity**: Never commit tokens, passwords, or credentials to configuration files, `.env` files, or test fixtures. Always use encrypted OS Keyring backends (`keyring>=25`); never use unencrypted plaintext fallbacks (such as `keyrings.alt`).
2. **Zero Information Leakage from Private/Gitignored Files**: AI assistants and tooling must never leak, extract, or transcribe data from hidden files (`.env*`, `.ssh/`, `.data/`), private configs, or `.gitignored` paths into documentation, review findings, or code.
3. **Repository Path Boundary Containment**: Enforce strict filesystem boundary validation (`resolved_path.is_relative_to(repo_root)`) on all file writing and reading helpers to mitigate path traversal (CWE-22) vulnerabilities.
4. **Use Ed25519 Keys**: Use modern Ed25519 keys for SSH authentication and Git commit signing (`devops ssh generate`).
5. **Automate Pre-Commit Scanning**: Enforce security linting (`bandit`, `actionlint`) in pre-commit hooks to catch security issues before remote push.
6. **Explicit Post-Write Permission Enforcement (`chmod`)**: When generating, updating, or rewriting private cryptographic keys or sensitive certificates, always execute explicit `os.chmod(file_path, mode)` (e.g. `0600` for private keys) immediately after writing. Standard file creation flags (e.g. `os.open` with `O_CREAT|O_TRUNC`) only apply permission modes upon initial file creation; if the target file already exists, kernel semantics retain pre-existing permissions, creating permission bypass risks (CWE-284).
7. **Directory Containment & Path Traversal Prevention**: Enforce strict path validation (`validate_safe_directory_path`) on all user-supplied output directories to prevent relative path traversal (`..`) from writing keys or certificates to unintended system locations (CWE-22).
8. **Mask Output Logs**: Ensure string representations (`__repr__`) and telemetry exporters mask sensitive variables matching `*token*`, `*key*`, `*secret*`.

---

## 5. Security Recommendations & Zero-Trust Governance

- **Zero Information Leakage**: Prevent extraction of sensitive local environment context, private files, or dotfolders into generated artifacts.
- **Memory Lifetime**: Keep decrypted secrets in memory only for the minimal duration required to execute authenticated API calls.
- **Least Privilege Access**: Request minimal required scopes on GitHub Personal Access Tokens and cloud IAM roles.
- **Subprocess Argument Lists**: Never pass formatted strings to shell interpreters; pass tokenized argument arrays.

---

## 6. General Standards & Engineering Guidelines

- **File Permissions**: `0600` for private keys / config secrets (enforced via explicit `chmod`), `0644` for public keys / certificates, `0700` for `~/.ssh` and TLS storage directories.
- **Compliance Frameworks**: CIS Benchmarks, OWASP Top 10, NIST SP 800-53, CWE-284, CWE-22.

---

## 7. Official References & Published Artifacts

- **DevOps CLI Security Module**: [src/devops_cli/security/](../../../../security)
- **SSH Audit Subsystem**: [src/devops_cli/commands/ssh.py](../../../../commands/ssh.py)
- **Aqua Security Trivy**: [github.com/aquasecurity/trivy](https://github.com/aquasecurity/trivy)
- **PyCQA Bandit**: [github.com/PyCQA/bandit](https://github.com/PyCQA/bandit)
- **Python Keyring Library**: [github.com/jaraco/keyring](https://github.com/jaraco/keyring)
