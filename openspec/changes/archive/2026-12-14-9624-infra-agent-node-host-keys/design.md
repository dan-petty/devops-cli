# Design: #9624

## Context

`devops infra plan`, `devops infra apply`, and `devops infra drift` run Ansible with host key checks on. Previously, `_with_infra_key` mounted Secret `infra-ssh-key` read-only over `/home/devops/.ssh`, preventing `agent` from writing `/home/devops/.ssh/known_hosts`.

## Goals / Non-Goals

- **Goals**: Scan in-service inventory hosts with `ssh-keyscan` into `known_hosts` (`0600`) before Ansible runs in `plan` and `apply`; fail with `InfraReadError` without writing `known_hosts` when any host returns no key; mount writable `emptyDir` `ssh-dir` at `/home/devops/.ssh` and `infra-ssh-key` read-only as `subPath: id_ed25519` at `/home/devops/.ssh/id_ed25519` on `agent` of infra rows and in `workflowtemplate-infra-drift.yaml`; admit these volumes and mounts in `roadmap-service-jobs` on `agent` of infra rows only.
- **Non-Goals**: Do not disable `StrictHostKeyChecking`; do not add `infra-ssh-key` or `ssh-dir` to shared `k8s/devops/cronjob-runner.yaml` or non-infra rows; do not store private host names or host keys in git.

## Decisions

- **Writable `ssh-dir` + `subPath: id_ed25519`**: Mounting an `emptyDir` at `/home/devops/.ssh` and `id_ed25519` via `subPath` keeps the private key read-only while allowing `write_known_hosts` to atomically write `/home/devops/.ssh/known_hosts` with mode `0600`.
- **Admission policy scope**: `roadmap-service-jobs` keeps `subPathExpr` forbidden everywhere and forbids `subPath` on every mount except `infra-ssh-key` (`subPath == "id_ed25519"`, `readOnly == true`) on `agent` of `infraRow`.
- **Host-key scanning**: `write_known_hosts` scans each in-service inventory host (respecting `ansible_host` / `ansible_port` and skipping `offline_group`) with `timeout=DEFAULT_INFRA_ANSIBLE_READ_TIMEOUT_SECONDS`, preserves lines of non-inventory hosts, replaces stale lines of scanned hosts once, and atomically writes `0600` only after all hosts succeed.
