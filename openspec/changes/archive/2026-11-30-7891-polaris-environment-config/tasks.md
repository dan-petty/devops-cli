# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the audit with a config file, without one, and in a dry run
  - Verification: `$ uv run devops ci test tests/commands/test_k8s_audit.py`
- [x] 1.2 Find the config of the environment repository, and give it to Polaris in the command, the sandbox binds and the dry run
  - Verification: `$ uv run devops ci test tests/commands/test_k8s_audit.py tests/config/test_command_builders.py`

## 2. Documents

- [x] 2.1 Update the security document, the knowledge base manual and the generated references
  - Verification: `$ uv run devops docs check`
