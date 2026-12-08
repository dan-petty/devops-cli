# Spec Delta

## ADDED Requirements

### Requirement: The workspace devcontainer sets no Ollama cluster endpoint
`.devcontainer/devcontainer.json` SHALL hold the extension `Ollama.ollama` in `customizations.vscode` and in `customizations.antigravity`, and SHALL hold neither `ollama.endpoint` nor `ollama.model`.

#### Scenario: The workspace manifest holds no Ollama endpoint
- **WHEN** a person runs `! grep -nE '"ollama\.(endpoint|model)"' .devcontainer/devcontainer.json` in the repository root
- **THEN** the command exits 0 and prints no matching line
- **AND** `jq empty .devcontainer/devcontainer.json` exits 0
- **AND** `grep -c '"Ollama.ollama"' .devcontainer/devcontainer.json` prints `2`
