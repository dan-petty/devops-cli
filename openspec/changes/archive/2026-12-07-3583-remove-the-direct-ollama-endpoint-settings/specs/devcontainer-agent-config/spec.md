# Spec Delta

## ADDED Requirements

### Requirement: The scaffolded devcontainer sets no Ollama cluster endpoint
`devops devcontainer init` SHALL write the extension `Ollama.ollama` in `customizations.vscode` and in `customizations.antigravity` of `.devcontainer/devcontainer.json`, and SHALL write neither `ollama.endpoint` nor `ollama.model` in either block.

#### Scenario: The template holds no Ollama endpoint
- **WHEN** a person runs `! grep -nE '"ollama\.(endpoint|model)"' src/devops_cli/templates/devcontainer.json.j2` in the repository root
- **THEN** the command exits 0 and prints no matching line
- **AND** `grep -c '"Ollama.ollama"' src/devops_cli/templates/devcontainer.json.j2` prints `2`

#### Scenario: The scaffolded manifest holds the extension and no endpoint
- **WHEN** a person runs `uv run devops devcontainer init <dir> --name demo` for an empty directory
- **THEN** `.devcontainer/devcontainer.json` of that directory holds `Ollama.ollama` in `customizations.vscode` and in `customizations.antigravity`
- **AND** neither block holds `ollama.endpoint` or `ollama.model`
