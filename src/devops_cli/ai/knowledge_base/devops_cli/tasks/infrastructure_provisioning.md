---
applies_to:
  - "python>=3.14"
sources:
  - "https://opentofu.org/"
  - "https://search.opentofu.org/"
  - "https://registry.terraform.io/"
reviewed: "2026-11-25"
tags:
  - "tasks"
  - "iac"
---

# Knowledge Base Task: Infrastructure Provisioning with OpenTofu & Terraform

## 1. Overview & Purpose

Infrastructure provisioning in `devops-cli` standardizes declarative cloud infrastructure management across AWS, GCP, Azure, and Kubernetes using OpenTofu and Terraform. The CLI provides a reliable, safe pipeline for initialization, plan generation, variable injection, state inspection, and execution auditing.

---

## 2. Architecture & Provisioning Workflow

```mermaid
flowchart LR
    A[devops tf init] --> B[devops tf plan]
    B --> C[Plan Inspection & Review]
    C --> D[devops tf apply --plan-file]
    D --> E[devops tf output --json]
    E --> F[devops tf status]
```

- **Execution Engine**: `devops tf` detects the tofu or terraform binary automatically.
- **Path Resolution**: `devops tf deploy-cloud --provider <provider>` runs `tofu init` and `tofu apply` in the provider example folder (for example `<provider>` under the `tf` examples directory of an infra checkout), with `<provider>.tfvars.example` there as the default variable file. The other commands take the folder as an argument.
- **Telemetry Integration**: Emits OpenTelemetry trace spans with execution duration, resource changes count, and provider metadata.

---

## 3. Useful Usage Information & Common Commands

### Provisioning Pipeline Commands
```bash
# 1. Initialize OpenTofu working directory and download providers
devops tf init tf/examples/aws

# 2. Generate and save execution plan (dev.tfvars is a copy of
#    tf/examples/aws/aws.tfvars.example with your values)
devops tf plan --var-file dev.tfvars --out dev.tfplan tf/examples/aws

# 3. Apply the generated plan file
devops tf apply --plan-file dev.tfplan tf/examples/aws

# 4. View structured JSON output attributes
devops tf output --json tf/examples/aws

# 5. Check state file status and provider initialization
devops tf status tf/examples/aws
```

---

## 4. Best Practice Guidance

1. **Always Use Plan Files**: Never run `devops tf apply` without a pre-computed `.tfplan` file in production workflows.
2. **Provider Caching**: Enable OpenTofu provider caching (`plugin_cache_dir = "$HOME/.terraform.d/plugin-cache"`) in developer workstations to avoid repeated downloads.
3. **Format All HCL**: Run `devops tf fmt --check tf/` across all `.tf` files (not enforced by `devops ci`).
4. **Environment Separation**: Maintain separate variable files (`dev.tfvars`, `staging.tfvars`, `prod.tfvars`) and separate state keys for each environment.

---

## 5. Security Recommendations & Zero-Trust Policies

- **Never Commit State Files**: Ensure `.tfstate`, `.tfstate.backup`, and `.tfvars` containing secrets are strictly included in `.gitignore`.
- **Sensitive Output Redaction**: Mark outputs containing passwords or keys with `sensitive = true`.
- **Pre-Apply Security Scans**: Run Trivy (`trivy config tf/`) to detect insecure security group rules, public S3 buckets, and unencrypted volumes before applying.

---

## 6. General Standards & Reference Guidelines

- **File Layout** (the infra repository; `devops tf deploy-cloud --provider <provider>` runs an example):
  ```text
  tf/
  ├── modules/           # Reusable modules: aws-eks, azure-aks, gcp-gke
  └── examples/          # One root module for each module
      ├── aws/           # Calls aws-eks
      │   ├── main.tf
      │   ├── variables.tf
      │   ├── outputs.tf
      │   ├── versions.tf
      │   └── aws.tfvars.example
      ├── azure/         # Calls azure-aks; values in azure.tfvars.example
      └── gcp/           # Calls gcp-gke; values in gcp.tfvars.example
  ```
- **HCL Syntax**: Use HCL2 declarative syntax with explicit type constraints for all variables (`type = string`, `type = list(string)`).

---

## 7. Official References & Published Artifacts

- **OpenTofu Project**: [opentofu.org](https://opentofu.org/) | [github.com/opentofu/opentofu](https://github.com/opentofu/opentofu)
- **OpenTofu Provider Registry**: [search.opentofu.org](https://search.opentofu.org/)
- **Terraform Registry**: [registry.terraform.io](https://registry.terraform.io/)
- **DevOps CLI IaC Engine**: [src/devops_cli/commands/tf.py](../../../../commands/tf.py)
