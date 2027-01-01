# Proposal: #12285

## Why

A local build of the Vue docs site (`devops docs site build --renderer vue`) has no `og:url`, no
link `Report a mistake`, and 3 links to the repository that a browser does not open, when the
`origin` remote is an `ssh` URL with the user `git`, the host `github.com` and the path
`<owner>/<repository>.git`, and `zensical.toml` holds no `site_url` (#12285).
`_normalize_repo_url` (`src/devops_cli/docs/vue_pages.py:200`) knows only the scp form, which
names the user `git` on the host `github.com` before the path, and returns the `ssh` URL without a
change. `_pages_address` (`src/devops_cli/docs/vue_pages.py:207`) then reads the network location
as the user `git` on the host `github.com`, counts the repository as one of another host and
returns an empty text.

The repository already holds the parser for the remote forms that GitHub serves:
`normalize_git_url` (`src/devops_cli/k8s/app_sources.py:44`) gives the same
`https://github.com/<owner>/<repository>` for the scp form, the `ssh` URL form with the user `git`
and the `https` URL form. The link to report a mistake and the address of the site came from #12261,
which is closed as merged.

## What Changes

- `_normalize_repo_url` in `src/devops_cli/docs/vue_pages.py` calls the public `normalize_git_url`
  of `src/devops_cli/k8s/app_sources.py` and keeps no string rule of its own. The scp prefix rule
  and the `.git` and end-slash rule of `_normalize_repo_url` (`:201-204`) are deleted.
- The repository address of a Vue site that `zensical.toml` does not name then becomes
  `https://github.com/<owner>/<repository>` for each of the three GitHub remote forms. The head
  `og:url`, the link to report a mistake, the commit link, the menu bar link and the source button
  use that address, and no page links to the `ssh` address. `_pages_address` reads the address
  as it is. A remote of another host keeps its own address and gets no address of GitHub Pages.
  The build output changes, so the change has a spec delta on `docs-site`.
- No dependency is added and no document changes. `docs/SDLC.md:238` describes the address that
  GitHub Pages gives the repository and names no form of remote, so no document states the old
  rule.
- Fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `docs-site`: two ADDED requirements: each form of a GitHub remote gives the address of the
  repository on GitHub, and a remote of another host gives no address of GitHub Pages.

## Impact

- Changed source: `src/devops_cli/docs/vue_pages.py` (`_normalize_repo_url`, an import of
  `normalize_git_url`).
- Tests: `tests/docs/test_vue_pages.py`.
- No change to `src/devops_cli/k8s/app_sources.py`, `src/devops_cli/docs/site.py`, the
  `zensical.toml` settings, the workflows or a manifest. No new dependency, setting or network
  access.

## Feasibility

**Premise verdict:** holds

- `uv run python --version` prints `Python 3.15.3`; the checkout is `devops-cli` `0.461.13`
  (`pyproject.toml:7`). The chain of the issue reproduces in this checkout, through `uv run python
  -c` over the four remote forms and the two functions of `vue_pages`:
  - the scp form and the `https` address of `example/demo` give `https://github.com/example/demo`
    from `_normalize_repo_url` and `https://example.github.io/demo/` from `_pages_address`;
  - the `ssh` URL form of `example/demo`, which names the user `git` on the host `github.com`, gives
    an `ssh` address that keeps that user and host from `_normalize_repo_url`, and an empty text
    from `_pages_address`;
  - the `https` address of `gitlab.example.com/example/demo` stays as it is and gives an empty text
    from `_pages_address`;
  - `normalize_git_url` gives `https://github.com/example/demo` and the pages address
    `https://example.github.io/demo/` for each of the three GitHub forms, and the unchanged address
    with an empty pages address for the remote of `gitlab.example.com`.

  `_pages_address` returns no address for the `ssh` URL form, so `_site_address`
  (`src/devops_cli/docs/vue_pages.py:219`) gives an empty text, the head holds no `og:url`, and
  `_render_footer_html` (`:625`) holds no link to report a mistake. The links use
  `resolved_url` (`:263-268`), which stays the `ssh` address.
- `normalize_git_url` (`src/devops_cli/k8s/app_sources.py:44-55`) strips `.git` and an end slash,
  reads the scp prefix, which names the user `git` on the host `github.com` before a colon, and
  reads the `ssh` scheme with the network location of the user `git` on `github.com` into
  `https://github.com/<path>`. It is a public name of the module
  (`src/devops_cli/k8s/app_sources.py:268`) and other packages already import it
  (`src/devops_cli/github/onboard/service_rows.py:565`). The import from `devops_cli.docs` adds no
  cycle: `from devops_cli.k8s.app_sources import normalize_git_url` took 0.004 s in this checkout
  and `k8s/app_sources.py` imports no module of `docs`.
- The published sites are not affected, because the Pages workflow gives the runner an `https://`
  remote; the issue says so and `docs/SDLC.md:238` names no remote form.
- One pull request; no new dependency.

## Existing Tool Considered

The alternatives check in the issue body names `giturlparse` (Apache-2.0, maintained) with the
verdict `covers`. This change adds no dependency and reuses the public parser that the repository
already holds: `normalize_git_url` in `src/devops_cli/k8s/app_sources.py:44`. Adding
`giturlparse` would duplicate that parser, add a lockfile entry and an audit surface, and cost
about 1,000 tokens of change and an extra dependency to keep on each Renovate pass; the reuse
costs about 40 tokens of diff, 0 tokens to maintain and about 10 minutes elapsed. Internal code
deleted: the scp prefix rule and the `.git` and end-slash rule inside `_normalize_repo_url`
(`src/devops_cli/docs/vue_pages.py:201-204`).
