"""The picture pair of rule D3 of docs/DESIGN.md on a site of the Vue renderer (#12139)."""

from __future__ import annotations

import html
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Final
from urllib.parse import quote

import pytest

from devops_cli.docs.vue_pages import build_vue_docs_site
from devops_cli.exceptions.validation import DocsSiteError
from tests.support.docs_site import SITE_SHA, picture_pair, write_files
from tests.support.fakes.process import ProcessAnswer

if TYPE_CHECKING:
    from tests.support.fakes.process import ProcessFake

_BUILT_AT: Final[datetime] = datetime(2026, 12, 30, 1, 0, tzinfo=UTC)
_LIGHT: Final[str] = "docs/assets/parts-light.png"
_DARK: Final[str] = "docs/assets/parts-dark.png"
_IMG_RE: Final[re.Pattern[str]] = re.compile(r"<img [^>]*>")
_ATTRIBUTE_RE: Final[re.Pattern[str]] = re.compile(r'([a-z]+)="([^"]*)"')


def _repository(
    root: Path,
    process_fake: ProcessFake,
    files: dict[str, str],
    *,
    origin: str = "https://github.com/example/demo.git",
) -> Path:
    """A repository on GitHub with the two pictures in `docs/assets/` and `files`. With an empty
    `origin`, the build has no GitHub address for an image, and each page names the file."""
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "show" in call.argv,
        ProcessAnswer(stdout=f"{SITE_SHA}\n0123456\n2026-12-30\n"),
    )
    process_fake.answer(
        lambda call: "git" in call.argv[0] and "get-url" in call.argv,
        ProcessAnswer(stdout=f"{origin}\n"),
    )
    write_files(root, {_LIGHT: "the light picture", _DARK: "the dark picture", **files})
    return root


def _images(page: Path) -> list[dict[str, str]]:
    """The attributes of each image of a built page, with the text that a browser reads."""
    return [
        {name: html.unescape(value) for name, value in _ATTRIBUTE_RE.findall(tag)}
        for tag in _IMG_RE.findall(page.read_text(encoding="utf-8"))
    ]


