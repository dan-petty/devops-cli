## ADDED Requirements

### Requirement: Each form of a GitHub remote gives the address of the repository

The Vue site build SHALL take the repository address from `repo_url` of `zensical.toml` or, when that is absent, from the `origin` remote. It SHALL give `https://github.com/<owner>/<repository>` for the three GitHub forms of a remote: the scp form, the `ssh` URL form that names the user `git` on the host `github.com`, and the `https` URL form. The head, the link to report a mistake and each link of a page to the repository SHALL use that address.

#### Scenario: The ssh URL form of a GitHub remote

- **WHEN** `zensical.toml` holds no `repo_url` and no `site_url`, the `origin` remote is the `ssh` URL of the user `git` on the host `github.com` with the path `example/demo.git`, and `devops docs site build --renderer vue` builds the site
- **THEN** `index.html` holds the `og:url` `https://example.github.io/demo/`, each page holds the link `Report a mistake` to `issues/new` of `https://github.com/example/demo`, and the link to the repository on each page is `https://github.com/example/demo` with no link of the scheme `ssh`

#### Scenario: The three GitHub forms of one repository

- **WHEN** the build runs on repositories whose `origin` remote is the scp form of `example/demo`, the `ssh` URL form of `example/demo` with the user `git` on the host `github.com`, and the `https` URL form of `example/demo`
- **THEN** the three sites hold the same `og:url`, the same link to report a mistake and the same link to the repository

### Requirement: A remote of another host gives no GitHub Pages address

The Vue site build SHALL give no address of GitHub Pages and no link to report a mistake when `zensical.toml` holds no `site_url` and the `origin` remote is of a host that is not `github.com`.

#### Scenario: The origin remote of another host

- **WHEN** `zensical.toml` holds no `repo_url` and no `site_url`, the `origin` remote is `https://gitlab.example.com/example/demo`, and `devops docs site build --renderer vue` builds the site
- **THEN** no page holds `og:url` and no page holds the link `Report a mistake`
