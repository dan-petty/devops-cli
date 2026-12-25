# Proposal: #11384

## Why

`devops scan aibom` gave each model the version `1.0.0`. `extract_aibom_components` wrote that constant in the field `version` and in the package URL (`pkg:ai/<publisher>/<name>@1.0.0`), and `AIBOMComponent` had the default version `latest`. No file states these versions, so the bill of materials held an invented fact, and a tool that compares package URLs matched a version that does not exist (#11384).

## What Changes

- A component of the AI bill of materials has no `version` key, and its package URL has no `@` part.
- `AIBOMComponent` has no field `version`. The scan parses `config.json` and `Modelfile`, and neither states the version of the model, so the code has no version path.
- The version of the tool and of the project in the metadata of the report does not change.

The change fits one pull request.

## Capabilities

### New Capabilities

- `scan-aibom`: what the AI bill of materials states about a model, and that it states no version that no file gives.

### Modified Capabilities

None.

## Impact

- Code: `src/devops_cli/security/aibom.py`. `src/devops_cli/commands/scan.py` prints the document and reads no version, so it does not change.
- Tests: `tests/security/test_aibom.py` and its snapshot.
- Documents: none. No option and no help text changes.

## Feasibility

The premise holds. On `origin/main` at `e3fa57555`, `git grep -n '1\.0\.0\|"latest"' src/devops_cli/security/aibom.py` prints 3 lines: the default (`:65`), the constant of the field (`:306`) and the constant of the package URL (`:308`).

- The CycloneDX 1.5 schema (`schema/bom-1.5.schema.json` of `CycloneDX/specification`) requires only `type` and `name` of a component.
- `packageurl-python` 0.17.6, which the lock file holds, reads `pkg:ai/Qwen/qwen-coder` as a valid package URL.
- `_parse_model_config` reads `hidden_size`, `num_hidden_layers`, `license` and `_name_or_path` of `config.json`. A Hugging Face `config.json` has `transformers_version`, the version of the library and not of the model.
- `_parse_modelfile_params` reads the `FROM` line of a `Modelfile`. The tag of `FROM mistral:7b` names a variant, here the size, and the name of the component keeps it.
- The scan computes a digest of `model_card.json` and parses no field of it.

## Existing Tool Considered

The alternatives check of 2026-12-24 in the issue body records the verdict `none`: the tools that make an AI bill of materials do not change the output of this command. The change deletes the invented version, at about 10,000 tokens and 30 minutes. It adds no code.