def test_a_page_shows_the_two_pictures_of_the_block_from_the_files_of_the_site(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The strict build takes the block on the home page and on a page of `docs/`. The address of a
    picture starts at the page, the site holds the two files, and the text of `alt` stays text."""
    alt = 'A "request" &lt;b&gt; > reply'
    guide = picture_pair("../assets/parts-light.png", "../assets/parts-dark.png")
    repo = _repository(
        tmp_path / "demo",
        process_fake,
        {
            "README.md": f"# Demo\n\n{picture_pair(_LIGHT, _DARK, alt.replace('"', '&quot;'))}\n_Figure 1._\n",
            "docs/guide/page.md": f"# Guide\n\n- An item\n\n  {guide.replace('\n', '\n  ').rstrip()}\n",
        },
    )
    site = tmp_path / "site"

    build_vue_docs_site(repo, output_dir=site, strict=True, built_at=_BUILT_AT)

    size = {"width": "1200", "height": "630"}
    assert [
        {name: image[name] for name in ("src", "width", "height", "alt")}
        for image in _images(site / "index.html")
    ] == [{"src": path, **size, "alt": 'A "request" <b> > reply'} for path in (_LIGHT, _DARK)]
    assert [image["src"] for image in _images(site / "docs/guide/page/index.html")] == [
        f"../../../{path}" for path in (_LIGHT, _DARK)
    ]
    assert [(site / path).read_text(encoding="utf-8") for path in (_LIGHT, _DARK)] == [
        "the light picture",
        "the dark picture",
    ]
    assert "<b>" not in (site / "index.html").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "address"),
    [("a#b.png", "a%23b.png"), ('x" onerror="alert(1).png', "x%22%20onerror=%22alert(1).png")],
    ids=["number-sign", "quote"],
)
def test_the_address_of_a_picture_stays_encoded(
    tmp_path: Path, process_fake: ProcessFake, name: str, address: str
) -> None:
    """A file name with a character of a URL or of HTML gives one address and no other attribute, in
    a picture pair and in a reference image."""
    pair = picture_pair(f"docs/assets/{address}", _DARK)
    text = f"# Demo\n\n{pair}\n![p][r]\n\n[r]: docs/assets/{address}\n"
    repo = _repository(
        tmp_path / "demo",
        process_fake,
        {"README.md": text, f"docs/assets/{name}": "a picture"},
        origin="",
    )
    site = tmp_path / "site"

    build_vue_docs_site(repo, output_dir=site, strict=True, built_at=_BUILT_AT)

    light, _dark, image = _images(site / "index.html")
    assert [picture["src"] for picture in (light, image)] == [quote(f"docs/assets/{name}")] * 2
    assert not [picture for picture in (light, image) if "onerror" in picture]


def test_the_address_of_a_picture_keeps_its_query_and_its_fragment(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The page key changes only the path of an address."""
    text = "# Guide\n\n![p](../assets/a.svg?theme=dark&x=1#view)\n"
    repo = _repository(
        tmp_path / "demo",
        process_fake,
        {"README.md": "# Demo\n", "docs/guide/a.md": text, "docs/assets/a.svg": "a picture"},
        origin="",
    )
    site = tmp_path / "site"

    build_vue_docs_site(repo, output_dir=site, built_at=_BUILT_AT)

    (image,) = _images(site / "docs/guide/a/index.html")
    assert image["src"] == "../../../docs/assets/a.svg?theme=dark&x=1#view"


def test_a_picture_stays_in_the_site_when_the_parent_folder_holds_the_same_path(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A repository inside another one, where the two hold the same picture path."""
    write_files(tmp_path, {_LIGHT: "the picture of the parent", _DARK: "the picture of the parent"})
    pair = picture_pair("assets/parts-light.png", "assets/parts-dark.png")
    repo = _repository(tmp_path / "demo", process_fake, {"docs/a.md": f"# A\n\n{pair}"})
    site = tmp_path / "site"

    build_vue_docs_site(repo, output_dir=site, strict=True, built_at=_BUILT_AT)

    assert [image["src"] for image in _images(site / "docs/a/index.html")] == [
        f"../../{path}" for path in (_LIGHT, _DARK)
    ]


def test_the_home_page_of_a_repository_with_no_home_document_shows_the_two_pictures(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The first page is the home page, and the addresses of its pictures start at the site root."""
    pair = picture_pair("../assets/parts-light.png", "../assets/parts-dark.png")
    repo = _repository(tmp_path / "demo", process_fake, {"docs/guide/a.md": f"# A\n\n{pair}"})
    site = tmp_path / "site"

    build_vue_docs_site(repo, output_dir=site, strict=True, built_at=_BUILT_AT)

    assert [image["src"] for image in _images(site / "index.html")] == [_LIGHT, _DARK]


_PAIR: Final[str] = picture_pair(_LIGHT, _DARK)


@pytest.mark.parametrize(
    "block",
    [
        pytest.param(_PAIR.replace(" width=", ' onerror="x()" width='), id="other-attribute"),
        pytest.param(_PAIR.replace(' alt="The parts"', ""), id="no-alt"),
        pytest.param(_PAIR.replace('alt="The parts"', 'alt=""'), id="empty-alt"),
        pytest.param(_PAIR.replace("dark)", "light)"), id="other-theme"),
        pytest.param(_PAIR.replace("</picture>", "<b>x</b>\n</picture>"), id="other-tag"),
        pytest.param(_PAIR.replace("</picture>", "</picture><script>x()</script>"), id="tag-after"),
        pytest.param(_PAIR + "<script>x()</script>\n", id="tag-on-the-next-line"),
        pytest.param(picture_pair(f"https://example.com/{_LIGHT}", _DARK), id="other-host"),
        pytest.param(picture_pair(f"//example.com/{_LIGHT}", _DARK), id="no-scheme"),
        pytest.param(picture_pair("//[x", _DARK), id="malformed-address"),
        pytest.param(picture_pair("javascript:x()", _DARK), id="script-address"),
        pytest.param(picture_pair(_LIGHT, f"/{_DARK}"), id="root-of-the-host"),
        pytest.param(picture_pair(_LIGHT, "docs/assets/none.png"), id="no-file"),
        pytest.param(picture_pair(_LIGHT, "../outside.png"), id="outside-the-repository"),
        pytest.param(picture_pair(_LIGHT, "docs/%2e%2e/root.png"), id="outside-docs"),
        pytest.param(picture_pair(_LIGHT, "docs/agent/note.png"), id="folder-with-no-pages"),
        pytest.param(picture_pair(_LIGHT, "docs/link.png"), id="link-out-of-docs"),
        pytest.param(picture_pair(_LIGHT, "docs/data.txt"), id="no-image"),
        pytest.param(picture_pair(_LIGHT, "docs/script.svg"), id="image-that-can-run-a-script"),
        pytest.param(picture_pair(_LIGHT, "docs/dark.png.gz"), id="packed-image"),
        pytest.param(picture_pair(_LIGHT, "docs/%00.png"), id="no-file-name"),
    ],
)
def test_each_other_block_stays_a_raw_html_defect(
    tmp_path: Path, process_fake: ProcessFake, block: str
) -> None:
    """A block that differs from the form, or that names no image of `docs/`, stops the strict build
    at its line. Without `strict` the page shows it as text, and the site gets no file from it."""
    repo = _repository(
        tmp_path / "demo",
        process_fake,
        {
            "README.md": f"# Demo\n\n{block}",
            "root.png": "private",
            "docs/agent/note.png": "private",
            "docs/data.txt": "private",
            "docs/script.svg": "<svg><script>x()</script></svg>",
            "docs/dark.png.gz": "private",
        },
    )
    write_files(tmp_path, {"outside.png": "private"})
    (repo / "docs/link.png").symlink_to("../root.png")
    site = tmp_path / "site"

    with pytest.raises(DocsSiteError, match=r"README\.md:3"):
        build_vue_docs_site(repo, output_dir=site, strict=True, built_at=_BUILT_AT)
    build_vue_docs_site(repo, output_dir=site, built_at=_BUILT_AT)

    page = (site / "index.html").read_text(encoding="utf-8")
    assert ("&lt;picture&gt;" in page, _images(site / "index.html"), "<script>x" in page) == (
        True,
        [],
        False,
    )
    assert not (site / "docs").exists()


def test_a_path_from_the_root_of_the_computer_gives_no_picture(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The path names a picture of `docs/` on this computer only, and GitHub cannot show it."""
    repo = tmp_path / "demo"
    block = picture_pair(f"{repo}/{_LIGHT}", _DARK)
    _repository(repo, process_fake, {"README.md": f"# Demo\n\n{block}"})

    with pytest.raises(DocsSiteError, match=r"README\.md:3"):
        build_vue_docs_site(repo, output_dir=tmp_path / "site", strict=True, built_at=_BUILT_AT)


def test_a_docs_folder_that_is_a_link_out_of_the_repository_gives_no_picture(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The strict build names the line of the block, and it does not stop with another error."""
    repo = tmp_path / "demo"
    write_files(tmp_path, {"outside/assets/a.png": "private"})
    _repository(
        repo,
        process_fake,
        {"README.md": f"# Demo\n\n{picture_pair('docs/assets/a.png', 'docs/assets/a.png')}"},
    )
    shutil.rmtree(repo / "docs")
    (repo / "docs").symlink_to(tmp_path / "outside")

    with pytest.raises(DocsSiteError, match=r"README\.md:3"):
        build_vue_docs_site(repo, output_dir=tmp_path / "site", strict=True, built_at=_BUILT_AT)


def _preview_image(page: Path) -> dict[str, str]:
    """The tags of the head that name the image of a link preview."""
    tags = re.findall(
        r'<meta (?:name|property)="((?:og:image|twitter:card)[^"]*)" content="([^"]*)">',
        page.read_text(encoding="utf-8"),
    )
    return {name: html.unescape(value) for name, value in tags}


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        pytest.param(
            'site_url = "https://docs.example.com/demo"\n',
            {
                "og:image": f"https://docs.example.com/demo/{_LIGHT}",
                "og:image:alt": "The parts",
                "twitter:card": "summary_large_image",
            },
            id="address-of-the-settings",
        ),
        pytest.param(
            'site_url = "https://docs.example.com/"\nextra.og_image = "https://example.com/a.png"\n',
            {"og:image": "https://example.com/a.png", "twitter:card": "summary_large_image"},
            id="image-of-the-settings",
        ),
        pytest.param(
            "",
            {
                "og:image": f"https://example.github.io/demo/{_LIGHT}",
                "og:image:alt": "The parts",
                "twitter:card": "summary_large_image",
            },
            id="address-of-github-pages",
        ),
    ],
)
def test_the_link_preview_shows_the_light_picture_of_the_home_page(
    tmp_path: Path, process_fake: ProcessFake, settings: str, expected: dict[str, str]
) -> None:
    """Each page of the site names the first picture of the home page with an absolute address, and
    not the picture of its own. An image of the settings wins."""
    own = picture_pair("assets/parts-dark.png", "assets/parts-light.png", "Another drawing")
    repo = _repository(
        tmp_path / "demo",
        process_fake,
        {
            "README.md": f"# Demo\n\n{_PAIR}",
            "docs/guide.md": f"# Guide\n\n{own}",
            "zensical.toml": f"[project]\n{settings}",
        },
    )
    site = tmp_path / "site"

    build_vue_docs_site(repo, output_dir=site, strict=True, built_at=_BUILT_AT)

    assert [_preview_image(site / name) for name in ("index.html", "docs/guide/index.html")] == [
        expected,
        expected,
    ]
