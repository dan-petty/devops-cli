# Tasks

## 1. Behavior

- [x] 1.1 Delete the three kubectl entries and the empty `vulnerabilities:` section
  - Verification: `$ git grep -n -E 'CVE-2026-56851|CVE-2026-78669|CVE-2026-78661' -- .trivyignore.yaml`

## 2. Documents

- [x] 2.1 Check that no document names the deleted entries
  - Verification: `$ uv run devops docs check`
