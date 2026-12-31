"""Vue 3 + Hummingbird + OpenUI static GitHub Pages generator for any repository (#10096)."""

from __future__ import annotations

import html
import json
import os
import posixpath
import re
import shutil
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import count
from pathlib import Path
from typing import Any, Final
from urllib.parse import quote, unquote, urlsplit

import yaml
from markdown_it import MarkdownIt
from markdown_it.token import Token

from devops_cli.config.constants import (
    CONST_DOCS_SITE_CONFIG_FILE,
    CONST_GITHUB_EVENT_PATH_ENV,
)
from devops_cli.core.process import run_subprocess
from devops_cli.core.repo import resolve_store_path
from devops_cli.design import docs_site_css
from devops_cli.design.export import FONT_CSS_FILE, FONT_DIR, FONT_FILES, export_bytes, export_text
from devops_cli.docs.site import (
    _MERMAID_JS,
    _STAGED_LIBRARIES,
    BUILD_COMMIT_META,
    BuildData,
    RawHtmlTag,
    SiteBuildReport,
    SiteDefects,
    StagedSite,
    _GitHubLinks,
    _LinkFinder,
    _rewrite_page,
    _write_mermaid,
    built_pages,
    published_root_documents,
)
from devops_cli.exceptions.validation import DocsSiteError
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.project_review.assets import (
    UI_CSS_REL_PATH,
    UI_JS_REL_PATH,
    shared_assets,
)

_UNPUBLISHED_DOCS: Final = frozenset({"agent"})
_HEADING_RE: Final = re.compile(r"<h([1-6])>(.*?)</h\1>", re.DOTALL)
_TAG_RE: Final = re.compile(r"<[^>]+>")
# A raw HTML tag starts with the name of an element, as the HTML block and inline rules of
# CommonMark read it. A comment, a processing instruction, a declaration and CDATA are no tag
# (#10979); the docs generator and the synced-block tools write comments as markers.
_TAG_START_RE: Final = re.compile(r"^</?[A-Za-z]")
_BACKTICK_RUN_RE: Final = re.compile(r"`+")
_SLUG_STRIP_RE: Final = re.compile(r"[^\w\s-]")
_SLUG_SPACE_RE: Final = re.compile(r"[\s]+")
_MD_LINK_RE: Final = re.compile(r'href="([^"]+)"')
_MD_IMAGE_RE: Final = re.compile(r'src="([^"]+)"')
# A comment of CommonMark: `<!--` with the text up to and including its `-->`. A `<!--` with no
# `-->` is no comment and stays (#12263).
_HTML_COMMENT_RE: Final = re.compile(r"<!--.*?-->", re.DOTALL)
_GIT_SHOW: Final = ("git", "show", "--no-patch", "--format=%H%n%h%n%cs", "HEAD")
_GIT_ORIGIN: Final = ("git", "remote", "get-url", "origin")
# The design stylesheet of a built site: the token layers, the phosphor layer and the page frame
# (docs/DESIGN.md, "Rules for each target", #10937). A page links it after the stylesheet of the
# bundle, so its rules win.
DESIGN_CSS_REL_PATH: Final = "design/site.css"
FONTS_CSS_REL_PATH: Final = f"design/{FONT_CSS_FILE}"
ICON_SVG_REL_PATH: Final = "icon.svg"
_ICON_SVG: Final = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16" role="img" aria-label="Site icon">\n'
    "  <style>\n"
    "    .cursor { fill: #1d6a3a; }\n"
    "    @media (prefers-color-scheme: dark) {\n"
    "      .cursor { fill: #7ed99b; }\n"
    "    }\n"
    "  </style>\n"
    '  <rect class="cursor" x="3" y="2" width="10" height="12" rx="1"/>\n'
    "</svg>\n"
)
# The font link of docs/DESIGN.md, "Delivery": the three Source families with `display=swap`.
FONTS_HREF: Final = (
    "https://fonts.googleapis.com/css2?family=Source+Code+Pro:wght@400;600"
    "&family=Source+Sans+3:wght@400;600"
    "&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400&display=swap"
)
# A code block is a screen panel of the phosphor layer, and a table has a scroll box (T7). Each
# box that scrolls to the side takes keyboard focus and has a role and a name (docs/DESIGN.md,
# "Spacing and layout", Phone): the `<code>` of a code block and the `<div>` around a table.
_CODE_BLOCK_RE: Final = re.compile(r'<pre><code( class="[^"]*")?>')
_CODE_BLOCK_OPEN: Final = (
    '<pre class="phosphor-screen docs-site__code">'
    '<code{language} tabindex="0" role="region" aria-label="Code block {number}">'
)
# A Mermaid fence is a code block too. The UI bundle draws it when the page holds the script of the
# library, which it finds by this id (`web/src/diagrams.ts`, #11807).
_MERMAID_CODE: Final = '<code class="language-mermaid"'
_MERMAID_SCRIPT_ID: Final = "docs-site-mermaid"
_TABLE_RE: Final = re.compile(r"<table>")
_TABLE_OPEN: Final = (
    '<div class="docs-site__table" tabindex="0" role="region" aria-label="Table {number}"><table>'
)
_TABLE_CLOSE: Final = "</table></div>"
# The id of the main part of a page, the target of the skip link. The id of a heading holds no
# period (`_slugify`), so no heading has this id.
_MAIN_ID: Final = "docs-site.main"
# The renderer and the check of the raw HTML tags read a page with the same options, except `html`.
# `alerts` makes a callout of a GitHub alert such as `> [!TIP]` (#11280).
_MARKDOWN_OPTIONS: Final = {"linkify": False, "typographer": False, "alerts": True}


