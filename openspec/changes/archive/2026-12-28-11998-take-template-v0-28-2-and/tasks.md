# Tasks

## 1. Take the template update

- [x] 1.1 Update the render from v0.25.0 to v0.28.2 with Copier 9.19.2.
  - Verification: `$ grep -n '^_commit: v0.28.2$' .copier-answers.yml`
- [x] 1.2 Move the pin of `.github/workflows/pages.yml` to v0.28.2.
  - Verification: `$ git grep -nE 'dan-petty/github-workflows/.*@' -- .github/workflows` (each line names v0.28.2)

## 2. Let Renovate move the pin of pages.yml

- [x] 2.1 Add the rule for `.github/workflows/pages.yml` at the end of `packageRules`.
  - Verification: `$ npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json`

## 3. Documents

- [x] 3.1 Read each text that names `github/repository.yaml` and keep the true ones.
  - Verification: `$ git grep -n 'github/repository.yaml' -- ':!openspec/changes'`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the next Renovate run, read the pull request of the group `github-workflows` and confirm that it moves the pin in `pages.yml`.
