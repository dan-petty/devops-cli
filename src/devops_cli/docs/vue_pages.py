"""Vue 3 + Hummingbird + OpenUI static GitHub Pages generator for any repository (#10096)."""

from __future__ import annotations

import html
import json
import os
import posixpath
import re
import shutil
import tomllib
import unicodedata
from collections.abc import Container, Mapping, MutableMapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from functools import partial
from itertools import count
from pathlib import Path
from typing import Any, Final, NamedTuple
from urllib.parse import quote, unquote, urlsplit

import httpx2
import yaml
from markdown_it import MarkdownIt
from markdown_it.rules_block import StateBlock
from markdown_it.token import Token
from mdit_py_plugins.front_matter import front_matter_plugin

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
    AGENT_DOCUMENTS,
    BUILD_COMMIT_META,
    BuildData,
    MalformedLink,
    MissingAnchor,
    RawHtmlTag,
    SiteBuildReport,
    SiteDefects,
    StagedSite,
    _GitHubLinks,
    _LinkFinder,
    _published_paths,
    _rewrite_page,
    _split_destination,
    _write_mermaid,
    built_pages,
    published_root_documents,
)
from devops_cli.exceptions.validation import DocsSiteError
from devops_cli.k8s.app_sources import normalize_git_url
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.project_review.assets import (
    UI_CSS_REL_PATH,
    UI_JS_REL_PATH,
    shared_assets,
)

_UNPUBLISHED_DOCS: Final = frozenset({"agent"})
# The picture files that a site can hold. An SVG file can run a script at its own address.
_PICTURE_SUFFIXES: Final = frozenset({".avif", ".jpeg", ".jpg", ".png", ".webp"})
_BUG_FORM: Final = Path(".github/ISSUE_TEMPLATE/bug_report.yml")
_HEADING_RE: Final = re.compile(r"<h([1-6])>(.*?)</h\1>", re.DOTALL)
_TAG_RE: Final = re.compile(r"<[^>]+>")
# A raw HTML tag starts with the name of an element, as the HTML block and inline rules of
# CommonMark read it. A comment, a processing instruction, a declaration and CDATA are no tag
# (#10979); the docs generator and the synced-block tools write comments as markers.
_TAG_START_RE: Final = re.compile(r"^</?[A-Za-z]")
_BACKTICK_RUN_RE: Final = re.compile(r"`+")
# The Unicode categories that GitHub drops from a heading id (#12299). `github-slugger` 2.0.0
# drops `No`, `Pd` except `-`, `Pe`, `Pf`, `Pi`, `Po`, `Ps`, each `S*`, `Cc`, `Cf`, `Cn`, `Co` and
# each `Z*` except the space. Combining marks (`M*`) and `_` stay, and no text is trimmed. So a
# punctuation character between two spaces leaves two hyphens (#12223).
_SLUG_DROP_CATEGORIES: Final = frozenset(
    {"No", "Pd", "Pe", "Pf", "Pi", "Po", "Ps", "Cc", "Cf", "Cn", "Co"}
)
# The two characters of the dropped categories that GitHub keeps: the space and the hyphen.
_SLUG_KEPT_CHARACTERS: Final = frozenset({" ", "-"})
# A comment of CommonMark: `<!--` with the text up to and including its `-->`. A `<!--` with no
# `-->` is no comment and stays (#12263).
_HTML_COMMENT_RE: Final = re.compile(r"<!--.*?-->", re.DOTALL)
# The comments and the raw HTML tags of an HTML block, in source order (#12296). A tag can stop at
# the end of its line with no `>`, and a comment in an attribute is a part of its tag.
_BLOCK_HTML_RE: Final = re.compile(
    rf"{_HTML_COMMENT_RE.pattern}"
    r"|(?P<tag></?[A-Za-z](?:[^>\"'\n]|\"[^\"\n]*\"|'[^'\n]*')*>?)",
    re.DOTALL,
)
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
# The one form of raw HTML that a page can hold: the picture pair of rule D3 of docs/DESIGN.md
# (#12139). GitHub reads the same four lines.
_PICTURE_PAIR_RE: Final = re.compile(
    r"<picture>\n"
    r' *<source media="\(prefers-color-scheme: dark\)" srcset="(?P<dark>[^"\s,]+)">\n'
    r' *<img src="(?P<light>[^"\s]+)" width="(?P<width>\d+)" height="(?P<height>\d+)"'
    r' alt="(?P<alt>[^"\n]+)">\n'
    r" *</picture> *"
)
_PICTURE_PAIR_LINES: Final = 4
_PICTURE_PAIR: Final = "picture_pair"
# The page that GitHub Pages gives for each address that the site does not hold (#12142).
_NOT_FOUND_PAGE: Final = "404.html"
_NOT_FOUND_TITLE: Final = "404: no such page"
# An empty base with a dashed outline (rule D8 of docs/DESIGN.md): the page is not there.
_NOT_FOUND_ART: Final = (
    '<svg class="phosphor-hero__art docs-site__empty" viewBox="0 0 160 100" aria-hidden="true">'
    '<path stroke-dasharray="6 5" d="M80 6 154 43 80 80 6 43Z"/>'
    '<path stroke-dasharray="6 5" d="M6 43V57L80 94 154 57V43"/></svg>'
)


