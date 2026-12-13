## MODIFIED Requirements

### Requirement: The settings keep only keyless engines
The settings SHALL keep, with `use_default_settings` and `engines.keep_only`, the engines `duckduckgo`, `yahoo`, `wikipedia`, `github`, `arxiv`, `mdn` and `docker hub`, and no other, and SHALL turn `yahoo` on with `disabled: false`. They SHALL keep none of `startpage`, `brave`, `braveapi`, `google`, `bing`, `mojeek`, `qwant`, `stackoverflow`, `askubuntu` and `superuser`. `docs/CLUSTER.md` gives the reason of each engine (#6753, dan-petty/homelab#1414).

#### Scenario: A suspended engine is kept
- **WHEN** a person runs `uv run devops k8s searxng-check`
- **THEN** no reply holds a hit of an engine that must stay off, no `unresponsive_engines` list names one, and the command exits 0

#### Scenario: The settings render with the seven kept engines
- **WHEN** a person runs `uv run devops k8s searxng-check` after the rollout of the settings of the service in dan-petty/homelab, which the `searxng-settings` ConfigMap generator merges with `behavior: merge`
- **THEN** each of the rows `json-general`, `json-it` and `json-science` holds at least one hit, and the command exits 0

#### Scenario: The general category holds a web hit
- **WHEN** a person runs `uv run devops k8s searxng-check` on the cluster after the rollout of the settings of the service
- **THEN** the row of the general category holds at least one hit from `duckduckgo` or `yahoo`, and the command exits 0
