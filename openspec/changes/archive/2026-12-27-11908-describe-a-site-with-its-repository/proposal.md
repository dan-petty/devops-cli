# Proposal: #11908

## Why

A repository with no `site_description` in `zensical.toml` publishes a site with no description. A search engine and a link preview then show no text about the project. Five public sites had this fault on 2026-12-27, and each repository has a description on GitHub.

## What Changes

- `devops docs site build --renderer vue` reads `repository.description` of the event file of GitHub Actions when `site_description` is absent.
- A build outside GitHub Actions does not change.

## Capabilities

- Modified: `docs-site`, one new requirement, and the requirement on the head of each page names the case with no event file.

## Impact

- The five sites get a description at their next build, with no change in their repositories.
- A site with `site_description` keeps that text.