@dataclass(frozen=True)
class _PicturePair:
    """The picture of each theme, as a repository path, with the size and the text of both."""

    light: str
    dark: str
    width: str
    height: str
    alt: str


@dataclass(frozen=True)
class _DocPage:
    rel_md: str
    url_key: str
    title: str
    section: str
    body_html: str
    excerpt: str
    heading_ids: frozenset[str] = frozenset()
    pictures: tuple[_PicturePair, ...] = ()


@dataclass(frozen=True)
class _LinkPreview:
    """The settings of `zensical.toml` that a search engine and a link preview show: the text
    `site_description`, the address `site_url` and the absolute URL `extra.og_image`. In GitHub
    Actions, the description of the repository replaces an absent `site_description`. The address
    that GitHub Pages gives the repository replaces an absent `site_url`, and the light picture of
    the home page replaces an absent image. Each other value that is absent is an empty text."""

    description: str
    site_url: str
    image: str
    image_alt: str = ""

    def address(self, url_key: str) -> str:
        """The absolute address of a page or a file of the site, or an empty text."""
        return f"{self.site_url}{quote(url_key)}" if self.site_url else ""


def _normalize_repo_url(raw: str) -> str:
    return normalize_git_url(raw)


def _pages_address(repo_url: str) -> str:
    """The address that GitHub Pages gives the site of a repository that has no custom domain, or an
    empty text for a repository of another host."""
    parts = urlsplit(repo_url)
    owner, _, name = parts.path.strip("/").partition("/")
    if parts.netloc != "github.com" or not name:
        return ""
    host = f"{owner.lower()}.github.io"
    path = "/" if name.lower() == host else f"/{name}/"
    return str(httpx2.URL(scheme="https", host=host, path=path))


def _site_address(settings: Mapping[str, Any], repo_url: str) -> str:
    """The address of the home page of the site with a `/` at its end, or an empty text."""
    address = str(settings.get("site_url") or _pages_address(repo_url))
    if not address:
        return ""
    parts = urlsplit(address)
    if not (parts.scheme and parts.netloc):
        raise DocsSiteError(MESSAGES.docs.site_address_defect.format(address=address))
    return f"{address.rstrip('/')}/"


def _report_address(repo_root: Path, repo_url: str) -> str:
    """The address that opens a new issue of the repository, up to the text that it fills in, or an
    empty text for no repository. A repository with forms can refuse a blank issue. GitHub fills a
    field of a form by its `id`, so the text goes to the first text area of the bug form."""
    if not repo_url:
        return ""
    form = repo_root / _BUG_FORM
    parsed = yaml.safe_load(form.read_text(encoding="utf-8")) if form.is_file() else None
    fields = (parsed.get("body") or []) if isinstance(parsed, Mapping) else []
    areas = [item["id"] for item in fields if item.get("type") == "textarea" and "id" in item]
    query = f"template={form.name}&{areas[0]}" if areas else "body"
    return f"{repo_url}/issues/new?{query}="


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

    resolved_url = (repo_url or str(zensical.get("repo_url") or "")).strip()
    if not resolved_url:
        origin_res = run_subprocess(list(_GIT_ORIGIN), cwd=repo_root, local_read=True, quiet=True)
        if origin_res.returncode == 0 and origin_res.stdout.strip():
            resolved_url = _normalize_repo_url(origin_res.stdout)
    resolved_url = _normalize_repo_url(resolved_url) if resolved_url else ""

    site_url = _site_address(zensical, resolved_url)
    preview = _LinkPreview(
        description=str(zensical.get("site_description") or _event_repository_description()),
        site_url=site_url,
        image=str((zensical.get("extra") or {}).get("og_image") or ""),
    )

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
            if parts[0] in _UNPUBLISHED_DOCS or path.name in AGENT_DOCUMENTS:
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
    """The id that GitHub gives the heading text (`github-slugger` 2.0.0, #12299)."""
    kept = "".join(
        char for char in text.lower() if char in _SLUG_KEPT_CHARACTERS or _slug_keeps_unlisted(char)
    )
    return kept.replace(" ", "-") or "section"


