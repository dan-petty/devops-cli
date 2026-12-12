# Design

## Decisions

Name the four headings with "and", so that the GitHub slug and the site slug are the same (`branch-governance-and-hierarchy`). Change the one heading of `docs/TELEMETRY.md` in its generator (`src/devops_cli/docs/generator.py`), then run `uv run devops docs generate`.

## Rejected alternatives

- Set `flavor = "standard"` in `.rumdl.toml`: rejected because the site reads the same files with the mkdocs-style slug, so the links with a double hyphen stay broken on the site. `uvx --from rumdl==0.4.2 rumdl check --flavor standard docs/SDLC.md CONTRIBUTING.md` passes only because it checks the GitHub slug.
- Add an explicit `{#id}` anchor to each heading: rejected because GitHub does not read the attribute, so it shows the text in the heading and the links of GitHub stay on the generated slug.
- Ignore MD051 for the four links: rejected because the rule finds a real break on the site, and an ignore hides it.