@dataclass(frozen=True)
class _DocPage:
    rel_md: str
    url_key: str
    title: str
    section: str
    body_html: str
    excerpt: str


@dataclass(frozen=True)
class _LinkPreview:
    """The settings of `zensical.toml` that a search engine and a link preview show: the text
    `site_description`, the address `site_url` and the absolute URL `extra.og_image`. In GitHub
    Actions, the description of the repository replaces an absent `site_description`. Each other
    setting that is absent is an empty text."""

    description: str
    site_url: str
    image: str


def _normalize_repo_url(raw: str) -> str:
    text = raw.strip()
    if text.startswith("git@github.com:"):
        text = "https://github.com/" + text.removeprefix("git@github.com:")
    return text.removesuffix(".git").rstrip("/")


def _event_repository_description() -> str:
    """The description of the repository in the event file that GitHub Actions writes for each run,
    or an empty text outside a run (#11908)."""
    event_path = Path(os.environ.get(CONST_GITHUB_EVENT_PATH_ENV, ""))
    if not event_path.is_file():
        return ""
    event = json.loads(event_path.read_text(encoding="utf-8"))
    return str((event.get("repository") or {}).get("description") or "")


def _infer_repo_metadata(
    repo_root: Path, *, built_at: datetime, site_title: str | None, repo_url: str | None
) -> tuple[str, str, _LinkPreview, BuildData]:
    zensical_path = repo_root / CONST_DOCS_SITE_CONFIG_FILE
    zensical: dict[str, Any] = {}
    if zensical_path.is_file():
        raw = tomllib.loads(zensical_path.read_text(encoding="utf-8"))
        zensical = dict(raw.get("project", raw))

    preview = _LinkPreview(
        description=str(zensical.get("site_description") or _event_repository_description()),
        site_url=str(zensical.get("site_url") or ""),
        image=str((zensical.get("extra") or {}).get("og_image") or ""),
    )

    resolved_url = (repo_url or str(zensical.get("repo_url") or "")).strip()
    if not resolved_url:
        origin_res = run_subprocess(list(_GIT_ORIGIN), cwd=repo_root, local_read=True, quiet=True)
        if origin_res.returncode == 0 and origin_res.stdout.strip():
            resolved_url = _normalize_repo_url(origin_res.stdout)
    resolved_url = _normalize_repo_url(resolved_url) if resolved_url else ""

    resolved_title = (site_title or str(zensical.get("site_name") or "")).strip()
    if not resolved_title:
        resolved_title = resolved_url.rsplit("/", 1)[-1] if resolved_url else repo_root.name

    version = ""
    pyproject = repo_root / "pyproject.toml"
    pkg_json = repo_root / "package.json"
    ver_txt = repo_root / "version.txt"
    if pyproject.is_file():
        parsed = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        version = str((parsed.get("project") or {}).get("version") or "")
    elif pkg_json.is_file():
        version = str(json.loads(pkg_json.read_text(encoding="utf-8")).get("version") or "")
    elif ver_txt.is_file():
        version = ver_txt.read_text(encoding="utf-8").strip()

    git_res = run_subprocess(list(_GIT_SHOW), cwd=repo_root, local_read=True, quiet=True)
    if git_res.returncode == 0 and len(git_res.stdout.split()) >= 3:
        commit, short_commit, commit_date = git_res.stdout.split()[:3]
    else:
        commit = "0" * 40
        short_commit = "local"
        commit_date = built_at.astimezone(UTC).strftime("%Y-%m-%d")

    if not version:
        version = short_commit

    build = BuildData(
        version=version,
        commit=commit,
        short_commit=short_commit,
        commit_url=f"{resolved_url}/commit/{commit}" if resolved_url else "",
        commit_date=commit_date,
        built_at=built_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    return resolved_title, resolved_url, preview, build


def _discover_markdown_files(repo_root: Path) -> list[str]:
    found: list[str] = []
    for name in published_root_documents(repo_root):
        if (repo_root / name).is_file():
            found.append(name)
    docs_dir = repo_root / "docs"
    if docs_dir.is_dir():
        for path in sorted(docs_dir.rglob("*.md")):
            rel = path.relative_to(repo_root).as_posix()
            parts = path.relative_to(docs_dir).parts
            if parts and parts[0] in _UNPUBLISHED_DOCS:
                continue
            found.append(rel)
    return sorted(set(found))


def _md_to_url_key(rel_md: str) -> str:
    norm = posixpath.normpath(rel_md)
    base = posixpath.basename(norm)
    parent = posixpath.dirname(norm)
    if norm in {"README.md", "index.md"}:
        return ""
    if base in {"README.md", "index.md"}:
        return f"{parent}/"
    stem = norm.removesuffix(".md")
    return f"{stem}/"


def _slugify(text: str) -> str:
    clean = _SLUG_STRIP_RE.sub("", text.strip().lower())
    return _SLUG_SPACE_RE.sub("-", clean).strip("-") or "section"


def _inject_heading_ids(body_html: str) -> tuple[str, str]:
    seen: dict[str, int] = {}
    first_h1 = ""

    def _replace(match: re.Match[str]) -> str:
        nonlocal first_h1
        level, inner = match.group(1), match.group(2)
        plain = html.unescape(_TAG_RE.sub("", inner)).strip()
        if level == "1" and not first_h1:
            first_h1 = plain
        base_slug = _slugify(plain)
        count = seen.get(base_slug, 0)
        seen[base_slug] = count + 1
        slug = base_slug if count == 0 else f"{base_slug}-{count}"
        return f'<h{level} id="{html.escape(slug)}">{inner}</h{level}>'

    updated = _HEADING_RE.sub(_replace, body_html)
    return updated, first_h1


def _name_scroll_boxes(body_html: str) -> str:
    """Make each code block a screen panel and put each table in a scroll box. Give each box that
    scrolls a number in its name, so two boxes of a page do not have the same name."""
    code_blocks = count(1)
    tables = count(1)
    named = _CODE_BLOCK_RE.sub(
        lambda match: _CODE_BLOCK_OPEN.format(
            language=match.group(1) or "", number=next(code_blocks)
        ),
        body_html,
    )
    named = _TABLE_RE.sub(lambda _match: _TABLE_OPEN.format(number=next(tables)), named)
    return named.replace("</table>", _TABLE_CLOSE)


def _relative_href(from_key: str, to_key: str) -> str:
    depth = len([seg for seg in from_key.split("/") if seg])
    prefix = "../" * depth
    return f"{prefix}{to_key}" if to_key else (prefix or "./")


def _rewrite_internal_md_links(
    body_html: str,
    *,
    page_md: str,
    page_key: str,
    md_to_key: Mapping[str, str],
    repo_root: Path,
) -> str:
    """Change each relative `href` to a page of the site and each relative `src` of a picture that
    is a file of the repository to an address from the page key (#12263)."""

    def _sub(match: re.Match[str]) -> str:
        raw_href = match.group(1)
        parts = urlsplit(raw_href)
        if parts.scheme or parts.netloc or not parts.path or parts.path.startswith("/"):
            return match.group(0)
        resolved = posixpath.normpath(
            posixpath.join(posixpath.dirname(page_md), unquote(parts.path))
        )
        target_key = md_to_key.get(resolved)
        if target_key is None and resolved.endswith("/"):
            target_key = md_to_key.get(f"{resolved}index.md") or md_to_key.get(
                f"{resolved}README.md"
            )
        if target_key is None:
            return match.group(0)
        rel = _relative_href(page_key, target_key)
        frag = f"#{parts.fragment}" if parts.fragment else ""
        return f'href="{rel}{frag}"'

    def _sub_src(match: re.Match[str]) -> str:
        raw_src = match.group(1)
        parts = urlsplit(raw_src)
        if parts.scheme or parts.netloc or not parts.path or parts.path.startswith("/"):
            return match.group(0)
        resolved = posixpath.normpath(
            posixpath.join(posixpath.dirname(page_md), unquote(parts.path))
        )
        if not (repo_root / resolved).is_file():
            return match.group(0)
        return f'src="{_relative_href(page_key, resolved)}"'

    rewritten = _MD_LINK_RE.sub(_sub, body_html)
    return _MD_IMAGE_RE.sub(_sub_src, rewritten)


def _expand_nav_mapping(
    entry: Mapping[Any, Any], available: Sequence[str], pages_by_md: Mapping[str, _DocPage]
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for label, value in entry.items():
        if isinstance(value, str):
            parsed_url = urlsplit(value)
            if parsed_url.scheme and parsed_url.netloc:
                items.append({"label": str(label), "href": value, "external": True})
            elif value in pages_by_md:
                items.append(
                    {
                        "label": str(label),
                        "url_key": pages_by_md[value].url_key,
                        "external": False,
                    }
                )
        elif isinstance(value, list):
            children = _expand_nav_entries(value, available, pages_by_md)
            if children:
                items.append({"label": str(label), "children": children})
    return items


def _expand_nav_entries(
    entries: Sequence[Any], available: Sequence[str], pages_by_md: Mapping[str, _DocPage]
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for entry in entries:
        if isinstance(entry, str):
            for rel_md in available:
                if _glob_match(rel_md, entry):
                    pg = pages_by_md[rel_md]
                    items.append({"label": pg.title, "url_key": pg.url_key, "external": False})
        elif isinstance(entry, Mapping):
            items.extend(_expand_nav_mapping(entry, available, pages_by_md))
    return items


def _glob_match(path: str, pattern: str) -> bool:
    if "*" not in pattern:
        return path == pattern
    regex = "^" + re.escape(pattern).replace(r"\*", "[^/]+") + "$"
    return bool(re.match(regex, path))


def _build_nav_tree(
    repo_root: Path,
    pages_by_md: Mapping[str, _DocPage],
    *,
    project_review_url: str | None,
) -> list[dict[str, Any]]:
    available = sorted(pages_by_md)
    nav_path = repo_root / ".nav.yml"
    groups: list[dict[str, Any]] = []
    if nav_path.is_file():
        parsed = yaml.safe_load(nav_path.read_text(encoding="utf-8"))
        if isinstance(parsed, Mapping) and isinstance(parsed.get("nav"), list):
            groups = _expand_nav_entries(parsed["nav"], available, pages_by_md)
    if not groups:
        # The home page is the first entry: its key is empty, and it sorts before each name.
        root_items = [
            {"label": pages_by_md[p].title, "url_key": pages_by_md[p].url_key, "external": False}
            for p in sorted(available, key=lambda name: (pages_by_md[name].url_key != "", name))
            if "/" not in p
        ]
        doc_items = [
            {"label": pages_by_md[p].title, "url_key": pages_by_md[p].url_key, "external": False}
            for p in available
            if p.startswith("docs/")
        ]
        if root_items:
            groups.append({"label": "Overview", "children": root_items})
        if doc_items:
            groups.append({"label": "Documentation", "children": doc_items})

    # Ensure every published page is reachable in navigation.
    listed = _collect_nav_keys(groups)
    extras = [
        {"label": pg.title, "url_key": pg.url_key, "external": False}
        for pg in sorted(pages_by_md.values(), key=lambda p: p.url_key)
        if pg.url_key not in listed
    ]
    if extras:
        groups.append({"label": "Additional pages", "children": extras})

    if project_review_url and project_review_url.strip():
        groups.append(
            {"label": "Project review", "href": project_review_url.strip(), "external": True}
        )
    return groups


def _collect_nav_keys(nodes: Sequence[Mapping[str, Any]]) -> set[str]:
    keys: set[str] = set()
    for node in nodes:
        if "url_key" in node:
            keys.add(str(node["url_key"]))
        if "children" in node and isinstance(node["children"], list):
            keys |= _collect_nav_keys(node["children"])
    return keys


def _render_nav_html(nodes: Sequence[Mapping[str, Any]], *, current_key: str) -> str:
    parts: list[str] = ["<ul>"]
    for node in nodes:
        label = html.escape(str(node.get("label") or ""))
        if node.get("external") and node.get("href"):
            href = html.escape(str(node["href"]))
            parts.append(
                f'<li><a class="docs-site__nav-link" href="{href}" target="_blank" '
                f'rel="noopener noreferrer">{label} ↗</a></li>'
            )
        elif "children" in node:
            sub = _render_nav_html(node["children"], current_key=current_key)
            parts.append(f'<li><p class="docs-site__nav-group">{label}</p>{sub}</li>')
        elif "url_key" in node:
            target = str(node["url_key"])
            href = html.escape(_relative_href(current_key, target))
            aria = ' aria-current="page"' if target == current_key else ""
            parts.append(
                f'<li><a class="md-nav__link docs-site__nav-link" href="{href}"{aria}>'
                f"{label}</a></li>"
            )
    parts.append("</ul>")
    return "\n".join(parts)


def _has_pages(nav_tree: Sequence[Mapping[str, Any]]) -> bool:
    """True when the site has more than one page. A site with one page has no search field."""
    return len(_collect_nav_keys(nav_tree)) > 1


def _has_navigation(nav_tree: Sequence[Mapping[str, Any]]) -> bool:
    """True when the navigation leads to a second page or to a page of another site, such as the
    Project review. A site with one page and no such link has no navigation."""
    return _has_pages(nav_tree) or any(node.get("external") for node in nav_tree)


def _hot_key(label: str) -> str:
    """`label` as an item of the menu bar: its first letter is the hot key, between brackets that
    are decoration (docs/DESIGN.md, "Rules of the layer", terminal text)."""
    bracket = '<span class="phosphor-menu__bracket" aria-hidden="true">{}</span>'
    return (
        f"{bracket.format('[')}"
        f'<span class="phosphor-menu__key">{html.escape(label[:1])}</span>'
        f"{bracket.format(']')}{html.escape(label[1:])}"
    )


def _render_menu_html(*, site_title: str, repo_url: str, home_href: str, search_slot: str) -> str:
    """The menu bar of the phosphor layer: the brand, the search field, the theme switch and the
    link to the repository as the main action."""
    repo_item = (
        f'          <li><a class="phosphor-menu__item phosphor-menu__item--cta" '
        f'href="{html.escape(repo_url)}" target="_blank" rel="noopener noreferrer">'
        f"{_hot_key('GitHub')}</a></li>\n"
        if repo_url
        else ""
    )
    theme_buttons = "".join(
        f'<button type="button" data-theme-choice="{choice}" aria-pressed="{pressed}">'
        f"{label}</button>"
        for choice, label, pressed in (
            ("system", "System", "true"),
            ("light", "Light", "false"),
            ("dark", "Dark", "false"),
        )
    )
    return (
        '    <header class="phosphor-menu">\n'
        f'      <a class="phosphor-menu__brand" href="{home_href}">{html.escape(site_title)}'
        '<span class="phosphor-menu__cursor" aria-hidden="true"></span></a>\n'
        '      <nav aria-label="Primary">\n'
        '        <ul class="phosphor-menu__list">\n'
        f"{search_slot}"
        '          <li class="docs-site__theme"><div id="devops-theme-switcher" role="group" '
        f'aria-label="Color theme">{theme_buttons}</div></li>\n'
        f"{repo_item}"
        "        </ul>\n"
        "      </nav>\n"
        "    </header>\n"
    )


def _render_footer_html(*, repo_url: str, build: BuildData) -> str:
    """The build data, and an 88x31 button to the repository."""
    commit_html = (
        f'<a href="{html.escape(build.commit_url)}" target="_blank" rel="noopener noreferrer">'
        f"<code>{html.escape(build.short_commit)}</code></a>"
        if build.commit_url
        else f"<code>{html.escape(build.short_commit)}</code>"
    )
    source_button = (
        f'          <a class="phosphor-button-88x31" href="{html.escape(repo_url)}" '
        'target="_blank" rel="noopener noreferrer">'
        '<span class="phosphor-button-88x31__mark" aria-hidden="true">&lt;/&gt;</span>'
        '<span class="phosphor-button-88x31__text">view source</span></a>\n'
        if repo_url
        else ""
    )
    return (
        '        <footer class="docs-site__footer">\n'
        f"          <p>Version <code>{html.escape(build.version)}</code>&nbsp;· Commit {commit_html} "
        f"({html.escape(build.commit_date)})&nbsp;· Built {html.escape(build.built_at)}</p>\n"
        f"{source_button}"
        "        </footer>\n"
    )


def _full_title(title: str, site_title: str) -> str:
    """The title of a page and then the site title. A title that is the site title, or that starts
    or ends with it as a word, already names the site and stays as it is (#11280)."""
    names_the_site = (
        title == site_title
        or title.startswith(f"{site_title} ")
        or title.endswith(f" {site_title}")
    )
    return title if names_the_site else f"{title} — {site_title}"


def _render_preview_tags(*, full_title: str, url_key: str, preview: _LinkPreview) -> str:
    """The description of a page and its Open Graph tags. A tag with no value is left out."""
    page_url = f"{preview.site_url.rstrip('/')}/{quote(url_key)}" if preview.site_url else ""
    tags = (
        ("name", "description", preview.description),
        ("property", "og:type", "website"),
        ("property", "og:title", full_title),
        ("property", "og:description", preview.description),
        ("property", "og:url", page_url),
        ("property", "og:image", preview.image),
        ("name", "twitter:card", "summary_large_image" if preview.image else "summary"),
    )
    return "".join(
        f'  <meta {attribute}="{name}" content="{html.escape(value)}">\n'
        for attribute, name, value in tags
        if value
    )


def _render_page_html(
    page: _DocPage,
    *,
    site_title: str,
    repo_url: str,
    preview: _LinkPreview,
    build: BuildData,
    nav_tree: Sequence[Mapping[str, Any]],
    with_mermaid: bool,
) -> str:
    depth = len([seg for seg in page.url_key.split("/") if seg])
    root_prefix = "../" * depth
    css_href = html.escape(f"{root_prefix}assets/{UI_CSS_REL_PATH}")
    design_href = html.escape(f"{root_prefix}assets/{DESIGN_CSS_REL_PATH}")
    fonts_href = html.escape(f"{root_prefix}assets/{FONTS_CSS_REL_PATH}")
    icon_href = html.escape(f"{root_prefix}assets/{ICON_SVG_REL_PATH}")
    js_src = html.escape(f"{root_prefix}assets/{UI_JS_REL_PATH}")
    search_url = html.escape(f"{root_prefix}search-index.json")
    home_href = html.escape(root_prefix or "./")
    full_title = _full_title(page.title, site_title)
    with_navigation = _has_navigation(nav_tree)
    search_slot = (
        f'          <li class="docs-site__search"><div id="devops-docs-search" '
        f'data-search-index="{search_url}" data-root-prefix="{html.escape(root_prefix)}">'
        "</div></li>\n"
        if _has_pages(nav_tree)
        else ""
    )
    nav_html = (
        '      <nav class="docs-site__nav" aria-label="Documentation navigation">\n'
        f"{_render_nav_html(nav_tree, current_key=page.url_key)}\n"
        "      </nav>\n"
        if with_navigation
        else ""
    )
    page_class = "docs-site__page" if with_navigation else "docs-site__page docs-site__page--single"
    # The library comes after the bundle, so the theme and the search field do not wait for it.
    mermaid_script = (
        f'  <script defer id="{_MERMAID_SCRIPT_ID}" '
        f'src="{html.escape(f"{root_prefix}{_MERMAID_JS}")}"></script>\n'
        if with_mermaid and _MERMAID_CODE in page.body_html
        else ""
    )
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        '  <meta name="color-scheme" content="light dark">\n'
        f'  <meta name="{BUILD_COMMIT_META}" content="{html.escape(build.commit)}">\n'
        f'  <link rel="icon" type="image/svg+xml" href="{icon_href}">\n'
        f"  <title>{html.escape(full_title)}</title>\n"
        f"{_render_preview_tags(full_title=full_title, url_key=page.url_key, preview=preview)}"
        f'  <link rel="stylesheet" href="{fonts_href}">\n'
        f'  <link rel="stylesheet" href="{css_href}">\n'
        f'  <link rel="stylesheet" href="{design_href}">\n'
        "</head>\n"
        '<body class="docs-site">\n'
        f'  <div id="devops-ui-root" data-ui-mode="docs" class="{page_class}">\n'
        f'    <a class="docs-site__skip" href="#{_MAIN_ID}">Skip to the text</a>\n'
        f"{_render_menu_html(site_title=site_title, repo_url=repo_url, home_href=home_href, search_slot=search_slot)}"
        '    <div class="docs-site__grid">\n'
        f"{nav_html}"
        f'      <main id="{_MAIN_ID}" class="docs-site__main">\n'
        '        <header class="phosphor-rule">\n'
        '          <p class="phosphor-rule__kicker" aria-hidden="true">'
        f'<span class="phosphor-rule__prompt">$</span> cat {html.escape(page.rel_md)}</p>\n'
        "        </header>\n"
        '        <article class="docs-site__prose">\n'
        f"          {page.body_html}\n"
        "        </article>\n"
        f"{_render_footer_html(repo_url=repo_url, build=build)}"
        "      </main>\n"
        "    </div>\n"
        "  </div>\n"
        f'  <script defer src="{js_src}"></script>\n'
        f"{mermaid_script}"
        "</body>\n"
        "</html>\n"
    )


def _write_site_outputs(
    site_dir: Path,
    pages_by_md: Mapping[str, _DocPage],
    *,
    site_title: str,
    repo_url: str,
    preview: _LinkPreview,
    build: BuildData,
    nav_tree: Sequence[Mapping[str, Any]],
    home_page: _DocPage | None = None,
) -> None:
    """Copy shared Vue/Hummingbird assets and emit HTML pages, search index, and .nojekyll."""
    with_mermaid = (site_dir / _MERMAID_JS).is_file()
    for asset in shared_assets():
        if asset.rel_key in {UI_CSS_REL_PATH, UI_JS_REL_PATH}:
            dest = site_dir / "assets" / asset.rel_key
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(asset.local_path, dest)

    design_css = site_dir / "assets" / DESIGN_CSS_REL_PATH
    design_css.parent.mkdir(parents=True, exist_ok=True)
    design_css.write_text(docs_site_css(), encoding="utf-8")

    fonts_css = site_dir / "assets" / FONTS_CSS_REL_PATH
    fonts_css.parent.mkdir(parents=True, exist_ok=True)
    fonts_css.write_text(export_text(FONT_CSS_FILE), encoding="utf-8")
    fonts_dir = fonts_css.parent / FONT_DIR
    fonts_dir.mkdir(parents=True, exist_ok=True)
    for font_name in FONT_FILES:
        (fonts_dir / font_name).write_bytes(export_bytes(f"{FONT_DIR}/{font_name}"))

    icon_svg = site_dir / "assets" / ICON_SVG_REL_PATH
    icon_svg.parent.mkdir(parents=True, exist_ok=True)
    icon_svg.write_text(_ICON_SVG, encoding="utf-8")

    search_entries: list[dict[str, str]] = []
    ordered_pages = sorted(pages_by_md.values(), key=lambda p: p.url_key)
    for page in ordered_pages:
        out_file = (
            site_dir / "index.html"
            if page.url_key == ""
            else site_dir / page.url_key / "index.html"
        )
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(
            _render_page_html(
                page,
                site_title=site_title,
                repo_url=repo_url,
                preview=preview,
                build=build,
                nav_tree=nav_tree,
                with_mermaid=with_mermaid,
            ),
            encoding="utf-8",
        )
        search_entries.append(
            {
                "title": page.title,
                "section": page.section,
                "href": page.url_key,
                "excerpt": page.excerpt,
            }
        )

    (site_dir / "search-index.json").write_text(
        json.dumps(search_entries, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    (site_dir / ".nojekyll").write_text("", encoding="utf-8")

    # Guarantee an index.html at site root even if a repo has no README.md.
    if not (site_dir / "index.html").is_file() and home_page is not None:
        (site_dir / "index.html").write_text(
            _render_page_html(
                home_page,
                site_title=site_title,
                repo_url=repo_url,
                preview=preview,
                build=build,
                nav_tree=nav_tree,
                with_mermaid=with_mermaid,
            ),
            encoding="utf-8",
        )


def _code_span_ranges(text: str) -> list[tuple[int, int]]:
    """The `(start, end)` offset of each backtick code span of the raw source `text`."""
    ranges: list[tuple[int, int]] = []
    pos = 0
    while (opening := _BACKTICK_RUN_RE.search(text, pos)) is not None:
        fence = opening.group(0)
        pos = opening.end()
        if _escaped_at(text, opening.start()):
            continue
        closer = re.compile(rf"(?<!`){fence}(?!`)").search(text, pos)
        if closer is not None:
            ranges.append((opening.start(), closer.end()))
            pos = closer.end()
    return ranges


def _escaped_at(text: str, index: int) -> bool:
    """Whether an odd number of backslashes precedes `index`, and so escapes that character."""
    count = 0
    while index - count > 0 and text[index - count - 1] == "\\":
        count += 1
    return count % 2 == 1


def _in_code_span(index: int, ranges: Sequence[tuple[int, int]]) -> bool:
    """Whether `index` of the source is inside one of the code spans of `ranges`."""
    return any(start <= index < end for start, end in ranges)


def _next_tag_offset(
    text: str, tag: str, start: int, code_ranges: Sequence[tuple[int, int]]
) -> int | None:
    """The offset of the next `tag` at or after `start` that no backslash escapes and that is
    outside the code spans of `code_ranges`."""
    index = text.find(tag, start)
    while index != -1:
        if not _escaped_at(text, index) and not _in_code_span(index, code_ranges):
            return index
        index = text.find(tag, index + 1)
    return None


def _inline_raw_html(page: str, first_line: int, token: Token) -> list[RawHtmlTag]:
    """The raw HTML tags of one inline token, at the source line of each tag."""
    source = token.content
    code_ranges = _code_span_ranges(source)
    findings: list[RawHtmlTag] = []
    cursor = 0
    for child in token.children or []:
        if child.type != "html_inline" or not _TAG_START_RE.match(child.content):
            continue
        offset = _next_tag_offset(source, child.content, cursor, code_ranges)
        if offset is None:
            continue
        cursor = offset + len(child.content)
        line = first_line + source.count("\n", 0, offset)
        findings.append(RawHtmlTag(page=page, line=line, tag=child.content))
    return findings


def _html_block_tag(token: Token) -> str:
    """The first line of an HTML block token when it starts an HTML tag, else `""`."""
    lines = token.content.splitlines()
    first = lines[0].strip() if lines else ""
    return first if _TAG_START_RE.match(first) else ""


def _block_raw_html(page: str, token: Token) -> list[RawHtmlTag]:
    """The raw HTML tags of one block token."""
    if token.map is None:
        return []
    if token.type == "html_block":
        tag = _html_block_tag(token)
        return [RawHtmlTag(page=page, line=token.map[0] + 1, tag=tag)] if tag else []
    if token.type == "inline":
        return _inline_raw_html(page, token.map[0] + 1, token)
    return []


def _raw_html_tags(pages_dir: Path, md_files: Sequence[str]) -> list[RawHtmlTag]:
    """The raw HTML tags of the pages that the Vue renderer shows as text, in page order.

    The tokenizer has the same options as the parser of the renderer, which reads raw HTML with
    `html: True` and gives no text for a comment. The renderer escapes each tag that is no comment
    with its two render rules. A tag in a code span or a code block gives no finding (#10979), and
    a comment gives no finding either (#12263).
    """
    tokenizer = MarkdownIt("gfm-like", {**_MARKDOWN_OPTIONS, "html": True})
    findings: list[RawHtmlTag] = []
    for rel_md in md_files:
        text = (pages_dir / rel_md).read_text(encoding="utf-8")
        for token in tokenizer.parse(text):
            findings.extend(_block_raw_html(rel_md, token))
    return findings


def _raise_on_raw_html(raw_html: Sequence[RawHtmlTag]) -> None:
    """Raise `DocsSiteError` that names the page and the line of each raw HTML tag."""
    if not raw_html:
        return
    findings = ", ".join(f"{item.page}:{item.line}" for item in raw_html)
    raise DocsSiteError(
        MESSAGES.docs.site_raw_html_defects.format(findings=findings),
        details={"raw_html": [item.model_dump() for item in raw_html]},
    )


def _strip_html_comments(text: str) -> str:
    """`text` with each HTML comment removed. A `<!--` with no `-->` stays (#12263)."""
    return _HTML_COMMENT_RE.sub("", text)


def _render_html_block(self: Any, tokens: Sequence[Token], idx: int, *_args: Any) -> str:
    """No text for an HTML comment, and the escaped text in a paragraph for other raw HTML."""
    text = _strip_html_comments(tokens[idx].content).strip()
    return f"<p>{html.escape(text)}</p>" if text else ""


def _render_html_inline(self: Any, tokens: Sequence[Token], idx: int, *_args: Any) -> str:
    """No text for an HTML comment, and the escaped text for other raw HTML of a line."""
    return html.escape(_strip_html_comments(tokens[idx].content))


def _markdown_renderer() -> MarkdownIt:
    """The parser of the renderer: the options of the raw HTML check, so both read a comment the
    same way, and two render rules that drop an HTML comment and escape each other raw HTML tag
    (#12263)."""
    renderer = MarkdownIt("gfm-like", {**_MARKDOWN_OPTIONS, "html": True})
    renderer.add_render_rule("html_block", _render_html_block)
    renderer.add_render_rule("html_inline", _render_html_inline)
    return renderer


def _render_page_article(
    text: str,
    *,
    rel_md: str,
    page_key: str,
    md_to_key: Mapping[str, str],
    repo_root: Path,
    renderer: MarkdownIt,
) -> tuple[str, str]:
    """The body of one page and its first `h1` title, from the page text and the page key."""
    rendered_html = renderer.render(text)
    rendered_html, first_h1 = _inject_heading_ids(rendered_html)
    rendered_html = _name_scroll_boxes(rendered_html)
    rendered_html = _rewrite_internal_md_links(
        rendered_html,
        page_md=rel_md,
        page_key=page_key,
        md_to_key=md_to_key,
        repo_root=repo_root,
    )
    return rendered_html, first_h1


def _render_markdown_pages(
    pages_dir: Path, md_files: Sequence[str], *, site_title: str, repo_root: Path
) -> dict[str, _DocPage]:
    md_to_key = {rel_md: _md_to_url_key(rel_md) for rel_md in md_files}
    renderer = _markdown_renderer()
    pages_by_md: dict[str, _DocPage] = {}
    for rel_md in md_files:
        src_text = (pages_dir / rel_md).read_text(encoding="utf-8")
        page_key = md_to_key[rel_md]
        rendered_html, first_h1 = _render_page_article(
            src_text,
            rel_md=rel_md,
            page_key=page_key,
            md_to_key=md_to_key,
            repo_root=repo_root,
            renderer=renderer,
        )
        fallback_title = Path(rel_md).stem.replace("_", " ").replace("-", " ").title()
        title = first_h1 or (site_title if page_key == "" else fallback_title)
        section = (
            "Home"
            if page_key == ""
            else (rel_md.split("/", 1)[0].title() if "/" in rel_md else "Project")
        )
        plain = " ".join(html.unescape(_TAG_RE.sub(" ", rendered_html)).split())
        pages_by_md[rel_md] = _DocPage(
            rel_md=rel_md,
            url_key=page_key,
            title=title,
            section=section,
            body_html=rendered_html,
            excerpt=plain[:220],
        )
    return pages_by_md


def _render_home_page(
    pages_dir: Path,
    pages_by_md: Mapping[str, _DocPage],
    *,
    site_title: str,
    repo_root: Path,
) -> _DocPage | None:
    """The home page of a repository with no home document: the first page rendered with the empty
    page key, so each relative address of that page resolves from the root of the site (#12263).
    `None` when a page holds the empty key."""
    if any(page.url_key == "" for page in pages_by_md.values()):
        return None
    first_page = min(pages_by_md.values(), key=lambda page: page.url_key)
    md_to_key = {rel_md: page.url_key for rel_md, page in pages_by_md.items()}
    text = (pages_dir / first_page.rel_md).read_text(encoding="utf-8")
    body_html, _first_h1 = _render_page_article(
        text,
        rel_md=first_page.rel_md,
        page_key="",
        md_to_key=md_to_key,
        repo_root=repo_root,
        renderer=_markdown_renderer(),
    )
    return _DocPage(
        rel_md=first_page.rel_md,
        url_key="",
        title=site_title,
        section="Home",
        body_html=body_html,
        excerpt=first_page.excerpt,
    )


def build_vue_docs_site(
    repo_root: Path,
    *,
    output_dir: Path | None = None,
    strict: bool = False,
    built_at: datetime | None = None,
    project_review_url: str | None = None,
    site_title: str | None = None,
    repo_url: str | None = None,
) -> SiteBuildReport:
    """Build a static Vue 3 + Hummingbird + OpenUI GitHub Pages site for any repository."""
    now = built_at or datetime.now(UTC)
    resolved_title, resolved_url, preview, build = _infer_repo_metadata(
        repo_root, built_at=now, site_title=site_title, repo_url=repo_url
    )
    md_files = _discover_markdown_files(repo_root)
    if not md_files:
        raise DocsSiteError(
            f"No Markdown documents found under {repo_root}.", details={"root": str(repo_root)}
        )

    stage_root = resolve_store_path("site-src", start_path=repo_root)
    pages_dir = stage_root / "pages"
    site_dir = output_dir.resolve() if output_dir is not None else (stage_root / "site")
    for folder in (pages_dir, site_dir):
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True, exist_ok=True)

    for rel_md in md_files:
        dst = pages_dir / rel_md
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo_root / rel_md, dst)

    rewritten_links = 0
    if resolved_url:
        published = frozenset(md_files)
        links = _GitHubLinks(resolved_url, build.commit, repo_root, published)
        finder = _LinkFinder()
        rewritten_links = sum(
            _rewrite_page(pages_dir / rel_md, pages_dir, finder, links) for rel_md in md_files
        )

    raw_html = _raw_html_tags(pages_dir, md_files)
    if strict:
        _raise_on_raw_html(raw_html)

    _write_mermaid(repo_root, stage_root / _STAGED_LIBRARIES, site_dir)
    pages_by_md = _render_markdown_pages(
        pages_dir, md_files, site_title=resolved_title, repo_root=repo_root
    )
    home_page = _render_home_page(
        pages_dir, pages_by_md, site_title=resolved_title, repo_root=repo_root
    )
    nav_tree = _build_nav_tree(repo_root, pages_by_md, project_review_url=project_review_url)
    _write_site_outputs(
        site_dir,
        pages_by_md,
        site_title=resolved_title,
        repo_url=resolved_url,
        preview=preview,
        build=build,
        nav_tree=nav_tree,
        home_page=home_page,
    )

    all_built = built_pages(site_dir)
    nav_keys = _collect_nav_keys(nav_tree)
    outside_nav = [p for p in all_built if p not in nav_keys and p != ""]
    defects = SiteDefects(outside_nav=outside_nav, without_build_commit=[], raw_html=raw_html)
    if strict and (defects.outside_nav or defects.without_build_commit):
        raise DocsSiteError(
            f"Built Vue docs site has defects: outside_nav={defects.outside_nav}",
            details=defects.model_dump(),
        )

    staged = StagedSite(
        config_file=stage_root / "vue-site.json",
        pages_dir=pages_dir,
        site_dir=site_dir,
        pages=len(md_files),
        rewritten_links=rewritten_links,
    )
    return SiteBuildReport(
        build=build,
        staged=staged,
        built_pages=len(all_built),
        defects=defects,
    )