def _slug_keeps_unlisted(char: str) -> bool:
    """Whether GitHub keeps `char` when it is not one of the two kept characters."""
    category = unicodedata.category(char)
    return category not in _SLUG_DROP_CATEGORIES and category[0] not in {"S", "Z"}


def _inject_heading_ids(body_html: str) -> tuple[str, str, frozenset[str]]:
    """The HTML with an id on each heading, the text of the first level-1 heading, and the ids."""
    seen: dict[str, int] = {}
    written: set[str] = set()
    first_h1 = ""

    def _replace(match: re.Match[str]) -> str:
        nonlocal first_h1
        level, inner = match.group(1), match.group(2)
        plain = html.unescape(_TAG_RE.sub("", inner))
        if level == "1" and not first_h1:
            first_h1 = plain.strip()
        base_slug = _slugify(plain)
        count = seen.get(base_slug, 0)
        seen[base_slug] = count + 1
        slug = base_slug if count == 0 else f"{base_slug}-{count}"
        written.add(slug)
        return f'<h{level} id="{html.escape(slug)}">{inner}</h{level}>'

    updated = _HEADING_RE.sub(_replace, body_html)
    return updated, first_h1, frozenset(written)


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


def _address_links(
    tokens: Sequence[Token], *, page_md: str, page_key: str, md_to_key: Mapping[str, str]
) -> None:
    """Give each link that is a page of the site its address from the page key (#12293).

    The address goes into the token, so the renderer escapes it as each other attribute. The path
    is percent-encoded, as `_address_images` writes the address of an image, and the fragment
    stays as the source writes it (#12299). A link with a host that `urlsplit` rejects, a link
    with a scheme, a link to no page of the site and an absolute path stay as they are."""
    for token in tokens:
        for link in token.children or ():
            parts = _split_destination(str(link.attrs.get("href", "")))
            if link.type != "link_open" or parts is None:
                continue
            if parts.scheme or parts.netloc or not parts.path or parts.path.startswith("/"):
                continue
            target = _link_target_md(page_md, parts.path, md_to_key)
            if target is None:
                continue
            rel = _relative_href(page_key, md_to_key[target])
            frag = f"#{parts.fragment}" if parts.fragment else ""
            link.attrs["href"] = f"{quote(rel)}{frag}"


def _address_images(
    tokens: Sequence[Token], *, page_md: str, page_key: str, repo_root: Path
) -> None:
    """Give each image that is a file of the repository its address from the page key (#12263).

    The address goes into the token, so the renderer escapes it as each other attribute."""
    for token in tokens:
        for image in token.children or ():
            parts = _split_destination(str(image.attrs.get("src", "")))
            if image.type != "image" or parts is None or parts.scheme or parts.netloc:
                continue
            if not parts.path:
                continue
            file = posixpath.normpath(
                posixpath.join(posixpath.dirname(page_md), unquote(parts.path))
            )
            if not file.startswith(("/", "../")) and (repo_root / file).is_file():
                address = parts._replace(path=quote(_relative_href(page_key, file)))
                image.attrs["src"] = address.geturl()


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


def _render_nav_html(
    nodes: Sequence[Mapping[str, Any]], *, current_key: str, root_prefix: str
) -> str:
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
            sub = _render_nav_html(
                node["children"], current_key=current_key, root_prefix=root_prefix
            )
            parts.append(f'<li><p class="docs-site__nav-group">{label}</p>{sub}</li>')
        elif "url_key" in node:
            target = str(node["url_key"])
            href = html.escape(f"{root_prefix}{target}" or "./")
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


