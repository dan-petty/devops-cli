# Tasks

## 1. Remove the settings from the workspace manifest

Kind: other. Reads: `.devcontainer/devcontainer.json`. Changes: `.devcontainer/devcontainer.json`.

- [x] 1.1 Delete the lines `"ollama.endpoint": "http://ollama-48gib.ollama.svc.cluster.local:11434"` and `"ollama.model": "qwen3.8:27b"` at `.devcontainer/devcontainer.json:69-70` and `:126-127`, so that `"rust-analyzer.check.command"` stays the last entry of the blocks `customizations.vscode` and `customizations.antigravity`, and keep the extension `Ollama.ollama` at `:25` and `:82`
  - Verification: `$ ! grep -nE '"ollama\.(endpoint|model)"' .devcontainer/devcontainer.json`
- [x] 1.2 Parse the manifest after the deletion, and check that each block keeps the extension: `grep -c '"Ollama.ollama"' .devcontainer/devcontainer.json` prints 2
  - Verification: `$ jq empty .devcontainer/devcontainer.json`
- [x] 1.3 Validate the manifest with the validator of the repository, which prints `Base:` with the published image and `Features: 0 configured`
  - Verification: `$ uv run devops devcontainer validate`

## 2. Remove the settings from the template

Kind: other. Reads: `src/devops_cli/templates/devcontainer.json.j2`, `src/devops_cli/commands/devcontainer.py`. Changes: `src/devops_cli/templates/devcontainer.json.j2`.

- [x] 2.1 Delete the same two settings at `src/devops_cli/templates/devcontainer.json.j2:134-135` and `:191-192`, keep the extension `Ollama.ollama` at `:90` and `:147`, and keep the forwarded port 11434 of the `minikube` block at `:42-49`
  - Verification: `$ ! grep -nE '"ollama\.(endpoint|model)"' src/devops_cli/templates/devcontainer.json.j2`
- [x] 2.2 Scaffold a devcontainer in a temporary directory with `uv run devops devcontainer init <dir> --name demo`, check that its `.devcontainer/devcontainer.json` holds neither setting and that `grep -c '"Ollama.ollama"' <dir>/.devcontainer/devcontainer.json` prints 2, and delete the directory after the check
  - Verification: `$ D=$(mktemp -d); uv run devops devcontainer init "$D" --name demo >/dev/null 2>&1; ! grep -nE '"ollama\.(endpoint|model)"' "$D/.devcontainer/devcontainer.json"; rm -rf "$D"`

## 3. Run the checks of the issue

Kind: other. Reads: `tests/commands/test_devcontainer.py`, `tests/core/test_template_rendering.py`. Changes: none.

- [x] 3.1 Run the grep of #3583 over both files, which exits 0 and prints no line
  - Verification: `$ ! grep -nE '"ollama\.(endpoint|model)"' .devcontainer/devcontainer.json src/devops_cli/templates/devcontainer.json.j2`
- [x] 3.2 Run the two test files of #3583. No test reads the two files, so they pass with no edit
  - Verification: `$ uv run pytest tests/commands/test_devcontainer.py tests/core/test_template_rendering.py -q`

## 4. Run the gate of the repository

Kind: other. Reads: `.pre-commit-config.yaml`, `Makefile`. Changes: none.

- [x] 4.1 Run every hook of the repository, which includes `devcontainer-validate`, `openspec-validate` and `docs-check`
  - Verification: `$ unset VIRTUAL_ENV && make lint`
- [x] 4.2 Run the test suite with the coverage floor of the repository
  - Verification: `$ unset VIRTUAL_ENV && make test`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 3583-remove-the-direct-ollama-endpoint-settings` as the last commit of the pull request.
- dan-petty/homelab#268: the NetworkPolicy and the ingress `ollama-ingress` admit only the gateway `llm-gateway` to the Ollama pods. That change holds the cluster side of this item.
- Pending an agent: run `! grep -nE '"ollama\.(endpoint|model)"' .devcontainer/devcontainer.json src/devops_cli/templates/devcontainer.json.j2` on `origin/main` after the merge, and post one comment on #3583 that reports exit status 0 and no matching line.
- Pending a person: merge the pull request of this change, which SECURITY.md ("Agent Steps", "Stays with a person") leaves to a person.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
