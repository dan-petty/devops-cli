# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
# check=error=true
FROM ghcr.io/astral-sh/uv:0.13.12@sha256:9a080616fc96583cc7014041433121eec66b0e00d255a25b4d9ba81397716fbb AS uv

# The Node runtime that installs OpenSpec and runs it in the Service and MCP server images. Its major
# version is the one of `.node-version`. These images are on trixie, and the Node package of sid
# needs a newer glibc.
FROM node:24.23.0-trixie-slim@sha256:83079001d4ca6bf276035aa1c7b819b9542fc87a858a4fdc52ccc014bbf92143 AS node

# The devtools image (https://github.com/dan-petty/devtools): Debian sid with the development tools.
# Its README names the source of each tool. The runner image builds FROM it, and the Service and MCP
# server images copy single tools from it. This file names no tool version: Renovate moves the tag
# and the digest of this line, in the devtools group with the devcontainer image (#4361). The runner
# uses the OpenSpec of this image. The OpenSpec pin of the project reaches a runner Job through the
# coder bootstrap (#6517) after #6409.
FROM ghcr.io/dan-petty/devtools:1.7.3@sha256:2f434110fa3a19dd4e8ca6a51064118c8f1217b5939f1d5df8a780a37e858be5 AS devtools

# The runtime requirements of `uv.lock` with the `review` extra, with their hashes and without the
# project (#4550). A release changes the project version in `pyproject.toml` and `uv.lock`, but not
# this file, and BuildKit keys the cache of a `COPY --from` or a bind mount on the content of the
# files that it reads. So the dependency layers of the runner, Service and MCP server images keep
# their cache when only `src/` and the version change, and a node that holds the previous release
# pulls only the project layer. The stage also gives the uv seed its input: the dev requirements,
# and a stub project with the build backend of `pyproject.toml`.
FROM python:3.14-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604 AS lock
COPY --from=uv /uv /usr/local/bin/
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv export --locked --no-dev --extra review --no-emit-project --format requirements-txt \
      -o /lock/runtime.txt && \
    uv export --locked --group dev --no-emit-project --format requirements-txt -o /lock/dev.txt && \
    mkdir -p /lock/stub/seedstub && touch /lock/stub/seedstub/__init__.py && \
    python -c 'import tomllib; build = tomllib.load(open("pyproject.toml", "rb"))["build-system"]; print(f"[project]\nname = \"seedstub\"\nversion = \"0\"\n[build-system]\nrequires = {build["requires"]}\nbuild-backend = \"{build["build-backend"]}\"")' \
      > /lock/stub/pyproject.toml

# uv and the venv of the runtime requirements, for the Service and MCP server images. No file of the
# project is in this stage. Each uv install mounts the uv cache of root, so no layer holds the cache.
FROM python:3.14-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604 AS deps

COPY --from=uv /uv /uvx /usr/local/bin/

WORKDIR /app
# hadolint ignore=DL3064
ENV UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    TIKTOKEN_CACHE_DIR=/app/.cache/tiktoken

COPY --from=lock /lock/runtime.txt /lock/runtime.txt
RUN --mount=type=cache,target=/root/.cache/uv \
    uv venv /app/.venv && \
    uv pip sync --python /app/.venv --link-mode copy --require-hashes /lock/runtime.txt && \
    /app/.venv/bin/python -c "import tiktoken; tiktoken.get_encoding('cl100k_base'); tiktoken.get_encoding('o200k_base')"

# The project, installed into the venv of `deps`. A change of `src/` builds this stage again. The
# Service and MCP server stages copy only the package, its dist-info and its console script from it.
FROM deps AS builder

COPY pyproject.toml uv.lock ./
COPY src/ ./src/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable --extra review --link-mode copy

# OpenSpec and only the npm packages that it needs, at the version that the package-lock.json of
# the project pins (#6409), for the Service and MCP server images. The OpenSpec of the devtools
# image has no effect on them. `npm ci` installs the lockfile and runs no install script. The stage
# then keeps OpenSpec alone in the package.json of the tree, and `npm prune` removes each package
# that OpenSpec does not need. The prune reads only the tree on disk (`--offline`).
FROM node AS openspec
WORKDIR /usr/local/lib/openspec
COPY package.json package-lock.json ./
RUN npm ci --omit=optional --ignore-scripts --no-audit --no-fund && \
    npm pkg delete devDependencies.style-dictionary overrides.style-dictionary && \
    npm prune --offline --ignore-scripts --no-audit --no-fund && \
    find node_modules -mindepth 1 -maxdepth 1 -type d -empty -delete