def _render_footer_html(
    *, repo_url: str, report_url: str, build: BuildData, page_address: str
) -> str:
    """The build data, a link to report a mistake on the page `page_address` (rule P7 of
    docs/DESIGN.md), and an 88x31 button to the repository."""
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
    report_href = html.escape(f"{report_url}{quote(f'Page: {page_address}', safe='')}")
    report_html = (
        f'          <p><a class="docs-site__report" href="{report_href}" '
        'target="_blank" rel="noopener noreferrer">Report a mistake</a></p>\n'
        if report_url and page_address
        else ""
    )
    return (
        '        <footer class="docs-site__footer">\n'
        f"          <p>Version <code>{html.escape(build.version)}</code>&nbsp;· Commit {commit_html} "
        f"({html.escape(build.commit_date)})&nbsp;· Built {html.escape(build.built_at)}</p>\n"
        f"{report_html}"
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
    tags = (
        ("name", "description", preview.description),
        ("property", "og:type", "website"),
        ("property", "og:title", full_title),
        ("property", "og:description", preview.description),
        ("property", "og:url", preview.address(url_key)),
        ("property", "og:image", preview.image),
        ("property", "og:image:alt", preview.image_alt),
        ("name", "twitter:card", "summary_large_image" if preview.image else "summary"),
    )
    return "".join(
        f'  <meta {attribute}="{name}" content="{html.escape(value)}">\n'
        for attribute, name, value in tags
        if value
    )


def _render_document_html(page: _DocPage) -> str:
    """The main part of a page: the section rule with the path of the document, and its text."""
    return (
        '        <header class="phosphor-rule">\n'
        '          <p class="phosphor-rule__kicker" aria-hidden="true">'
        f'<span class="phosphor-rule__prompt">$</span> cat {html.escape(page.rel_md)}</p>\n'
        "        </header>\n"
        '        <article class="docs-site__prose">\n'
        f"          {page.body_html}\n"
        "        </article>\n"
    )


def _render_not_found_html(*, site_title: str, home_href: str) -> str:
    """The main part of the 404 page, in the frame of the phosphor layer."""
    return (
        '        <div class="phosphor-not-found">\n'
        '          <div class="phosphor-rule"><p class="phosphor-rule__kicker" aria-hidden="true">'
        '<span class="phosphor-rule__prompt">$</span> cat page.md</p></div>\n'
        '          <div class="phosphor-screen">\n'
        f"            {_NOT_FOUND_ART}\n"
        f"            <h1>{_NOT_FOUND_TITLE}</h1>\n"
        "            <p>The site has no page at this address. Go to the home page and start "
        "there.</p>\n"
        f'            <p><a class="phosphor-button" href="{html.escape(home_href)}">'
        '<span class="phosphor-button__prompt" aria-hidden="true">$</span> '
        f"Home page of {html.escape(site_title)}</a></p>\n"
        "          </div>\n"
        "        </div>\n"
    )


def _render_page_html(
    page: _DocPage,
    *,
    site_title: str,
    repo_url: str,
    report_url: str,
    preview: _LinkPreview,
    build: BuildData,
    nav_tree: Sequence[Mapping[str, Any]],
    with_mermaid: bool,
) -> str:
    if page.url_key == _NOT_FOUND_PAGE:
        # GitHub Pages gives this one page for a missing address of each depth, so its links start at
        # the root of the host. The missing address is a text that the reader entered, so the page
        # has no link that holds it.
        root_prefix = f"/{urlsplit(preview.site_url).path.lstrip('/')}"
        main_html = _render_not_found_html(site_title=site_title, home_href=root_prefix)
        page_address = ""
    else:
        root_prefix = "../" * len([seg for seg in page.url_key.split("/") if seg])
        main_html = _render_document_html(page)
        page_address = preview.address(page.url_key)
    footer_html = _render_footer_html(
        repo_url=repo_url, report_url=report_url, build=build, page_address=page_address
    )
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
        f"{_render_nav_html(nav_tree, current_key=page.url_key, root_prefix=root_prefix)}\n"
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
        f"{main_html}"
        f"{footer_html}"
        "      </main>\n"
        "    </div>\n"
        "  </div>\n"
        f'  <script defer src="{js_src}"></script>\n'
        f"{mermaid_script}"
        "</body>\n"
        "</html>\n"
    )


