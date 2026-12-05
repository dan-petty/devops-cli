## REMOVED Requirements

### Requirement: Collected tests choose the workers
**Reason**: The worker choice of `devops ci test` belongs to a command that is deleted (#8042).
**Migration**: Run `uv run pytest -n <workers>`; `addopts` of pyproject.toml sets the default.

### Requirement: Small selections stay serial
**Reason**: The worker choice of `devops ci test` belongs to a command that is deleted (#8042).
**Migration**: Run `uv run pytest -n <workers>`; `addopts` of pyproject.toml sets the default.

### Requirement: Keyword filter changes the count
**Reason**: The worker choice of `devops ci test` belongs to a command that is deleted (#8042).
**Migration**: Run `uv run pytest -n <workers>`; `addopts` of pyproject.toml sets the default.

### Requirement: Collection uses the run selection
**Reason**: The worker choice of `devops ci test` belongs to a command that is deleted (#8042).
**Migration**: Run `uv run pytest -n <workers>`; `addopts` of pyproject.toml sets the default.

### Requirement: Collection failure falls back
**Reason**: The worker choice of `devops ci test` belongs to a command that is deleted (#8042).
**Migration**: Run `uv run pytest -n <workers>`; `addopts` of pyproject.toml sets the default.

### Requirement: Explicit workers win
**Reason**: The worker choice of `devops ci test` belongs to a command that is deleted (#8042).
**Migration**: Run `uv run pytest -n <workers>`; `addopts` of pyproject.toml sets the default.

### Requirement: Full suite keeps addopts
**Reason**: The worker choice of `devops ci test` belongs to a command that is deleted (#8042).
**Migration**: Run `uv run pytest -n <workers>`; `addopts` of pyproject.toml sets the default.

### Requirement: Collection only when its count can change the workers
**Reason**: The worker choice of `devops ci test` belongs to a command that is deleted (#8042).
**Migration**: Run `uv run pytest -n <workers>`; `addopts` of pyproject.toml sets the default.

### Requirement: Repeat runs take the workers of a narrowed run
**Reason**: The worker choice of `devops ci test` belongs to a command that is deleted (#8042).
**Migration**: Run `uv run pytest -n <workers>`; `addopts` of pyproject.toml sets the default.

### Requirement: Single-module narrowed run is serial
**Reason**: The worker choice of `devops ci test` belongs to a command that is deleted (#8042).
**Migration**: Run `uv run pytest -n <workers>`; `addopts` of pyproject.toml sets the default.

### Requirement: Multi-module narrowed run keeps the count rule
**Reason**: The worker choice of `devops ci test` belongs to a command that is deleted (#8042).
**Migration**: Run `uv run pytest -n <workers>`; `addopts` of pyproject.toml sets the default.

### Requirement: Help text states the single-module rule
**Reason**: The worker choice of `devops ci test` belongs to a command that is deleted (#8042).
**Migration**: Run `uv run pytest -n <workers>`; `addopts` of pyproject.toml sets the default.
