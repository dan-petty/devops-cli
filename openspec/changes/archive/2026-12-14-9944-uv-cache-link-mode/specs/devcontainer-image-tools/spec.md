# devcontainer-image-tools Specification

## ADDED Requirements

### Requirement: The image copies uv packages
The devcontainer image SHALL set `UV_LINK_MODE=copy` in its environment. A child repository has its uv cache on another mount than its checkout, and with this mode it installs packages with no `Failed to hardlink` warning. A workspace that keeps its uv cache on the mount of its checkouts SHALL set its own `UV_LINK_MODE` in `containerEnv`.

#### Scenario: The image sets the copy mode
- **WHEN** a person runs `printenv UV_LINK_MODE` in a container of the image with no `UV_LINK_MODE` in `containerEnv`
- **THEN** it prints `copy`