def _copy_pictures(repo_root: Path, site_dir: Path, pages: Mapping[str, _DocPage]) -> None:
    """Copy the files of each picture pair to their repository paths in the site."""
    pairs = {pair for page in pages.values() for pair in page.pictures}
    for path in {path for pair in pairs for path in (pair.light, pair.dark)}:
        target = site_dir / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo_root / path, target)


def _write_site_outputs(
    site_dir: Path,
    pages_by_md: Mapping[str, _DocPage],
    *,
    site_title: str,
    repo_url: str,
    report_url: str,
    preview: _LinkPreview,
    build: BuildData,
    nav_tree: Sequence[Mapping[str, Any]],
    home_page: _DocPage | None = None,
) -> None:
    """Copy shared Vue/Hummingbird assets and emit HTML pages, the 404 page, search index, and
    .nojekyll."""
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

    render = partial(
        _render_page_html,
        site_title=site_title,
        repo_url=repo_url,
        report_url=report_url,
        preview=preview,
        build=build,
        nav_tree=nav_tree,
        with_mermaid=with_mermaid,
    )
    search_entries: list[dict[str, str]] = []
    ordered_pages = sorted(pages_by_md.values(), key=lambda p: p.url_key)
    for page in ordered_pages:
        out_file = (
            site_dir / "index.html"
            if page.url_key == ""
            else site_dir / page.url_key / "index.html"
        )
        out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(render(page), encoding="utf-8")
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
    not_found = _DocPage(
        rel_md="",
        url_key=_NOT_FOUND_PAGE,
        title=_NOT_FOUND_TITLE,
        section="",
        body_html="",
        excerpt="",
    )
    (site_dir / _NOT_FOUND_PAGE).write_text(render(not_found), encoding="utf-8")

    # Guarantee an index.html at site root even if a repo has no README.md.
    if not (site_dir / "index.html").is_file() and home_page is not None:
        (site_dir / "index.html").write_text(render(home_page), encoding="utf-8")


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


def _html_block_tag(token: Token) -> tuple[int, str]:
    """The line offset and the text of the first raw HTML tag outside the comments of an HTML block,
    else `(0, "")`. The renderer shows such a block as it is written (#12263), so a tag in backticks
    and an autolink are text on the page too (#12296)."""
    for match in _BLOCK_HTML_RE.finditer(token.content):
        if tag := match["tag"]:
            return token.content.count("\n", 0, match.start()), tag
    return 0, ""


def _block_raw_html(page: str, token: Token) -> list[RawHtmlTag]:
    """The raw HTML tags of one block token."""
    if token.map is None:
        return []
    if token.type == "html_block":
        offset, tag = _html_block_tag(token)
        return [RawHtmlTag(page=page, line=token.map[0] + 1 + offset, tag=tag)] if tag else []
    if token.type == "inline":
        return _inline_raw_html(page, token.map[0] + 1, token)
    return []


def _docs_image(repo_root: Path, page: str, address: str) -> str | None:
    """The repository path of the image of `docs/` that `address` names on the document `page`, or
    None when it is not a relative path of an image that the site can hold."""
    if address.startswith("/"):
        return None
    named = repo_root / posixpath.dirname(page) / unquote(address)
    if not named.is_file():
        return None
    root = repo_root.resolve()
    file = named.resolve()
    if not file.is_relative_to(root / "docs") or file.suffix.lower() not in _PICTURE_SUFFIXES:
        return None
    if file.relative_to(root / "docs").parts[0] in _UNPUBLISHED_DOCS:
        return None
    return file.relative_to(root).as_posix()


