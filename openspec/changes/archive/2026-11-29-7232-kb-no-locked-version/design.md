# Design

## Decisions
- Accept bare `pkg:<eco>/<name>`, `tool:<name>`, and `k8s` alongside existing version-specifier syntax (`@>=2.0`, `@1.*`, `python>=3.14`).
- In `_match_package_spec`, verify that a bare `pkg:` entry still exists in `locked_packages`, CycloneDX inventory, or `uv.lock`, reporting `not found in locked inventory` when missing while matching across any locked version.
- Preserve `_version_matches_pattern` for entries declaring a version range or floor/ceiling.
- Replace `@<minor>.*` pins in all bundled knowledge base manuals with version-free names so minor bumps no longer touch `src/devops_cli/ai/knowledge_base/`.

## Rejected alternatives
- Wildcard `@*`: still retains version syntax in every manual instead of keeping versions only in package manifests.
- Drop drift checks completely: loses detection of missing packages and version floors.
