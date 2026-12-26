---
applies_to:
  - "tool:bandit"
sources:
  - "https://bandit.readthedocs.io/"
  - "https://github.com/PyCQA/bandit"
reviewed: "2026-10-15"
tags:
  - "bandit"
  - "security"
  - "python"
---

# Knowledge Base: Bandit (Python AST Static Security Analysis)

## 1. Overview & Purpose

Bandit is an open-source static code analysis tool designed to find common security issues in Python code. It processes Python source files, builds Abstract Syntax Trees (AST), and evaluates plugins against AST nodes to identify vulnerabilities such as hardcoded passwords, SQL injections, insecure cryptographic algorithms, unsafe shell executions, and unsafe deserialization. In `devops-cli`, Ruff's `S` rules replaced the `bandit-src` and `bandit-tests` hooks (#11113), while `devops scan report` still runs Bandit with `.bandit`.

---

## 2. Usage Information & Architecture

- **AST Analysis Engine**: Parses Python code directly without executing it, avoiding arbitrary code execution risks during scanning.
- **CWE Mapping**: Categorizes findings by Common Weakness Enumeration (CWE) and severity (Low, Medium, High) / confidence (Low, Medium, High).
- **On-Demand Security Scan**: `devops scan report` runs Bandit with `.bandit` and honors `# nosec` markers; commit-time and CI checks use Ruff's `S` rules.
- **Implementation**: Programmatically integrated in `src/devops_cli/security/bandit.py`.

---

## 3. Common & Advanced Commands

### DevOps CLI Bandit Commands
```bash
# Run Ruff S security rules (replaced the Bandit hooks)
uv run ruff check --config pyproject.toml .

# Run scanner report against target directory
devops scan report src/
```

### Standard & Advanced `bandit` Commands
```bash
# Scan entire Python source package recursively
bandit -r src/

# Scan with custom severity threshold (Medium and High only)
bandit -r src/ -ll

# Scan with custom confidence threshold (High confidence only)
bandit -r src/ -iii

# Exclude test directories or specific rules
bandit -r src/ -x tests/ --skip B608

# Generate structured JSON report
bandit -r src/ -f json -o bandit-report.json
```

### Key Bandit Test Identifiers

| Rule ID | Name | Description |
| :--- | :--- | :--- |
| **B105-B107** | Hardcoded Passwords | Detects hardcoded password strings or tokens. |
| **B301** | `pickle` | Detects deserialization with `pickle` or a module that wraps it, such as `dill` and `shelve`. |
| **B302** | `marshal` | Detects deserialization with `marshal`. |
| **B303** | Weak hash | Detects usage of MD2, MD4, MD5 or SHA1. |
| **B324** | Insecure Hashlib | Flagging hashlib usage without `usedforsecurity=False`. |
| **B602** | Shell Injection | Detects `subprocess.Popen` or `subprocess.run` with `shell=True`. |
| **B608** | Hardcoded SQL Expressions | Detects SQL query strings constructed with formatting. |

---

## 4. Best Practice Guidance

1. **Never Use `shell=True`**: Always pass command arguments as explicit lists (e.g. `["kubectl", "get", "pods"]`) to prevent shell injection vulnerabilities.
2. **Explicit Hash Flags**: When computing non-cryptographic hashes (e.g. cache keys), pass `usedforsecurity=False` to prevent Bandit alerts.
3. **Use `# nosec` with Justification**: If a false positive must be suppressed, annotate the specific line with `# nosec <RULE_ID>` and a clear design justification comment.
4. **Scan Pre-Commit**: Integrate Bandit into pre-commit hooks so developers receive immediate security feedback before pushing commits.

---

## 5. Security Recommendations & Zero-Trust Policies

- **Zero Tolerance for High Severity**: CI builds must fail immediately if Bandit discovers high-severity security issues.
- **Keyring Token Management**: Never store API tokens as module-level constants in Python files; always resolve them dynamically via `keyring` or environment variables.

---

## 6. General Standards & Reference Guidelines

- **Configuration File**: `devops scan report` on the repository root and `bandit -r --ini .bandit` take the targets and the skipped rules from `[bandit]` in `.bandit`. `bandit -r src/` does not read that file.
- **Python Compatibility**: Bandit reads a file with the `ast` module of the Python that runs it. Run it with the version that `requires-python` in `pyproject.toml` names, because it skips a file with syntax that it cannot parse.

---

## 7. Official References & Published Artifacts

- **Project Homepage**: [bandit.readthedocs.io](https://bandit.readthedocs.io/)
- **Public Git Repository**: [github.com/PyCQA/bandit](https://github.com/PyCQA/bandit)
- **Official PyPI Package**: [pypi.org/project/bandit](https://pypi.org/project/bandit/)
- **DevOps CLI Bandit Scanner**: [src/devops_cli/security/bandit.py](../../../../security/bandit.py)