def _render_picture_pair(
    _renderer: object,
    tokens: Sequence[Token],
    index: int,
    _options: object,
    env: MutableMapping[str, Any],
) -> str:
    """One image for each theme. The stylesheet of the site shows the image of the theme of the page,
    and a browser does not load a lazy image that has no box."""
    pair: _PicturePair = tokens[index].meta[_PICTURE_PAIR]
    page_key = env["page_key"]
    return "".join(
        f'<img class="docs-site__picture docs-site__picture--{theme}" loading="lazy" '
        f'src="{html.escape(quote(_relative_href(page_key, path)))}" '
        f'width="{pair.width}" height="{pair.height}" alt="{html.escape(pair.alt)}">\n'
        for theme, path in (("light", pair.light), ("dark", pair.dark))
    )


def _markdown(repo_root: Path) -> MarkdownIt:
    """The Markdown parser of the site, for the pages and for the raw HTML check, so both read a
    comment the same way (#12263). It reads the picture pair of rule D3 as a block. It hides a YAML
    front matter block as a hidden token, so each source line stays (#12409). `env` holds the
    document in `page` and the key of the page in `page_key`. Two render rules drop an HTML comment
    and escape each other raw HTML tag."""

    def picture_pair(state: StateBlock, start_line: int, end_line: int, silent: bool) -> bool:
        after = start_line + _PICTURE_PAIR_LINES
        if after > end_line or (after < end_line and not state.isEmpty(after)):
            return False
        match = _PICTURE_PAIR_RE.fullmatch(
            state.getLines(start_line, after, state.blkIndent, False).lstrip(" ")
        )
        if match is None:
            return False
        light = _docs_image(repo_root, state.env["page"], match["light"])
        dark = _docs_image(repo_root, state.env["page"], match["dark"])
        if light is None or dark is None:
            return False
        if not silent:
            token = state.push(_PICTURE_PAIR, "", 0)
            token.map = [start_line, after]
            alt = html.unescape(match["alt"])
            token.meta = {
                _PICTURE_PAIR: _PicturePair(light, dark, match["width"], match["height"], alt)
            }
            state.line = after
        return True

    parser = MarkdownIt("gfm-like", {**_MARKDOWN_OPTIONS, "html": True})
    parser.use(front_matter_plugin)
    parser.block.ruler.before("html_block", _PICTURE_PAIR, picture_pair)
    parser.add_render_rule(_PICTURE_PAIR, _render_picture_pair)
    parser.add_render_rule("html_block", _render_html_block)
    parser.add_render_rule("html_inline", _render_html_inline)
    return parser


def _raw_html_tags(
    pages_dir: Path, md_files: Sequence[str], *, repo_root: Path
) -> list[RawHtmlTag]:
    """The raw HTML tags of the pages that the Vue renderer shows as text, in page order.

    The tokenizer has the same options as the parser of the renderer, which reads raw HTML with
    `html: True` and gives no text for a comment. The renderer escapes each tag that is no comment
    with its two render rules. A tag in a code span or a code block gives no finding (#10979), and
    a comment gives no finding either (#12263).
    """
    tokenizer = _markdown(repo_root)
    findings: list[RawHtmlTag] = []
    for rel_md in md_files:
        text = (pages_dir / rel_md).read_text(encoding="utf-8")
        for token in tokenizer.parse(text, {"page": rel_md}):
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


class _PageArticle(NamedTuple):
    """The body of one page, the text of its first `h1`, its heading ids and its picture pairs."""

    body_html: str
    first_h1: str
    heading_ids: frozenset[str]
    pictures: tuple[_PicturePair, ...]


def _render_page_article(
    text: str,
    *,
    rel_md: str,
    page_key: str,
    md_to_key: Mapping[str, str],
    repo_root: Path,
    renderer: MarkdownIt,
) -> _PageArticle:
    """The article of one page, from the page text and the page key."""
    env: dict[str, Any] = {"page": rel_md, "page_key": page_key}
    tokens = renderer.parse(text, env)
    _address_images(tokens, page_md=rel_md, page_key=page_key, repo_root=repo_root)
    _address_links(tokens, page_md=rel_md, page_key=page_key, md_to_key=md_to_key)
    rendered_html = renderer.renderer.render(tokens, renderer.options, env)
    rendered_html, first_h1, heading_ids = _inject_heading_ids(rendered_html)
    rendered_html = _name_scroll_boxes(rendered_html)
    pictures = tuple(token.meta[_PICTURE_PAIR] for token in tokens if token.type == _PICTURE_PAIR)
    return _PageArticle(rendered_html, first_h1, heading_ids, pictures)