# The runner: the pod of a cluster Job in which `devops roadmap implement` runs its steps (#2667).
# The devtools image gives the tools that the steps, the gate and the hooks run: git, gh, uv,
# Python, Node, OpenSpec, actionlint, promtool, Trivy, OpenTofu, shellcheck, curl, jq and others.
# This stage adds the user of the Job and the venv of the runtime requirements of `uv.lock`, with
# the `review` extra. The image holds no dev dependency: the implement and fix-checks Jobs build the
# venv of their checkout with the dev group before their first agent step
# (`bootstrap_checkout` in `src/devops_cli/roadmap/runner_tools.py`, #6517). The devtools image runs
# `apt-get upgrade` of sid in its own build, and the runner takes a new devtools image each week
# through Renovate, so the runner runs no `apt-get upgrade` of its own.
# `RUNNER_TOOLS` in `src/devops_cli/roadmap/runner_tools.py` lists the programs that a Job needs,
# and the smoke test of `ci.yml` and `release-image.yml` checks each one of them on the image.
FROM devtools AS runner-deps

WORKDIR /app
# `uv run` in a worktree builds the venv of the worktree, from the cache on the home volume of the
# Job. The image sets no `UV_PYTHON`, which wins over the files of a checkout (#7924). So uv picks
# an interpreter of the devtools image from the `.python-version` and the `requires-python` of each
# checkout. The image forbids a Python download, so a sync stops when no interpreter of the image
# fits. The image venv takes the Python minor of `.python-version`.
# hadolint ignore=DL3064
ENV UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    TIKTOKEN_CACHE_DIR=/app/.cache/tiktoken

RUN groupadd -g 1000 devops && \
    useradd -u 1000 -g 1000 -m -d /home/devops -s /bin/bash devops

# `tini` is PID 1 of the runner and reaps each orphan of a command of the agent. With `devops` as
# PID 1, each orphan stayed a zombie until the pod reached its process limit (#8054).
RUN apt-get update && apt-get install -y --no-install-recommends tini && rm -rf /var/lib/apt/lists/*

RUN git config --system credential.https://github.com.helper '!gh auth git-credential' && \
    git config --system credential.https://gist.github.com.helper '!gh auth git-credential'

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,from=lock,source=/lock/runtime.txt,target=/lock/runtime.txt \
    --mount=type=bind,source=.python-version,target=/lock/python-version \
    uv venv --python "$(cut -d. -f1,2 /lock/python-version)" /app/.venv && \
    uv pip sync --python /app/.venv --link-mode copy --require-hashes /lock/runtime.txt && \
    /app/.venv/bin/python -c "import tiktoken; tiktoken.get_encoding('cl100k_base'); tiktoken.get_encoding('o200k_base')"

# The project, installed into the venv of `runner-deps`. A change of `src/` builds this stage
# again. The runner stage copies only the package, its dist-info and its console script from it.
FROM runner-deps AS runner-builder

COPY pyproject.toml uv.lock ./
COPY src/ ./src/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable --extra review --link-mode copy

# The runner stage: the dependency layers of `runner-deps` and one layer of the project. `--link`
# keeps the project layer independent of the layers under it. This stage comes before `service`,
# so that a build with no `--target` still builds the Service image. The sync of the checkout of a
# Job compiles no bytecode (`UV_COMPILE_BYTECODE=0`): Python compiles each module that a check
# imports, and the compile of all files was 71 s of the 110 s of a sync (#4814).
FROM runner-deps AS runner

COPY --link --from=runner-builder --parents /app/.venv/lib/python3.*/site-packages/devops_cli \
    /app/.venv/lib/python3.*/site-packages/devops_cli-*.dist-info /app/.venv/bin/devops /

