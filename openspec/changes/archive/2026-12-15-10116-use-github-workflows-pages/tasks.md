# Tasks

## 1. Switch Pages workflow to reusable github-workflows caller (workflows)

- [x] 1.1 Update `.github/workflows/pages.yml` to call `dan-petty/github-workflows/.github/workflows/pages.yml@3666d836fc476f6254fce01f99dd80b90a3b8b5e # v0.21.0` and verify with `actionlint` and `zizmor --offline`.
  Verification: `$ actionlint .github/workflows/pages.yml && zizmor --offline .github/workflows/pages.yml`
