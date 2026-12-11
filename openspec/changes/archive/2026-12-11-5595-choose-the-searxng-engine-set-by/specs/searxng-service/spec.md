# Spec Delta

## MODIFIED Requirements

### Requirement: The settings keep only keyless engines
The settings SHALL keep, with `use_default_settings` and `engines.keep_only`, the engines `startpage`, `wikipedia`, `github`, `arxiv`, `mdn` and `docker hub`, and no other. They SHALL keep none of `brave`, `braveapi`, `google`, `bing`, `duckduckgo`, `mojeek`, `qwant`, `stackoverflow`, `askubuntu` and `superuser`. The upstream sites refuse the cluster egress address at any query rate (#6753), so `startpage` answers `general` in place of `duckduckgo`.

#### Scenario: A suspended engine is kept
- **WHEN** a person runs `uv run devops k8s searxng-check`
- **THEN** no reply holds a hit of an engine that must stay off, no `unresponsive_engines` list names one, and the command exits 0

#### Scenario: The settings render with the six kept engines
- **WHEN** a person runs `uv run devops k8s searxng-check` after the rollout of the settings of the service in dan-petty/homelab, which the `searxng-settings` ConfigMap generator merges with `behavior: merge`
- **THEN** each of the rows `json-general`, `json-it` and `json-science` holds at least one hit, and the command exits 0

#### Scenario: The general category holds a hit
- **WHEN** a person runs `uv run devops k8s searxng-check` on the cluster after the rollout of the settings of the service
- **THEN** the row of the general category holds at least one hit from `startpage`, and the command exits 0