def _render_markdown_pages(
    pages_dir: Path, md_files: Sequence[str], *, repo_root: Path, site_title: str
) -> dict[str, _DocPage]:
    md_to_key = {rel_md: _md_to_url_key(rel_md) for rel_md in md_files}
    renderer = _markdown(repo_root)
    pages_by_md: dict[str, _DocPage] = {}
    for rel_md in md_files:
        src_text = (pages_dir / rel_md).read_text(encoding="utf-8")
        page_key = md_to_key[rel_md]
        article = _render_page_article(
            src_text,
            rel_md=rel_md,
            page_key=page_key,
            md_to_key=md_to_key,
            repo_root=repo_root,
            renderer=renderer,
        )
        fallback_title = Path(rel_md).stem.replace("_", " ").replace("-", " ").title()
        title = article.first_h1 or (site_title if page_key == "" else fallback_title)
        section = (
            "Home"
            if page_key == ""
            else (rel_md.split("/", 1)[0].title() if "/" in rel_md else "Project")
        )
        plain = " ".join(html.unescape(_TAG_RE.sub(" ", article.body_html)).split())
        pages_by_md[rel_md] = _DocPage(
            rel_md=rel_md,
            url_key=page_key,
            title=title,
            section=section,
            body_html=article.body_html,
            excerpt=plain[:220],
            heading_ids=article.heading_ids,
            pictures=article.pictures,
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
    article = _render_page_article(
        text,
        rel_md=first_page.rel_md,
        page_key="",
        md_to_key=md_to_key,
        repo_root=repo_root,
        renderer=_markdown(repo_root),
    )
    return _DocPage(
        rel_md=first_page.rel_md,
        url_key="",
        title=site_title,
        section="Home",
        body_html=article.body_html,
        excerpt=first_page.excerpt,
        heading_ids=article.heading_ids,
        pictures=article.pictures,
    )


def _link_target_md(page_md: str, path: str, published: Container[str]) -> str | None:
    """The staged Markdown file of the published page that `path`, relative to `page_md`, names.

    A folder names the page `index.md` or `README.md` of that folder. None means that the site
    publishes no such page.
    """
    unquoted = unquote(path)
    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(page_md), unquoted))
    base = "" if resolved == "." else resolved
    prefix = f"{base}/" if base else ""
    candidates = ([base] if base else []) + [f"{prefix}index.md", f"{prefix}README.md"]
    return next((name for name in candidates if name in published), None)


def _parsed_destination(renderer: MarkdownIt, destination: str) -> str:
    """`destination` as the Markdown parser of the site reads it in one inline link, or
    `destination` as it stands when the parser gives no link (#12299)."""
    tokens = renderer.parse(f"[x]({destination})", {})
    for token in tokens:
        for child in token.children or ():
            if child.type == "link_open":
                href = str(child.attrs.get("href", ""))
                if href:
                    return href
    return destination


def _names_heading(destination: str, heading_ids: frozenset[str]) -> bool:
    """Whether `destination` names an anchor that the target page has, from the destination as
    the source holds it or as the Markdown parser reads it (#12299)."""
    parts = _split_destination(destination)
    return parts is not None and bool(parts.fragment) and unquote(parts.fragment) in heading_ids


def _missing_anchor(
    page_md: str,
    source: bytes,
    start: int,
    destination: str,
    pages_by_md: Mapping[str, _DocPage],
    renderer: MarkdownIt,
) -> MissingAnchor | None:
    """The finding for the link destination at byte `start` of `page_md`, or None when it is no
    relative link to an anchor that the target page does not have.

    The check compares the anchor of the address that the Markdown parser gives the link, so a
    Markdown escape names the heading that it writes (#12299). The finding keeps the link as the
    source holds it."""
    parts = _split_destination(destination)
    if parts is None:
        return None
    if parts.scheme or parts.netloc or parts.path.startswith("/") or not parts.fragment:
        return None
    target = page_md if not parts.path else _link_target_md(page_md, parts.path, pages_by_md)
    if target is None:
        return None
    heading_ids = pages_by_md[target].heading_ids
    if _names_heading(destination, heading_ids):
        return None
    if _names_heading(_parsed_destination(renderer, destination), heading_ids):
        return None
    return MissingAnchor(page=page_md, line=source.count(b"\n", 0, start) + 1, link=destination)


