## ADDED Requirements

### Requirement: The Service image runs copier from hashed requirements
The Service and MCP server images SHALL hold the program `copier` on `PATH`, in a venv of its own on the Python of the image, which `uv pip sync --require-hashes` installs from `python/copier.txt`. The project SHALL NOT declare copier as a dependency. The image SHALL hold no uv and no pip.

#### Scenario: The smoke stage of the Service image runs copier
- **WHEN** `docker build -f smoke.Dockerfile --target service-smoke .` runs on the Service image of the pull request
- **THEN** `copier --version` exits 0, `command -v uv` finds no program, and the stage builds
