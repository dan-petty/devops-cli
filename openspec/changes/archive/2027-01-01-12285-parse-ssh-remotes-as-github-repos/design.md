# Design

## Context

See `proposal.md` - Why. `_infer_repo_metadata` (`src/devops_cli/docs/vue_pages.py:254`) takes the
repository address from `repo_url` of `zensical.toml` or from the `origin` remote of the repository
(`:263-268`) and passes it through `_normalize_repo_url` (`:200-204`). That function converts the
scp form, which names the user `git` on the host `github.com` before a colon, and removes `.git`
and an end slash; it returns an `ssh` URL without a change. `_pages_address` (`:207-216`) reads
`urlsplit(repo_url).netloc`, so an `ssh` URL gives the network location of the user `git` on the
host `github.com` and no address of GitHub Pages.
`_site_address` (`:219-227`) then returns an empty text, and the head holds no `og:url`
(`:672-688`) and the footer holds no link to report a mistake (`:625-658`).

`normalize_git_url` (`src/devops_cli/k8s/app_sources.py:44-55`) is a public name of its module
(`:268`): it strips an end slash and `.git`, turns the scp prefix of the user `git` on the host
`github.com` into `https://github.com/`, and turns the `ssh` scheme with the network location of
the user `git` on `github.com` into `https://github.com/<path>`. It imports no module of `devops_cli.docs`, so
`devops_cli.docs.vue_pages` can import it.

## Goals / Non-Goals

**Goals:**

- Give `https://github.com/<owner>/<repository>` for the `ssh` URL form of a GitHub remote, the
  same address as for the scp and `https` forms.
- Keep one parser for the GitHub remote forms.
- Keep the address of another host as it is, with no address of GitHub Pages and no link to report
  a mistake.

**Non-Goals:**

- Support a remote form that `normalize_git_url` does not read, such as an `ssh` URL of the host
  `github.com` with no user, or a `git://` address (see Open Questions).
- Change `_pages_address`, the settings of `zensical.toml`, the Zensical stage or the workflows.
- Add a dependency.

## Decisions

### D1: `_normalize_repo_url` calls `normalize_git_url`

Replace the body of `_normalize_repo_url` (`src/devops_cli/docs/vue_pages.py:200-204`) with a call
to `normalize_git_url` of `devops_cli.k8s.app_sources`, and delete the scp prefix rule and the
`.git` and end-slash rule of the old body. The proof that the call gives the needed values is a
`uv run python -c` run of `normalize_git_url` and `_pages_address` on the four remotes: each of
the three GitHub forms of `example/demo` gives `https://github.com/example/demo` and the pages
address `https://example.github.io/demo/`, and the remote of `gitlab.example.com/example/demo`
gives itself unchanged with an empty pages address.

The call is in `_normalize_repo_url`, so the one value feeds the head `og:url`, the link to report
a mistake, the commit link, the menu bar link and the source button, which all read `resolved_url`
(`src/devops_cli/docs/vue_pages.py:263-268, 304-311`). `_pages_address` needs no change: it reads
`netloc == "github.com"` (`:212`) and the normalized address has that host.

### D2: Add the test to `tests/docs/test_vue_pages.py`

The test builds a repository with `write_files` and `_stub_git(process_fake, origin=...)`
(`tests/docs/test_vue_pages.py:63-76`), which answers `git remote get-url origin` with the remote,
and reads `index.html`. It parametrizes the remote over the three GitHub forms of `example/demo`
(the scp form, the `ssh` URL form with the user `git` on the host `github.com`, and the `https`
URL form) and over `https://gitlab.example.com/example/demo`. The first three cases assert the
same `og:url`, the link to report a mistake and the link to the repository; the last asserts no
`og:url` and no link to report a mistake. Only the `ssh` URL case fails before D1, so the test is
written first and the failure names the fault. The scenario of another host is a case of the same test, because it passes
already and must not change.

The test needs no network and no cluster: `process_fake` doubles the two `git` reads.

### D3: Change no document

`docs/SDLC.md:238` states that the address of the site is the one that GitHub Pages gives the
repository when `site_url` is absent, and names no form of remote. `docs/commands/docs.md` names no
`repo_url` or remote. No document states the old rule, so no document changes.

## Rejected alternatives

- **Add an `ssh` branch to `_normalize_repo_url`.** The issue forbids a second string rule in
  that function, and `normalize_git_url` already reads the `ssh` scheme with the network location of
  the user `git` on `github.com` (`src/devops_cli/k8s/app_sources.py:52-54`). A second branch would keep two
  parsers of the same forms in the repository, and a later form would need a change in both.
- **Normalize the address in `_pages_address` only.** `_pages_address` gives the address of the
  site and not the address of the repository. The menu bar link, the commit link, the source button
  and the link to report a mistake read `resolved_url` (`src/devops_cli/docs/vue_pages.py:263-268,
  304-311`), so they would keep the `ssh` address that a browser does not open.
- **Adopt `giturlparse`.** The alternatives check in the issue body gives it the verdict `covers`,
  but `normalize_git_url` (`src/devops_cli/k8s/app_sources.py:44-55`) already returns the needed
  address for the three forms, as the command output in D1 shows. The dependency would duplicate
  that parser and add a lockfile entry and an audit surface.
- **Import `repository_origin` and read the remote there.** `repository_origin`
  (`src/devops_cli/k8s/app_sources.py:58-70`) runs `git -C <repo> config --get remote.origin.url`
  and falls back to `CONST_CANONICAL_OCI_SOURCE` when the folder has none. The Vue site reads the
  remote itself with `git remote get-url origin` (`src/devops_cli/docs/vue_pages.py:90, 265`) and
  must keep an empty address for a repository with no remote, which
  `openspec/specs/docs-site/spec.md:622` states. `normalize_git_url` gives the parse without the
  fallback.

## Risks / Trade-offs

- `normalize_git_url` removes an end slash before `.git`, and the old rule removed `.git` before an
  end slash. A value `https://github.com/example/demo.git/` now gives
  `https://github.com/example/demo` and gave `https://github.com/example/demo.git`; the new value
  is the one the issue asks for.
- `_normalize_repo_url` also runs on `repo_url` of `zensical.toml` (`:263-268`). A `repo_url` that
  is a GitHub scp or `ssh` address now becomes an `https` address too, which is the same rule
  for the one setting.

## Open Questions

- `normalize_git_url` reads the `ssh` scheme only with the network location of the user `git` on
  the host `github.com` (`src/devops_cli/k8s/app_sources.py:53`). An `ssh` URL of the host
  `github.com` with no user (or with another user name) still gives no address of GitHub Pages. The issue names the user
  `git`, so this change does not widen the parser. A later issue can extend `normalize_git_url` to
  read the host of an `ssh` URL whatever the user.
