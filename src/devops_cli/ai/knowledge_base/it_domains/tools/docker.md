---
applies_to:
  - "tool:docker"
sources:
  - "https://docs.docker.com/"
  - "https://github.com/moby/moby"
reviewed: "2026-10-15"
tags:
  - "docker"
  - "containers"
---

# Knowledge Base: Docker (Containerization & Runtime Engine)

## 1. Overview & Purpose

Docker provides OS-level virtualization to deliver software in lightweight, isolated packages known as containers. In the `devops-cli` ecosystem, Docker powers development containerization (DevContainers), a Docker-compatible socket in the devcontainer that Podman serves, container image publishing to GitHub Container Registry (GHCR), Minikube container drivers, and container vulnerability scanning.

---

## 2. Usage Information & Architecture

- **DevContainer Base Architecture**: `devops-cli` provides a base image, `ghcr.io/dan-petty/devops-cli/devcontainer:latest`. It holds Python, Podman with a Docker-compatible `docker` command (no Docker CLI), Kubernetes CLI tools, OpenTofu and the DevOps CLI binaries. `.python-version` names the Python version.
- **Podman in the devcontainer**: The devcontainer runs Podman (the `podman-in-podman` Feature with `dockerCompat`). `docker` runs rootless Podman, and `/var/run/docker.sock` is the socket of a rootful Podman API service for Docker SDK clients, such as `devops docker`.
- **GPU Passthrough**: Development containers and Minikube clusters are configured with automatic NVIDIA GPU passthrough (`--gpus all`) when `nvidia-smi` is detected on the host.
- **CLI Subcommand**: `devops docker` provides stats, container status, image inspection, and cleanup operations.

---

## 3. Common & Advanced Commands

### DevOps CLI Docker Subcommands
```bash
# View active container resource utilization (CPU, memory, net, I/O)
devops docker stats

# Clean up stopped containers, unused networks, dangling images, and unused volumes
devops docker prune --volumes
```

### Standard & Advanced Docker Commands
```bash
# Build the devcontainer image locally with its two Dev Container Features
devcontainer build --workspace-folder . --config .devcontainer/image/devcontainer.json --image-name devops-cli-devcontainer:local

# Inspect running containers with formatted JSON output
docker ps --format "table {{.ID}}\t{{.Names}}\t{{.Status}}\t{{.Ports}}"

# Execute interactive shell inside a running container
docker exec -it <container_id> /bin/zsh

# Inspect container network or volume mounts
docker inspect <container_id> | jq '.[0].Mounts'

# Tail container logs with timestamps
docker logs -f --tail 100 <container_id>
```

---

## 4. Best Practice Guidance

1. **Multi-Stage Builds**: Always utilize multi-stage Dockerfiles to separate build tools, compiler dependencies, and cache from lightweight final runtime images.
2. **Deterministic Base Images**: In a `Dockerfile`, give each external base image a version tag and a digest. Do not use the tag `latest` there. The `FROM` lines of the [`Dockerfile`](../../../../../../Dockerfile) show the form.
3. **Build Context Optimization**: Use `.dockerignore` to exclude `.git/`, `.venv/`, `__pycache__/`, `.data/`, and scratch logs from being transferred into the Docker build daemon context.
4. **Non-Root Execution**: Development environments default to standard developer user accounts (`vscode`) with sanitized sudo privileges rather than running applications as bare `root`.

---

## 5. Security Recommendations & Zero-Trust Policies

- **Never Hardcode Secrets**: Never bake API tokens, SSH private keys, or credentials into Dockerfiles or build arguments.
- **Socket Permissions**: When mounting `/var/run/docker.sock`, ensure container processes do not expose unauthenticated TCP ports to the external network.
- **Vulnerability Scanning**: Scan all base images and release tags with Trivy (`devops scan trivy <image_name> --type image`) prior to pushing to GHCR.
- **PR Image Tagging Policy**: Pull request container builds must NEVER be tagged with `latest`. Only merges to `main` tag `latest`.

---

## 6. General Standards & Reference Guidelines

- **Registry Namespace**: Container images are hosted on GitHub Container Registry under `ghcr.io/dan-petty/devops-cli/devcontainer`.
- **Labels & OCI Annotations**: Include OpenContainer annotations (`org.opencontainers.image.source`, `org.opencontainers.image.description`, `org.opencontainers.image.version`) in all published manifests.

---

## 7. Official References & Published Artifacts

- **Project Homepage**: [Docker Documentation](https://docs.docker.com/)
- **Public Git Repository**: [github.com/moby/moby](https://github.com/moby/moby)
- **Published Container Package (GHCR)**: [`ghcr.io/dan-petty/devops-cli/devcontainer:latest`](https://github.com/dan-petty/devops-cli/pkgs/container/devops-cli%2Fdevcontainer)
- **DevOps CLI Docker Engine**: [src/devops_cli/commands/docker.py](../../../../commands/docker.py)