def _missing_anchors(
    pages_dir: Path,
    md_files: Sequence[str],
    pages_by_md: Mapping[str, _DocPage],
    *,
    repo_root: Path,
) -> list[MissingAnchor]:
    """The relative links between published pages whose anchor the target page does not have.

    `pages_by_md` holds the heading ids that the renderer wrote, so the check reads the ids of
    the built pages. A link in a code span or a code block is no link (`_LinkFinder`).
    """
    finder = _LinkFinder()
    renderer = _markdown(repo_root)
    findings: list[MissingAnchor] = []
    for rel_md in md_files:
        source = (pages_dir / rel_md).read_bytes()
        for start, end, image in finder.destinations(source):
            if image:
                continue
            destination = source[start:end].decode("utf-8")
            found = _missing_anchor(
                rel_md, source, start, destination, pages_by_md, renderer=renderer
            )
            if found is not None:
                findings.append(found)
    return findings


def _raise_on_missing_anchors(missing_anchors: Sequence[MissingAnchor]) -> None:
    """Raise `DocsSiteError` that names the page, the line and the link of each absent anchor."""
    if not missing_anchors:
        return
    findings = ", ".join(f"{item.page}:{item.line} {item.link}" for item in missing_anchors)
    raise DocsSiteError(
        MESSAGES.docs.site_missing_anchor_defects.format(findings=findings),
        details={"missing_anchors": [item.model_dump() for item in missing_anchors]},
    )


def _with_home_picture(preview: _LinkPreview, pages: Mapping[str, _DocPage]) -> _LinkPreview:
    """`preview` with the light picture of the home page as its image, when the settings name no
    image."""
    pictures = [pair for page in pages.values() if page.url_key == "" for pair in page.pictures]
    if preview.image or not preview.site_url or not pictures:
        return preview
    first = pictures[0]
    return replace(preview, image=preview.address(first.light), image_alt=first.alt)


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
    malformed: list[MalformedLink] = []
    finder = _LinkFinder()
    if resolved_url:
        published = _published_paths(pages_dir)
        links = _GitHubLinks(resolved_url, build.commit, repo_root, published)
    else:
        links = None
    rewritten_links = sum(
        _rewrite_page(pages_dir / rel_md, pages_dir, finder, links, malformed)
        for rel_md in md_files
    )
    malformed_links = list(dict.fromkeys(malformed))

    raw_html = _raw_html_tags(pages_dir, md_files, repo_root=repo_root)
    if strict:
        _raise_on_raw_html(raw_html)

    _write_mermaid(repo_root, stage_root / _STAGED_LIBRARIES, site_dir)
    pages_by_md = _render_markdown_pages(
        pages_dir, md_files, repo_root=repo_root, site_title=resolved_title
    )
    missing_anchors = _missing_anchors(pages_dir, md_files, pages_by_md, repo_root=repo_root)
    if strict:
        _raise_on_missing_anchors(missing_anchors)
    home_page = _render_home_page(
        pages_dir, pages_by_md, site_title=resolved_title, repo_root=repo_root
    )
    _copy_pictures(repo_root, site_dir, pages_by_md)
    preview = _with_home_picture(preview, pages_by_md)
    nav_tree = _build_nav_tree(repo_root, pages_by_md, project_review_url=project_review_url)
    _write_site_outputs(
        site_dir,
        pages_by_md,
        site_title=resolved_title,
        repo_url=resolved_url,
        report_url=_report_address(repo_root, resolved_url),
        preview=preview,
        build=build,
        nav_tree=nav_tree,
        home_page=home_page,
    )

    all_built = built_pages(site_dir)
    nav_keys = _collect_nav_keys(nav_tree)
    outside_nav = [p for p in all_built if p not in nav_keys and p != ""]
    defects = SiteDefects(
        outside_nav=outside_nav,
        without_build_commit=[],
        raw_html=raw_html,
        missing_anchors=missing_anchors,
        malformed_links=malformed_links,
    )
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
        malformed_links=malformed_links,
    )
    return SiteBuildReport(
        build=build,
        staged=staged,
        built_pages=len(all_built),
        defects=defects,
    )
