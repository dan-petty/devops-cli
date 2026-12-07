# Tasks

## 1. Documents

- [x] 1.1 Update the NetworkPolicy section of `k8s/README.md` to document `networkpolicy-egress-alone` (`dan-petty/homelab#801`), Argo CD sync behavior, pre-merge checks, and reviewer scope
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pre-commit run rumdl-check --files k8s/README.md`