ENV HOME=/home/devops \
    DEVOPS_CLI_DATA_DIR=/home/devops/.data \
    UV_CACHE_DIR=/home/devops/.cache/uv \
    UV_COMPILE_BYTECODE=0 \
    PATH=/app/.venv/bin:$PATH \
    DO_NOT_TRACK=1 \
    OPENSPEC_TELEMETRY=0 \
    OPENSPEC_NO_UPDATE_CHECK=1 \
    PYTHONUNBUFFERED=1 \
    GH_PROMPT_DISABLED=1 \
    GH_NO_UPDATE_NOTIFIER=1

WORKDIR /home/devops
USER 1000:1000

# A Job of this image runs to its end. Kubernetes runs no health check of Docker (Trivy DS-0026).
HEALTHCHECK NONE

ENTRYPOINT ["tini", "--", "devops"]

# The uv cache seed for runner Job checkouts (#4814). Built FROM `devtools` so it carries the
# exact uv and Python 3.14 of `runner`. It fills `/cache` with the dev requirements of `uv.lock`,
# as the sync of `bootstrap_checkout` in `src/devops_cli/roadmap/runner_tools.py` needs them, and
# installs the stub project of `lock` as editable, which puts the build backend of the project into
# the cache. It reads only `lock` and `.python-version`, so a release, which changes neither,
# builds it from cache and keeps its layer (#7208). The stage `uv-seed-smoke` of
# `smoke.Dockerfile` syncs a checkout from the seed with no network. Placed before `service` so a
# default build still builds Service. The install of the requirements leaves the index pages of
# PyPI in the cache, which a sync of a lock file does not read, so the stage removes them (60 MB).
# The stub project then gets the pages of the build backend again.
FROM devtools AS uv-seed-build

WORKDIR /app
# hadolint ignore=DL3064
ENV UV_CACHE_DIR=/cache \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=0

COPY --from=lock /lock/dev.txt /lock/dev.txt
COPY --from=lock /lock/stub /lock/stub
RUN --mount=type=bind,source=.python-version,target=/lock/python-version \
    uv venv --python "$(cut -d. -f1,2 /lock/python-version)" /tmp/venv && \
    uv pip sync --python /tmp/venv --require-hashes /lock/dev.txt && \
    rm -rf /cache/simple-v* && \
    uv pip install --python /tmp/venv --no-deps --editable /lock/stub && \
    rm -rf /tmp/venv && \
    find /cache ! -type l -exec chmod a+rX {} +

# `seed.json` records the `uv.lock` of the seed, which `_seed_fits` compares with the one of a
# checkout. This stage is the only one of the seed that a release builds again.
FROM uv-seed-build AS uv-seed-record
COPY uv.lock ./
RUN --mount=type=bind,source=.python-version,target=/lock/python-version \
    "$(uv python find "$(cut -d. -f1,2 /lock/python-version)")" -c 'import hashlib, json, pathlib, subprocess, sys; pathlib.Path("/seed.json").write_text(json.dumps({"uv": subprocess.check_output(["uv", "--version"], text=True).split()[1], "python": f"{sys.version_info.major}.{sys.version_info.minor}", "uv_lock_sha256": hashlib.sha256(pathlib.Path("uv.lock").read_bytes()).hexdigest()}) + "\n", encoding="utf-8")' && \
    chmod a+r /seed.json

FROM scratch AS uv-seed
COPY --link --from=uv-seed-build /cache /cache
COPY --link --from=uv-seed-record /seed.json /seed.json

# The layers of the Service and MCP server images that a change of `src/` keeps: git, the Node
# runtime, gh and OpenSpec, and the venv of the runtime requirements. gh comes from the devtools
# image, and OpenSpec from the `openspec` stage. The image holds no uv, curl or pip.
FROM python:3.14-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604 AS service-deps

# libatomic1: the Node runtime inside the Python package `playwright`, which runs the browser client
# of the page fetch, loads it (#8050). The stages of smoke.Dockerfile start that runtime.
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends \
    git \
    ca-certificates \
    libatomic1 \
    && rm -rf /var/lib/apt/lists/* \
    && rm -rf /usr/local/lib/python3.*/site-packages/pip* /usr/local/bin/pip*

COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --link --from=devtools /usr/local/bin/gh /usr/local/bin/gh
COPY --link --from=openspec /usr/local/lib/openspec /usr/local/lib/openspec
RUN ln -s ../lib/openspec/node_modules/@fission-ai/openspec/bin/openspec.js /usr/local/bin/openspec

