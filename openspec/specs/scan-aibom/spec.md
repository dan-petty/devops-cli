# scan-aibom Specification

## Purpose

What the AI bill of materials of `devops scan aibom` states about each model that it finds, and that it states no fact that no scanned file gives.

## Requirements

### Requirement: A model component states no invented version
`devops scan aibom` SHALL write no `version` key and no version part of the package URL for a model whose version no parsed file states. The scan parses `config.json` and `Modelfile`, and neither states the version of the model. The metadata of the document SHALL hold the version of the tool.

#### Scenario: Two models with no stated version
- **WHEN** `generate_aibom` runs with `project_version="0.2.7"` on a folder with a model that has a `config.json` and a model that has a `Modelfile` with `FROM mistral:7b`
- **THEN** no component has a `version` key, the package URLs are `pkg:ai/Qwen/qwen-coder` and `pkg:ai/local/mistral:7b`, and the version of the tool in the metadata is `0.2.7`
