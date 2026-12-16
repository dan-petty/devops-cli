# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
# check=error=true
# The checks of the images of ./Dockerfile that a RUN step can make (#7202). Each stage starts FROM
# the image under test: by default the local tag that the example below gives it, and in a release
# the pushed digest, which a build argument gives. So both test with the same text, and a failed
# check fails the build. For example, for the Service image:
#
#   docker build --target service -t devops-cli-service:local .
#   docker build -f smoke.Dockerfile --target service-smoke .
#
# A RUN step runs as the user and with the environment of the image. It does not run the
# entrypoint, a read-only root file system or dropped capabilities, and it cannot read the size of
# the image. The `docker run` steps of ci.yml and release-image.yml make those checks. No stage of
# this file is published.
ARG SERVICE_IMAGE=devops-cli-service:local
ARG MCP_SERVER_IMAGE=devops-cli-mcp-server:local
ARG RUNNER_IMAGE=devops-cli-runner:local

# Every program of the image in RUNNER_TOOLS (src/devops_cli/roadmap/runner_tools.py) answers its
# version command, and the image has no compiler.
FROM ${RUNNER_IMAGE} AS runner-smoke
RUN <<SMOKE
set -eu
test "$(id -u)" = 1000
python -m devops_cli.roadmap.runner_tools
# The driver of the browser client starts: it is a Node runtime that needs a system library (#8050).
python -c 'from playwright.sync_api import sync_playwright; sync_playwright().start().stop()'
if command -v gcc; then exit 1; fi
SMOKE

# A Job can set up a checkout whose `requires-python` excludes the Python of the image venv: uv
# takes an interpreter that the image holds, for the sync and for `uv run --frozen` (#7924). The
# project has no dependency.
RUN --network=none <<SMOKE
set -eu
mkdir /tmp/probe
printf '[project]\nname = "probe"\nversion = "0"\nrequires-python = "==3.15.*"\n[dependency-groups]\ndev = []\n' > /tmp/probe/pyproject.toml
uv --directory /tmp/probe lock --offline
uv --directory /tmp/probe sync --locked --offline
uv --directory /tmp/probe run --frozen --offline python -c 'import sys; assert sys.version_info[:2] == (3, 15), sys.version'
SMOKE

# A runner Job runs as UID 10001 (k8s/devops/cronjob-runner.yaml), and OpenSSH refuses a UID with
# no passwd entry, so no playbook of `infra-plan` or `infra-apply` can reach a host (#10277).
# The check runs `ssh -G`, which reads its configuration and opens no connection.
USER 10001:10001
# hadolint ignore=DL3001
RUN <<SMOKE
set -eu
python -c 'import pwd; assert pwd.getpwuid(10001).pw_dir == "/home/devops"'
ssh -G localhost > /dev/null
SMOKE

FROM ${MCP_SERVER_IMAGE} AS mcp-server-smoke
RUN <<SMOKE
set -eu
test "$(id -u)" = 1000
kubectl version --client
helm version
# The driver of the browser client starts: it is a Node runtime that needs a system library (#8050).
python -c 'from playwright.sync_api import sync_playwright; sync_playwright().start().stop()'
SMOKE

# The Service image has the programs of its jobs, and no build or test tool.
FROM ${SERVICE_IMAGE} AS service-smoke
RUN <<SMOKE
set -eu
test "$(id -u)" = 1000
gh --version
git --version
python -c 'import re, subprocess; v = subprocess.check_output(["git", "--version"], text=True).strip(); m = re.search(r"(\d+)\.(\d+)", v); assert m and (int(m.group(1)), int(m.group(2))) >= (2, 48), f"git < 2.48: {v}"'
openspec --version
# The onboard rows of the Service render the template with the program copier (#7785).
copier --version
# The driver of the browser client starts: it is a Node runtime that needs a system library (#8050).
python -c 'from playwright.sync_api import sync_playwright; sync_playwright().start().stop()'
if command -v uv; then exit 1; fi
if command -v gcc; then exit 1; fi
if python -c 'import pytest' 2>/dev/null; then exit 1; fi
SMOKE

# The checks above ran as the user of the image. These lines are for the scan of this file only:
# no container runs from this file (Trivy DS-0002 and DS-0026).
USER 1000:1000
HEALTHCHECK NONE