RUN groupadd -g 1000 devops && \
    useradd -u 1000 -g 1000 -m -d /home/devops -s /bin/bash devops

RUN git config --system credential.https://github.com.helper '!gh auth git-credential' && \
    git config --system credential.https://gist.github.com.helper '!gh auth git-credential'

COPY --from=deps /app/.cache/tiktoken /app/.cache/tiktoken
COPY --from=deps /app/.venv /app/.venv

# The layers of the MCP server image that a change of `src/` keeps: those of the Service image, and
# kubectl and helm of the devtools image, which the cluster tools of the MCP server run.
FROM service-deps AS mcp-server-deps

COPY --link --from=devtools /usr/local/bin/kubectl /usr/local/bin/helm /usr/local/bin/

# The MCP server: the image of the server that serves role-scoped tool sets to cluster jobs (#3220).
# No build caches this stage (`no-cache-filters: mcp-server`), so it takes the security updates of
# the apt packages since `mcp-server-deps`, and then the project. It runs as user 1000:1000.
FROM mcp-server-deps AS mcp-server

RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*

COPY --link --from=builder --parents /app/.venv/lib/python3.*/site-packages/devops_cli \
    /app/.venv/lib/python3.*/site-packages/devops_cli-*.dist-info /app/.venv/bin/devops /

# hadolint ignore=DL3064
ENV HOME=/home/devops \
    DEVOPS_CLI_DATA_DIR=/home/devops/.data \
    TIKTOKEN_CACHE_DIR=/app/.cache/tiktoken \
    PATH=/app/.venv/bin:$PATH \
    DO_NOT_TRACK=1 \
    OPENSPEC_TELEMETRY=0 \
    OPENSPEC_NO_UPDATE_CHECK=1 \
    PYTHONUNBUFFERED=1 \
    GH_PROMPT_DISABLED=1 \
    GH_NO_UPDATE_NOTIFIER=1

WORKDIR /home/devops
USER 1000:1000

# Kubernetes runs no health check of Docker. The probes of k8s/devops/mcp-server check the pod
# (Trivy DS-0026).
HEALTHCHECK NONE

ENTRYPOINT ["devops"]

# The service stage. No build caches it (`no-cache-filters: service`), so it takes the security
# updates of the apt packages since `service-deps`, and then the project.
FROM service-deps AS service

RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/*

COPY --link --from=builder --parents /app/.venv/lib/python3.*/site-packages/devops_cli \
    /app/.venv/lib/python3.*/site-packages/devops_cli-*.dist-info /app/.venv/bin/devops /

# hadolint ignore=DL3064
ENV HOME=/home/devops \
    DEVOPS_CLI_DATA_DIR=/home/devops/.data \
    TIKTOKEN_CACHE_DIR=/app/.cache/tiktoken \
    PATH=/app/.venv/bin:$PATH \
    DO_NOT_TRACK=1 \
    OPENSPEC_TELEMETRY=0 \
    OPENSPEC_NO_UPDATE_CHECK=1 \
    PYTHONUNBUFFERED=1 \
    GH_PROMPT_DISABLED=1 \
    GH_NO_UPDATE_NOTIFIER=1

WORKDIR /home/devops
USER 1000:1000

# Kubernetes runs no health check of Docker. The probes of k8s/devops/roadmap-service check the pod
# (Trivy DS-0026).
HEALTHCHECK NONE

EXPOSE 8000
ENTRYPOINT ["devops"]
CMD ["serve", "--host", "0.0.0.0", "--no-docs"]

# Test-only stage for `service-image-test.yml` (#6408): built from `service` with dev test
# packages installed into `/app/.venv` and `promtool`/`kubectl` copied from `devtools`. Never
# published by `release-image.yml`; callers always pass an explicit `--target`.
FROM service AS service-test

USER 0:0
WORKDIR /app

COPY --link --from=devtools /usr/local/bin/promtool /usr/local/bin/kubectl /usr/local/bin/
# hadolint ignore=DL3042
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,from=uv,source=/uv,target=/usr/local/bin/uv \
    --mount=type=bind,from=lock,source=/lock/dev.txt,target=/lock/dev.txt \
    uv pip install --python /app/.venv --link-mode copy --compile-bytecode --require-hashes --no-deps -r /lock/dev.txt

WORKDIR /home/devops
USER 1000:1000
