"""Tests for hosted service UI stylesheets and token-only CSS maps (#5186, #10920)."""

from __future__ import annotations

import base64
import math
import re
from typing import Any, Final

import pytest
from coloraide import Color
from playwright.sync_api import FloatRect, Page

from devops_cli.design import (
    HOSTED_UIS,
    THEME_MODES,
    HostedService,
    HostedThemeMode,
    ThemeMode,
    hosted_css,
    tokens,
)
from devops_cli.design.hosted import _HOSTED_SERVICE_MODES
from devops_cli.exceptions.validation import ValidationError
from tests.support.design_tokens import DESIGN_SPEC, PACKAGE_DESIGN_DIR, css_name
from tests.support.markdown_tables import tables
from tests.support.paths import REPO_ROOT

_VAR_NAME = re.compile(r"var\(--([a-z0-9-]+)\)")
_LAYER_HEADER: Final[list[str]] = ["Token", "Light", "Dark", "Use"]
_HOSTED_PHOSPHOR_HEADER: Final[list[str]] = ["Token", "Argo CD", "Gitea"]
# The option of each UI that takes the bundle, as the section "Hosted service UIs" names it.
_UPSTREAM_OPTIONS: Final[tuple[str, ...]] = ("`ui.cssurl`", "`header.tmpl`")
# The code view variable and the nine console variables of Gitea 1.25 to 28
# (`web_src/css/themes/theme-gitea-light.css`), each with the token that the map gives it.
_GITEA_SCREEN: Final[dict[str, str]] = {
    "--color-code-bg": "color-screen",
    "--color-console-bg": "color-screen",
    "--color-console-fg": "color-fg",
    "--color-console-fg-subtle": "color-fg-muted",
    "--color-console-link": "color-accent",
    "--color-console-border": "color-border",
    "--color-console-hover-bg": "color-surface",
    "--color-console-active-bg": "color-border",
    "--color-console-menu-bg": "color-surface",
    "--color-console-menu-border": "color-border-strong",
}
# For each UI: the attribute of the root element that selects the theme (`{theme}` is `light` or
# `dark`), the element that shows the selected state (in Argo CD, inside the element of the theme
# class), the rule of the upstream stylesheet that sets its color, the token of the background that
# the map gives the element, and the token of its left border. The sources are Argo CD v3.6.7
# (`ui/src/app/sidebar/sidebar.scss`) and Gitea v28.5.0 (`web_src/css/modules/menu.css`). The
# upstream rule comes after the bundle, so the rule of the map wins by its selector and not by
# its place.
_SELECTED_STATES: Final[dict[HostedService, tuple[str, str, str, str, str]]] = {
    "argocd": (
        "",
        '<div class="theme-{theme}"><div class="sidebar">'
        '<a class="sidebar__nav-item sidebar__nav-item--active" href="#">Applications</a>'
        "</div></div>",
        ".sidebar__nav-item--active { color: white; }"
        " .sidebar__nav-item--active:hover, .sidebar__nav-item--active:focus { color: white; }",
        "color-bg",
        "color-phosphor",
    ),
    "gitea": (
        'data-theme="gitea-auto"',
        '<div class="ui secondary pointing menu"><a class="active item" href="#">Code</a></div>',
        ".ui.secondary.pointing.menu .active.item, .ui.secondary.pointing.menu .active.item:hover"
        " { color: var(--color-text-dark); }",
        "",
        "",
    ),
}

# The Argo CD theme of a page, and None for a page with no element of a theme class.
_ARGOCD_THEMES: Final[tuple[ThemeMode | None, ...]] = (*THEME_MODES, None)
_ARGOCD_UI_DIR: Final = REPO_ROOT / "tests" / "fixtures" / "argocd_ui"
# Argo CD loads its main styles first and adds the link of `ui.cssurl` at run time. The login page
# is a chunk of its own, so its styles come after the bundle.
_ARGOCD_STYLES: Final[tuple[str, ...]] = ("main.css", "login.css")
# The login page of Argo CD v3.6.6 (`ui/src/app/login/components/login.tsx` and the `FormField` of
# argo-ui). `ThemeWrapper` of `ui/src/app/app.tsx` puts the theme class on an empty element, and
# the login page is a sibling of that element and not a child.
_LOGIN_PAGE: Final[str] = """
<div id="app">{theme_element}<div><div class="login">
  <div class="login__content show-for-medium"></div>
  <div class="login__box">
    <div class="login__box_saml width-control">
      <a href="#"><button id="sso" class="argo-button argo-button--base argo-button--full-width
        argo-button--xlg"><span>SSO Login</span></button></a>
      <div class="login__saml-separator"><span>or</span></div>
    </div>
    <form role="form" class="width-control" onsubmit="return false">
      <div class="argo-form-row"><div><div class="argo-field-container">
        <input id="username" name="username" class="argo-field argo-has-value" value="admin">
        <label for="username" class="argo-label-placeholder">Username</label>
      </div></div></div>
      <div class="argo-form-row"><div><div class="argo-field-container">
        <input id="password" name="password" type="password" class="argo-field" value="">
        <label for="password" class="argo-label-placeholder">Password</label>
      </div><div class="argo-form-row__error-msg">Password is required</div></div></div>
      <div class="login__form-row"><button id="sign-in" type="submit"
        class="argo-button argo-button--full-width argo-button--xlg">Sign In</button></div>
      <div class="login__form-row"><button id="in-progress" type="submit" disabled
        class="argo-button argo-button--full-width argo-button--xlg">Sign In</button></div>
    </form>
    <div class="login__footer"><a href="#">argo</a></div>
  </div>
</div></div></div>
"""
# The parts of the login page that must share one ground, the parts that show text, and the parts
# that take the keyboard focus. The link to the single sign-on holds a button, so each is a stop.
_LOGIN_GROUNDS: Final[tuple[str, ...]] = (
    ".login__box",
    ".login__saml-separator > span",
    "#username",
    "#password",
)
_LOGIN_TEXTS: Final[tuple[str, ...]] = (
    "#username",
    'label[for="username"]',
    "#password",
    'label[for="password"]',
    ".argo-form-row__error-msg",
    ".login__saml-separator > span",
    "#sso span",
    "#sign-in",
    "#in-progress",
    ".login__footer a",
)
_LOGIN_STOPS: Final[tuple[str, ...]] = (
    ".login__box_saml a",
    "#sso",
    "#sign-in",
    ".login__footer a",
)
# A page inside `Layout` of Argo CD v3.6.6 (`ui/src/app/shared/components/layout/layout.tsx`), with
# the parts that hold links and buttons. These are the breadcrumbs of `top-bar.tsx`, the toolbar of
# `flex-top-bar.tsx`, the log out button of `page.tsx` and SYNC STATUS of
# `application-status-panel.tsx`. The rows are from `application-table-row.tsx` in the list of
# react-virtualized and from `resources-table.tsx`. `paginate.tsx` gives the page link, and
# `application-urls.tsx` the link that holds only an icon. `cluster-details.tsx` gives the number of
# applications, and `fullscreen-button.tsx` the link that holds a button. The form has the
# `FormField` of argo-ui.
_LAYOUT_PAGE: Final[str] = """
<div id="app">{theme_element}<div class="theme-{theme}"><div class="cd-layout">
  <div class="sidebar">
    <a class="sidebar__nav-item" href="#"><i>S</i>Settings</a>
    <a class="sidebar__nav-item sidebar__nav-item--active" href="#"><i>A</i>Applications</a>
  </div>
  <div class="cd-layout__content custom-styles"><div class="sb-page-wrapper"><div class="page">
  <div class="page__top-bar"><div class="top-bar"><div class="row">
    <div class="columns top-bar__left-side"><div class="top-bar__breadcrumbs">
      <a href="#"> Applications </a><span class="top-bar__sep"></span>
      <span class="top-bar__breadcrumbs-last-item">guestbook</span>
    </div></div>
  </div></div></div>
  <div class="page__content-wrapper">
    <div class="top-bar row flex-top-bar"><div class="flex-top-bar__actions">
      <button id="sync" class="argo-button argo-button--base" style="margin-right: 2px"
        ><span>Sync</span></button
      ><button class="argo-button argo-button--base" style="margin-right: 2px" disabled
        ><span>Refresh</span></button>
      <div class="argo-split-button"><button id="split" class="argo-split-button__primary">Rollback</button
        ><button id="split-menu" class="argo-split-button__toggle"><i>v</i></button></div>
    </div><div class="flex-top-bar__tools"><div class="flex-top-bar__tools-right">
      <button id="log-out" class="login-logout-button">Log out</button>
    </div></div></div>
    <div class="flex-top-bar__padder"></div>
    <div class="application-status-panel row"><div class="application-status-panel__item">
      <div class="application-status-panel__item-value"><span>Synced</span>
        <div class="application-status-panel__item-value__revision">
          <span class="application-status-panel__item-value__revision-prefix">to</span>
          <span class="application-status-panel__item-value__revision-main"><a id="revision" href="#"
            ><span class="application-status-panel__item-value__revision-branch">main</span
            ><span class="application-status-panel__item-value__revision-sha"> (1a2b3c4)</span></a>
          </span>
        </div>
      </div>
    </div></div>
    <div class="applications-table argo-table-list argo-table-list--clickable">
      <div class="ReactVirtualized__Grid" style="position: relative; height: 68px; overflow: hidden">
        <div class="applications-table__virtual-row"
          style="position: absolute; top: 0; left: 0; width: 100%; height: 68px">
          <div class="argo-table-list__row"><div class="row applications-list__table-row">
            <a class="applications-list__table-row__overlay-link" href="#" aria-label="guestbook"></a>
            <div class="columns small-4">guestbook</div>
          </div></div>
        </div>
      </div>
    </div>
    <div class="applications-list"><div class="paginate"><ul class="paginate__paginator"><li>
      <a role="button" class="paginate__page-link" tabindex="0">2</a></li></ul></div></div>
    <div class="application-details resources-table"><div class="argo-table-list__row"><div class="row">
      <div class="columns small-3 resources-table__col-application">
        <a class="resources-table__application-link" href="#">guestbook</a></div></div></div></div>
    <p id="text">Text with a <a href="#">link</a></p>
    <div class="white-box"><div class="white-box__details">
      <div class="row white-box__details-row"><div class="columns small-3">APPLICATIONS</div>
        <div class="columns small-9"><div><a id="count" href="#">8</a></div></div></div>
      <div class="row white-box__details-row"><div class="columns small-3">URLS</div>
        <div class="columns small-9"><div class="applications-list__external-links-icon-container"
          ><a id="icon" href="#"><i>&nearr;</i></a></div></div></div>
    </div></div>
    <div class="white-box">
      <div class="white-box__details"><p>Details</p></div>
      <div class="pod-logs-viewer__settings"><span><a id="fullscreen" href="#"
        ><button class="argo-button argo-button--base">Full</button></a></span></div>
      <div class="argo-form-row"><div><div class="argo-field-container">
        <input id="name" class="argo-field argo-has-value" value="guestbook">
        <label for="name" class="argo-label-placeholder">Name</label>
      </div></div></div>
      <div class="argo-form-row"><div><div class="argo-field-container">
        <textarea id="notes" class="argo-textarea"></textarea>
        <label for="notes" class="argo-label-placeholder">Notes</label>
      </div></div></div>
      <button id="create" class="argo-button argo-button--base">Create</button>
    </div>
  </div></div></div></div>
</div></div></div>
"""
# Each item of the sidebar, without and with the mark of the open page. Its icon is `<item> > i`.
_SIDEBAR_ITEMS: Final[tuple[str, ...]] = (".sidebar__nav-item", ".sidebar__nav-item--active")
_LAYOUT_TEXTS: Final[tuple[str, ...]] = (
    *_SIDEBAR_ITEMS,
    "#text",
    "#text a",
    ".white-box__details p",
    'label[for="name"]',
    "#name",
    "#create",
)
# The outline is outside of each of these links and buttons, so it covers no part of them. One of them
# has one digit, one has only an icon and one holds a button.
_OUTSIDE_STOPS: Final[tuple[str, ...]] = (
    "#sync",
    "#log-out",
    ".paginate__page-link",
    "#text a",
    "#count",
    "#icon",
    "#fullscreen",
    "#fullscreen button",
    "#create",
)
# The first links have an inside outline. Upstream gives it to the items of the sidebar and the link of a
# row. A parent of each other link hides its overflow and cuts what is outside of the link. The split button
# has an outside outline, but at its round corners a part of that outline is in the box of the button.
_LAYOUT_STOPS: Final[tuple[str, ...]] = (
    *_SIDEBAR_ITEMS,
    ".applications-list__table-row__overlay-link",
    ".top-bar__breadcrumbs a",
    "#revision",
    ".resources-table__application-link",
    "#split",
    "#split-menu",
    *_OUTSIDE_STOPS,
)
_FORM_FIELDS: Final[tuple[str, ...]] = ("name", "notes")
# Each surface that holds a plain link. An `<a>` in `p` is the text of a page.
_LINK_SURFACES: Final[tuple[str, ...]] = (
    "argo-form-row",
    "white-box",
    "sliding-panel__body",
    "argo-table-list__row",
    "application-resource-tree__node",
    "paginate",
    "empty-state",
)
# The kinds of links, buttons and menu items of Argo CD v3.6.6 that change their color. The filters are
# from `filter.tsx`, the split button from argo-ui, the application of a resource from
# `application-node-info.tsx` and the chat link from `ui-banner.tsx`. A menu is a child of the body
# (`dropdown.tsx` of argo-ui). Its items are from `utils.tsx` and `application-details-app-dropdown.tsx`,
# and its label is from the filter of `application-operation-state.tsx`. No menu of v3.6.6 holds a link,
# but an extension can give one. The toggle that is on is from `toggle-button.tsx`, with its colors in the
# style attribute. The regex button with an invalid pattern is from `applications-list.tsx`. The last
# links have a color of their own that the map keeps.
_STATES_PAGE: Final[str] = (
    """
<div id="app">{theme_element}<div class="theme-{theme}"><div class="cd-layout">
  <div class="sidebar">
    <a id="nav" class="sidebar__nav-item" href="#">Settings</a>
    <a id="nav-open" class="sidebar__nav-item sidebar__nav-item--active" href="#">Applications</a>
    <div class="filters-group__header"
      ><button id="clear-all" class="argo-button argo-button--base">CLEAR ALL</button></div>
    <div class="filter__header"
      ><button id="clear" class="argo-button argo-button--base">CLEAR</button></div>
  </div>
  <div class="cd-layout__content"><div class="sb-page-wrapper">
    <div class="top-bar"><div class="top-bar__breadcrumbs"><a id="crumb" href="#">Applications</a></div>
      <button id="log-out" class="login-logout-button">Log out</button></div>
    <button id="filled" class="argo-button argo-button--base">Sync</button>
    <button id="outlined" class="argo-button argo-button--base-o">Cancel</button>
    <button id="menu-button" class="argo-button argo-button--light">...</button>
    <a id="chat" class="argo-button argo-button--special" href="#">Chat</a>
    <button id="toggle-on" class="argo-button argo-button--base"
      style="background-color: rgb(244, 192, 48); color: black">Aa</button>
    <button id="regex-invalid" class="applications-list__regex-toggle argo-button argo-button--base
      applications-list__regex-toggle--invalid">.*</button>
    <div class="argo-split-button"><button id="split" class="argo-split-button__primary">Refresh</button
      ><button id="split-menu" class="argo-split-button__toggle">v</button></div>
    <div class="argo-split-button argo-split-button--disabled"
      ><button id="split-off" class="argo-split-button__primary" disabled>Refresh</button
      ><button id="split-menu-off" class="argo-split-button__toggle" disabled>v</button></div>
    <div class="white-box"><a id="link-button" class="argo-button argo-button--base" href="#">Docs</a>
      <button id="node-app" class="application-node-info__application-link">guestbook</button></div>
    <div class="application-node-info__application-row"
      ><button id="node-link" class="application-node-info__application-link">guestbook</button
      ><button id="node-icon" class="application-node-info__application-external-link">+</button></div>
    <div class="application-details resources-table"
      ><a id="application" class="resources-table__application-link" href="#">guestbook</a></div>
    <p><a id="in-text" href="#">link</a></p>
"""
    + "".join(
        f'<div class="{surface}"><a id="in-{surface}" href="#">link</a></div>'
        for surface in _LINK_SURFACES
    )
    + """
    <div class="application-notice application-notice--info"><div class="application-notice__content"
      ><a id="notice" href="#">Maintenance</a></div></div>
    <div class="application-status-panel__item-value application-status-panel__item-value--Succeeded"
      ><a id="status" href="#">1a2b3c4</a></div>
    <div class="sliding-panel__body"><div class="tabs__nav"><a id="tab" href="#">Events</a></div></div>
    <div class="argo-table-list__row"><a id="cell" class="cell-link" href="#">default</a></div>
  </div></div>
</div></div></div>
<div class="argo-dropdown__content is-menu opened" style="top: 10px; right: 10px">
  <div id="menu-label">Synced</div>
  <ul>
    <li id="item" class="application-details__action-menu" tabindex="0">Details</li>
    <li id="item-disabled" class="application-details__action-menu disabled" tabindex="0">Delete</li>
    <li id="item-app" class="application-details-app-dropdown__item">guestbook</li>
    <li><a id="in-menu" href="#">link</a></li>
  </ul>
</div>
"""
)
# The tokens of the text and the ground: a filled button at rest and with the focus, and each button
# under the pointer. A link is on the ground of its surface.
type _Tokens = tuple[str, str | None]
_FILLED: Final[_Tokens] = ("color-bg", "color-accent")
_INVERSE: Final[_Tokens] = ("color-bg", "color-fg")
_LINK: Final[_Tokens] = ("color-accent", None)
_MENU: Final[_Tokens] = ("color-fg", "color-bg")
_MENU_STATE: Final[_Tokens] = ("color-fg", "color-surface")
# For each part of `_STATES_PAGE`: its tokens at rest, with the focus and under the pointer. Upstream
# gives the menu button of a row and the chat link their colors at rest.
_STATE_COLORS: Final[dict[str, tuple[_Tokens | None, _Tokens, _Tokens]]] = {
    **dict.fromkeys(
        ("#filled", "#link-button", "#clear", "#clear-all", "#split", "#split-menu"),
        (_FILLED, _FILLED, _INVERSE),
    ),
    "#outlined": (_LINK, _FILLED, _INVERSE),
    **dict.fromkeys(("#menu-button", "#chat"), (None, _FILLED, _INVERSE)),
    **dict.fromkeys(
        (
            *("#crumb", "#log-out", "#application", "#node-link", "#node-icon", "#in-text"),
            *(f"#in-{surface}" for surface in _LINK_SURFACES),
        ),
        (_LINK, _LINK, _LINK),
    ),
    "#in-menu": (
        ("color-accent", "color-bg"),
        ("color-accent", "color-bg"),
        ("color-accent", "color-surface"),
    ),
    # The label and the item of the application menu do not take the focus.
    "#menu-label": (_MENU, _MENU, _MENU),
    "#item-app": (_MENU, _MENU, _MENU_STATE),
    "#item": (_MENU, _MENU_STATE, _MENU_STATE),
    "#item-disabled": (
        ("color-fg-muted", "color-bg"),
        ("color-fg-muted", "color-surface"),
        ("color-fg-muted", "color-surface"),
    ),
}
# These links and buttons have the same colors in each state.
_KEPT_PARTS: Final[tuple[str, ...]] = (
    "#nav",
    "#nav-open",
    "#notice",
    "#status",
    "#tab",
    "#cell",
    "#split-off",
    "#split-menu-off",
    "#toggle-on",
    "#regex-invalid",
)
# For each selector: the computed text color, and the first background with a color of the element
# and its parents. The short transitions of argo-ui end first. The transition of 5000 s that argo-ui
# gives to the ground of a filled field does not end, because the reader sees its start.
_READ_COLORS: Final[str] = """(selectors) => {
  document.getAnimations()
    .filter((animation) => animation.effect.getComputedTiming().endTime < 1000)
    .forEach((animation) => animation.finish());
  const ground = (element) => {
    for (let node = element; node; node = node.parentElement) {
      const fill = getComputedStyle(node).backgroundColor;
      if (!fill.endsWith(", 0)")) return fill;
    }
    return "white";
  };
  return Object.fromEntries(selectors.map((selector) => {
    const element = document.querySelector(selector);
    return [selector, [getComputedStyle(element).color, ground(element)]];
  }));
}"""
# The same with the focus on each selector in turn.
_READ_FOCUSED: Final[str] = f"""(selectors) => {{
  const read = {_READ_COLORS};
  const found = selectors.map((selector) => {{
    document.querySelector(selector).focus();
    const colors = read([selector]);
    document.activeElement.blur();
    return colors;
  }});
  return Object.assign({{}}, ...found);
}}"""
# The color of the line around the menu, and of the line below an item and below a disabled item.
_READ_MENU_LINES: Final[str] = """() => {
  const style = (selector) => getComputedStyle(document.querySelector(selector));
  const edge = style(".argo-dropdown__content").boxShadow.match(/^(rgb.*) 0px 0px 0px 1px$/);
  return [edge ? edge[1] : "transparent",
    ...["#item", "#item-disabled"].map((item) => style(item).borderBottomColor)];
}"""
_READ_CENTERS: Final[str] = """(selectors) => selectors.map((selector) => {
  const box = document.querySelector(selector).getBoundingClientRect();
  return [box.x + box.width / 2, box.y + box.height / 2];
})"""

# The box that an outline goes around. A link with the height of one line can hold a higher button, and
# its outline is around both.
_OUTLINED_BOX: Final[str] = """(selector) => {
  const element = document.querySelector(selector);
  const boxes = [element, ...element.querySelectorAll("button")]
    .map((part) => part.getBoundingClientRect());
  return {
    left: Math.min(...boxes.map((box) => box.left)),
    top: Math.min(...boxes.map((box) => box.top)),
    right: Math.max(...boxes.map((box) => box.right)),
    bottom: Math.max(...boxes.map((box) => box.bottom)),
  };
}"""
# The focus outline as the reader sees it. The first screenshot starts at `x` and `y` of the page. The
# second is the same with a transparent outline. A part of the page can have the color of the
# outline, so the outline is only where the two screenshots are different. For each side of the focused
# element, the result has the share of the side where the outline has its full width. It also has the
# color of the page next to the outline, inside and outside. A computed style does not show an outline
# that a parent cuts or that another element covers. The corners do not count, because they can be round.
# A side that is round over its full length is not in the result.
_READ_OUTLINE: Final[str] = """async ([selector, shots, x, y, box]) => {
  const [image, bare] = await Promise.all(shots.map(async (png) => {
    const shot = await createImageBitmap(await (await fetch(`data:image/png;base64,${png}`)).blob());
    const canvas = new OffscreenCanvas(shot.width, shot.height).getContext("2d");
    canvas.drawImage(shot, 0, 0);
    return canvas.getImageData(0, 0, shot.width, shot.height);
  }));
  const element = document.querySelector(selector);
  const style = getComputedStyle(element);
  const color = style.outlineColor.match(/[0-9.]+/g).map(Number);
  const [width, offset] = [parseFloat(style.outlineWidth), parseFloat(style.outlineOffset)];
  const [left, top, right, bottom] =
    [box.left - x, box.top - y, box.right - x, box.bottom - y].map(Math.round);
  // 4 px of each corner do not count, and less on the side of a link with one digit.
  const least = Math.min(4, Math.floor(Math.min(right - left, bottom - top) / 4));
  const [topLeft, topRight, bottomLeft, bottomRight] =
    ["TopLeft", "TopRight", "BottomLeft", "BottomRight"].map((corner) => {
      const radius = parseFloat(style[`border${corner}Radius`]);
      return Math.max(least, Math.ceil(Math.min(radius, (bottom - top) / 2)));
    });
  // Each function gives the pixel at a place along the side and at a distance from the edge.
  const sides = {
    top: [left + topLeft, right - topRight, (place, away) => [place, top - 1 - away]],
    right: [top + topRight, bottom - bottomRight, (place, away) => [right + away, place]],
    bottom: [left + bottomLeft, right - bottomRight, (place, away) => [place, bottom + away]],
    left: [top + topLeft, bottom - bottomLeft, (place, away) => [left - 1 - away, place]],
  };
  const pixel = ([across, down], from = image) =>
    across < 0 || down < 0 || across >= from.width || down >= from.height
    ? null : [...from.data.subarray(4 * (down * from.width + across)).subarray(0, 3)];
  const drawn = (place) => {
    const found = pixel(place);
    return found !== null && `${found}` !== `${pixel(place, bare)}`
      && found.every((value, channel) => Math.abs(value - color[channel]) < 24);
  };
  const most = (values) => {
    const counts = new Map();
    values.forEach((value) => counts.set(value, (counts.get(value) ?? 0) + 1));
    return [...counts].sort((one, other) => other[1] - one[1])[0]?.[0];
  };
  const straight = Object.entries(sides).filter(([, [start, end]]) => end > start);
  return Object.fromEntries(straight.map(([side, [start, end, at]]) => {
    const places = Array.from({ length: end - start }, (_, step) => start + step);
    const full = places.filter((place) => {
      const across = Array.from({ length: width + 2 }, (_, step) => at(place, offset - 1 + step));
      return across.filter(drawn).length >= width;
    });
    // A place out of the screen has no color, and the outline color stands for it.
    const next = (away) => most(places.map((place) => pixel(at(place, away)))
      .filter((found) => found !== null).map((found) => `rgb(${found})`)) ?? style.outlineColor;
    const drawnWell = width >= 2 && style.outlineStyle === "solid";
    return [side, [drawnWell ? full.length / places.length : 0,
      style.outlineColor, next(offset - 2), next(offset + width + 1)]];
  }));
}"""


def _as_hex(color: str) -> str:
    """A computed CSS color as the hex value of a token."""
    return Color(color).convert("srgb").to_string(hex=True)


def _read_colors(
    page: Page, selectors: tuple[str, ...], script: str = _READ_COLORS
) -> dict[str, tuple[str, str]]:
    """The text color and the ground of each selector of the page, as hex values."""
    found: dict[str, list[str]] = page.evaluate(script, list(selectors))
    return {
        selector: (_as_hex(color), _as_hex(ground)) for selector, (color, ground) in found.items()
    }


def _low_contrast(
    colors: dict[str, tuple[str, str]], least: float = 4.5
) -> dict[str, tuple[str, str, float]]:
    """The parts with less than `least`:1 on their ground, with the ratio to two places."""
    ratios = {
        part: (color, ground, Color(color).contrast(ground, method="wcag21"))
        for part, (color, ground) in colors.items()
    }
    return {
        part: (color, ground, round(ratio, 2))
        for part, (color, ground, ratio) in ratios.items()
        if ratio < least
    }


def _focus_outline_faults(page: Page, stops: tuple[str, ...]) -> dict[str, object]:
    """Focus stops whose text is under 4.5:1, or whose outline is missing, too thin, without offset,
    or under 3:1 against the surrounding ground."""
    faults: dict[str, object] = {}
    for stop in stops:
        page.focus(stop)
        focused = _low_contrast(_read_colors(page, (stop,)))
        style, width, offset, color, surround = page.evaluate(
            "(selector) => {"
            "  const el = document.querySelector(selector);"
            "  const st = getComputedStyle(el);"
            "  let node = el.parentElement;"
            "  let bg = 'white';"
            "  while (node) {"
            "    const fill = getComputedStyle(node).backgroundColor;"
            "    if (!fill.endsWith(', 0)')) { bg = fill; break; }"
            "    node = node.parentElement;"
            "  }"
            "  return [st.outlineStyle, parseFloat(st.outlineWidth),"
            "    parseFloat(st.outlineOffset), st.outlineColor, bg];"
            "}",
            stop,
        )
        ratio = Color(color).contrast(_as_hex(surround), method="wcag21")
        if focused or style != "solid" or width < 2 or offset < 1 or ratio < 3:
            faults[f"focus {stop}"] = (focused, style, width, offset, color, round(ratio, 2))
    return faults


def _with_and_without_outline(page: Page, stop: str, clip: FloatRect) -> tuple[bytes, bytes]:
    """A part of the page as an image, with the outline of `stop` and with a transparent outline."""
    color = "(element, value) => element.style.setProperty('outline-color', value, 'important')"
    with_outline = page.screenshot(clip=clip)
    page.eval_on_selector(stop, color, "transparent")
    without = page.screenshot(clip=clip)
    page.eval_on_selector(stop, color, "")
    return with_outline, without


def _drawn_outline_faults(page: Page, stops: tuple[str, ...]) -> dict[str, object]:
    """The sides of the focus outline that a reader does not see. Such a side has less than 90 % of
    its length on the screen, or less than 3:1 on both colors next to it."""
    faults: dict[str, object] = {}
    for stop in stops:
        page.focus(stop)
        page.evaluate("() => document.getAnimations().forEach((animation) => animation.finish())")
        box: dict[str, float] = page.evaluate(_OUTLINED_BOX, stop)
        # 10 px around the box, as whole pixels of the screen.
        left, top = (max(0, math.floor(box[side]) - 10) for side in ("left", "top"))
        clip: FloatRect = {
            "x": left,
            "y": top,
            "width": math.ceil(box["right"]) + 10 - left,
            "height": math.ceil(box["bottom"]) + 10 - top,
        }
        shots = [
            base64.b64encode(shot).decode("ascii")
            for shot in _with_and_without_outline(page, stop, clip)
        ]
        sides: dict[str, tuple[float, str, str, str]] = page.evaluate(
            _READ_OUTLINE, [stop, shots, left, top, box]
        )
        for side, (share, color, inside, outside) in sides.items():
            ratio = max(
                Color(color).contrast(next_to, method="wcag21") for next_to in (inside, outside)
            )
            if share < 0.9 or ratio < 3:
                faults[f"{stop} {side}"] = (round(share, 2), round(ratio, 2))
    return faults


def _button_state_faults(page: Page, theme: ThemeMode) -> dict[str, object]:
    """The states of the login page that a reader cannot see. A button under the pointer has the
    text and the ground of the page in inverse video. A stop with the keyboard focus has an outline
    of 2 px or more in a color of 3:1 or more. The outline has an offset, so the panel is on each
    side of it."""
    values = tokens(theme)
    faults: dict[str, object] = {}
    for button in ("#sso", "#sign-in"):
        page.hover(button)
        hovered = _read_colors(page, (button,))[button]
        if hovered != (values["color-bg"], values["color-fg"]):
            faults[f"hover {button}"] = hovered
        page.mouse.move(0, 0)
    return faults | _focus_outline_faults(page, _LOGIN_STOPS)


def _state_faults(page: Page, theme: ThemeMode, *, at_rest: bool) -> dict[str, object]:
    """The states of the parts of `_STATES_PAGE` with the wrong colors, or with less than 4.5:1. With
    the bundle after the main styles, also the parts that do not keep their colors, and the wrong
    lines of the menu."""
    values = tokens(theme)
    states = _read_states(page, (*_STATE_COLORS, *_KEPT_PARTS))
    faults: dict[str, object] = {}
    if at_rest:
        for part in _KEPT_PARTS:
            found = {state: colors[part] for state, colors in states.items()}
            if len(set(found.values())) > 1:
                faults[f"kept {part}"] = found
        lines: list[str] = page.evaluate(_READ_MENU_LINES)
        wanted_lines = [values[name] for name in ("color-border-strong", *["color-border"] * 2)]
        if [_as_hex(line) for line in lines] != wanted_lines:
            faults["menu lines"] = lines
    for part, (rest, focus, pointer) in _STATE_COLORS.items():
        wanted = {
            "rest": rest if at_rest else None,
            "focus": focus,
            "pointer": pointer,
            "pressed": pointer,
        }
        for state, expected in wanted.items():
            if expected is None:
                continue
            text, ground = expected
            color, behind = states[state][part]
            if (
                color != values[text]
                or (ground and behind != values[ground])
                or _low_contrast({part: (color, behind)})
            ):
                faults[f"{state} {part}"] = (color, behind)
    return faults


def _read_states(page: Page, parts: tuple[str, ...]) -> dict[str, dict[str, tuple[str, str]]]:
    """For each state, the text color and the ground of each part. The states are at rest, with the
    focus, under the pointer, and pressed. A pressed part has the pointer and also the focus."""
    # The parts are all in a viewport of this height, so the pointer reaches each without a scroll.
    page.set_viewport_size({"width": 1280, "height": 1600})
    states: dict[str, dict[str, tuple[str, str]]] = {
        "rest": _read_colors(page, parts),
        "focus": _read_colors(page, parts, _READ_FOCUSED),
        "pointer": {},
        "pressed": {},
    }
    centers: list[tuple[float, float]] = page.evaluate(_READ_CENTERS, list(parts))
    for part, center in zip(parts, centers, strict=True):
        page.mouse.move(*center)
        states["pointer"] |= _read_colors(page, (part,))
        page.mouse.down()
        states["pressed"] |= _read_colors(page, (part,))
        page.mouse.up()
    return states


def _open_argocd_page(
    page: Page,
    markup: str,
    theme: ThemeMode | None,
    *,
    system: ThemeMode,
    mode: HostedThemeMode = "auto",
    bundle_place: int = 1,
    body_ground: str = "",
) -> None:
    """Load `markup` with the theme class of Argo CD, the system theme and the styles of Argo CD.
    `bundle_place` is the place of the bundle in the order main styles, login styles."""
    styles = [(_ARGOCD_UI_DIR / name).read_text(encoding="utf-8") for name in _ARGOCD_STYLES]
    styles.insert(bundle_place, hosted_css("argocd", mode))
    head = "".join(f"<style>{style}</style>" for style in styles)
    theme_element = f'<div class="theme-{theme}"></div>' if theme else ""
    body = markup.replace("{theme_element}", theme_element).replace("{theme}", str(theme))
    page.emulate_media(color_scheme=system)
    page.mouse.move(0, 0)
    page.set_content(
        f"<!doctype html><html><head>{head}</head>"
        f'<body style="background: {body_ground}">{body}</body></html>'
    )


def _phosphor_colors() -> list[str]:
    """The CSS name of each color token of the phosphor layer (docs/DESIGN.md, "Tokens of the
    layer")."""
    rows = next(rows for header, *rows in tables(DESIGN_SPEC) if header == _LAYER_HEADER)
    return [
        css_name(name.strip("`")) for name, *_cells in rows if name.strip("`").startswith("color.")
    ]


def _hosted_section() -> str:
    """The text of the section "Hosted service UIs" of the design spec."""
    text = DESIGN_SPEC.read_text(encoding="utf-8")
    return text.partition("\n## Hosted service UIs\n")[2].partition("\n## ")[0]


def _map_text(service: HostedService) -> str:
    """The hand-written map of a hosted UI, with no comments."""
    text = (PACKAGE_DESIGN_DIR / "css" / "hosted" / f"{service}.css").read_text(encoding="utf-8")
    return re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)


def test_hosted_css_bundles_tokens_and_service_maps() -> None:
    """`hosted_css()` returns light/dark/auto for Argo CD and an auto-only bundle for Gitea."""
    assert HOSTED_UIS == ("argocd", "gitea")

    argocd_auto = hosted_css("argocd", "auto")
    argocd_light = hosted_css("argocd", "light")
    argocd_dark = hosted_css("argocd", "dark")
    for css in (argocd_auto, argocd_light, argocd_dark):
        assert "--color-bg:" in css
        assert "--color-fg:" in css
        assert "--color-accent:" in css
        assert "--font-family-sans:" in css

    dark_scope = ":root:has(.theme-dark) {"
    argocd_bundles = (argocd_auto, argocd_light, argocd_dark)
    assert [dark_scope in css for css in argocd_bundles] == [True, False, False]
    assert ["prefers-color-scheme" in css for css in argocd_bundles] == [False, False, False]
    assert "#ffffff" in argocd_light
    assert "#151514" in argocd_dark
    assert ".sidebar" in argocd_auto
    assert ".page__content-wrapper" in argocd_auto

    gitea_auto = hosted_css("gitea")
    assert gitea_auto == hosted_css("gitea", "auto")
    assert "--color-body:" in gitea_auto
    assert "--color-border: var(--color-border)" not in gitea_auto
    assert "--color-secondary: var(--color-border)" in gitea_auto
    assert "@import" not in gitea_auto
    assert "--is-dark-theme" not in gitea_auto
    assert 'html[data-theme="gitea-light"]' in gitea_auto
    assert 'html[data-theme="gitea-dark"]' in gitea_auto
    assert 'html[data-theme="gitea-auto"]' in gitea_auto
    assert "@media (prefers-color-scheme: dark)" in gitea_auto
    assert not (PACKAGE_DESIGN_DIR / "hosted" / "gitea-light.css").exists()
    assert not (PACKAGE_DESIGN_DIR / "hosted" / "gitea-dark.css").exists()


def test_each_hosted_bundle_holds_each_phosphor_color_of_each_theme() -> None:
    """Each bundle declares the nine color variables of the phosphor layer with the built value
    of each theme that it serves (#10920)."""
    colors = _phosphor_colors()
    bundles: dict[str, tuple[str, ...]] = {
        hosted_css("argocd", "auto"): THEME_MODES,
        hosted_css("argocd", "light"): ("light",),
        hosted_css("argocd", "dark"): ("dark",),
        hosted_css("gitea"): THEME_MODES,
    }
    absent = [
        (theme, name)
        for css, themes in bundles.items()
        for theme in themes
        for name in colors
        if f"--{name}: {tokens(theme)[name]};" not in css
    ]

    assert (len(colors), len(bundles), absent) == (9, 4, [])


def test_each_hosted_map_reads_the_phosphor_colors_that_the_spec_lists() -> None:
    """The table of the section "Hosted service UIs" has one row for each color of the phosphor
    layer. A cell names the part of the UI that shows the color, and `-` when the option of the
    UI cannot show it. Each map reads the colors of its column, and no other color of the layer."""
    colors = _phosphor_colors()
    section = _hosted_section()
    rows = next(rows for header, *rows in tables(DESIGN_SPEC) if header == _HOSTED_PHOSPHOR_HEADER)
    listed = {
        service: {
            css_name(row[0].strip("`")) for row in rows if row[column].strip() not in ("", "-")
        }
        for column, service in enumerate(HOSTED_UIS, start=1)
    }
    read = {
        service: set(_VAR_NAME.findall(_map_text(service))) & set(colors) for service in HOSTED_UIS
    }

    assert [css_name(row[0].strip("`")) for row in rows] == colors
    assert [option for option in _UPSTREAM_OPTIONS if option not in section] == []
    assert (listed, read) == (
        {
            "argocd": {"color-phosphor"},
            "gitea": {"color-phosphor", "color-screen"},
        },
        listed,
    )


def test_the_gitea_map_puts_the_screen_behind_the_console_and_the_code_view_only() -> None:
    """Of the variables that the Gitea map sets, only `--color-console-bg` and `--color-code-bg`
    take `color.screen`. The map sets each of the nine console variables to its token, so no
    console text and no console border keeps a color that Gitea made for another background."""
    declared = dict(
        re.findall(
            r"^\s*(--[a-z0-9-]+):\s*var\(--([a-z0-9-]+)\);", _map_text("gitea"), re.MULTILINE
        )
    )

    assert (
        sorted(name for name, token in declared.items() if token == "color-screen"),
        {name: declared.get(name) for name in _GITEA_SCREEN},
    ) == (["--color-code-bg", "--color-console-bg"], _GITEA_SCREEN)


def test_hosted_css_rejects_unknown_service_or_mode() -> None:
    """Unsupported hosted UI service names or modes raise `ValidationError`."""
    assert set(THEME_MODES) == {"light", "dark"}
    assert "homepage" not in _HOSTED_SERVICE_MODES
    bad_service: Any = "prometheus"
    bad_mode: Any = "sepia"
    bad_homepage: Any = "homepage"
    for service in (bad_service, bad_homepage):
        with pytest.raises(ValidationError, match="Unsupported hosted UI service"):
            hosted_css(service, "auto")
    with pytest.raises(ValidationError, match="Unsupported hosted UI theme mode"):
        hosted_css("argocd", bad_mode)
    for service in ("gitea",):
        for mode in ("light", "dark"):
            with pytest.raises(ValidationError, match="Unsupported hosted UI theme mode"):
                hosted_css(service, mode)  # type: ignore[arg-type]


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_gitea_stylesheet_computes_properties_per_theme_and_preserves_tritanopia_focus(
    chrome_page: Page,
) -> None:
    """Gitea override defines every mapped property for base themes and leaves color-vision themes intact."""
    gitea_css = hosted_css("gitea")
    map_text = (PACKAGE_DESIGN_DIR / "css" / "hosted" / "gitea.css").read_text(encoding="utf-8")
    mapped_properties = re.findall(r"^\s*(--[a-z0-9-]+):", map_text, re.MULTILINE)
    assert mapped_properties

    page = chrome_page
    for theme, scheme in (
        ("gitea-light", "light"),
        ("gitea-dark", "dark"),
        ("gitea-auto", "light"),
        ("gitea-auto", "dark"),
    ):
        page.emulate_media(color_scheme=scheme)  # type: ignore[arg-type]
        page.set_content(
            f"<!doctype html><html data-theme='{theme}'><head><style>{gitea_css}</style></head><body><input type='text'></body></html>"
        )
        values: dict[str, str] = page.evaluate(
            "(props) => Object.fromEntries(props.map((p) => [p, getComputedStyle(document.documentElement).getPropertyValue(p).trim()]))",
            mapped_properties,
        )
        missing = [prop for prop, val in values.items() if not val]
        assert missing == [], f"{theme} ({scheme}) missing properties: {missing}"

    page.emulate_media(color_scheme="light")
    page.set_content(
        f"<!doctype html><html data-theme='gitea-light-tritanopia'><head><style>{gitea_css}</style></head><body><input type='text'></body></html>"
    )
    body_color = page.evaluate(
        "() => getComputedStyle(document.documentElement).getPropertyValue('--color-body').trim()"
    )
    assert body_color == ""
    page.keyboard.press("Tab")
    outline_style = page.evaluate(
        "() => getComputedStyle(document.querySelector('input')).outlineStyle"
    )
    assert outline_style != "none"


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_selected_state_of_each_hosted_ui_shows_the_phosphor_color_in_both_themes(
    chrome_page: Page,
) -> None:
    """The open page of the Argo CD sidebar and the open tab of Gitea have `color.phosphor`, also
    under the pointer and with the focus, and also when the rule of the upstream stylesheet comes
    after the bundle. `gitea-auto` reads the system theme. Argo CD reads a class, so the test gives
    it the opposite system theme. The left border of the Argo CD item has the same color. The
    background that the map gives the element keeps the text at 4.5:1 or more."""
    page = chrome_page
    read = (
        "(selector) => { const style = getComputedStyle(document.querySelector(selector));"
        " return [style.color, style.backgroundColor, style.borderLeftColor]; }"
    )

    found: dict[tuple[str, str], dict[str, str]] = {}
    expected: dict[tuple[str, str], dict[str, str]] = {}
    ratios: dict[tuple[str, str], float] = {}
    for service, (root, markup, upstream, background, border) in _SELECTED_STATES.items():
        selector = "a"
        for theme in THEME_MODES:
            opposite: ThemeMode = "light" if theme == "dark" else "dark"
            page.emulate_media(color_scheme=theme if service == "gitea" else opposite)
            page.mouse.move(0, 0)
            page.set_content(
                f"<!doctype html><html {root.format(theme=theme)}><head>"
                f"<style>{hosted_css(service)}</style><style>{upstream}</style></head>"
                f"<body>{markup.format(theme=theme)}</body></html>"
            )
            color, fill, edge = page.evaluate(read, selector)
            page.hover(selector)
            under_pointer = page.evaluate(read, selector)[0]
            page.mouse.move(0, 0)
            page.focus(selector)
            with_focus = page.evaluate(read, selector)[0]
            values = tokens(theme)
            phosphor = str(values["color-phosphor"])
            found[service, theme] = {
                "color": _as_hex(color),
                "hover": _as_hex(under_pointer),
                "focus": _as_hex(with_focus),
                "background": _as_hex(fill) if background else "",
                "border": _as_hex(edge) if border else "",
            }
            expected[service, theme] = {
                "color": phosphor,
                "hover": phosphor,
                "focus": phosphor,
                "background": str(values[background]) if background else "",
                "border": str(values[border]) if border else "",
            }
            if background:
                ratios[service, theme] = Color(color).contrast(fill, method="wcag21")

    assert (found, {key: ratio for key, ratio in ratios.items() if ratio < 4.5}) == (expected, {})
    assert len(ratios) == 2


def test_homepage_files_and_configs_are_absent() -> None:
    """Homelab runs a Vue start page and loads no Homepage bundle, so the repository holds no
    Homepage stylesheet, token layer, token-only map or Style Dictionary config (#11017)."""
    assert (
        sorted(
            path.relative_to(REPO_ROOT).as_posix()
            for path in (
                PACKAGE_DESIGN_DIR / "hosted" / "homepage.css",
                PACKAGE_DESIGN_DIR / "hosted" / "tokens-homepage-light.css",
                PACKAGE_DESIGN_DIR / "hosted" / "tokens-homepage-dark.css",
                PACKAGE_DESIGN_DIR / "css" / "hosted" / "homepage.css",
                REPO_ROOT / "design" / "sd" / "hosted" / "homepage-light.json",
                REPO_ROOT / "design" / "sd" / "hosted" / "homepage-dark.json",
            )
            if path.exists()
        )
        == []
    )


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_argocd_login_page_has_one_ground_and_readable_text_for_each_theme_pair(
    chrome_page: Page,
) -> None:
    """The login page takes the theme from the class of Argo CD for each system theme, and it is
    light with no such class. The panel, the word between the two login ways and the fields have
    `color.bg`. Each text has 4.5:1 or more, also under the pointer and with the focus, and a
    reader sees each of these states. The labels and the lines have the token colors. The color
    scheme of the native controls is the same theme. This holds with the bundle before, between
    and after the styles of Argo CD."""
    page = chrome_page
    faults: dict[tuple[str, str, int], dict[str, object]] = {}
    for system in THEME_MODES:
        for theme in _ARGOCD_THEMES:
            for place in range(len(_ARGOCD_STYLES) + 1):
                _open_argocd_page(page, _LOGIN_PAGE, theme, system=system, bundle_place=place)
                expected = theme or "light"
                values = tokens(expected)
                fault: dict[str, object] = {
                    f"ground {part}": found
                    for part, (_, found) in _read_colors(page, _LOGIN_GROUNDS).items()
                    if found != values["color-bg"]
                }
                texts = _read_colors(page, _LOGIN_TEXTS)
                fault |= _low_contrast(texts)
                fault |= {
                    f"muted {part}": texts[part]
                    for part in ('label[for="password"]', ".login__saml-separator > span")
                    if texts[part][0] != values["color-fg-muted"]
                }
                scheme = page.evaluate(
                    "() => getComputedStyle(document.querySelector('#username')).colorScheme"
                )
                if scheme != expected:
                    fault["color-scheme"] = scheme
                fault |= _button_state_faults(page, expected)
                page.focus("#username")
                label = _low_contrast(_read_colors(page, ('label[for="username"]',)))
                fault |= {f"focus {part}": found for part, found in label.items()}
                edges = page.evaluate(
                    "() => ['#username', '#password', '.login__saml-separator'].map((part) =>"
                    " getComputedStyle(document.querySelector(part)).borderBottomColor)"
                )
                lines = ("color-focus", "color-border-strong", "color-border")
                if [_as_hex(edge) for edge in edges] != [values[name] for name in lines]:
                    fault["lines"] = edges
                if fault:
                    faults[system, str(theme), place] = fault

    assert faults == {}


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_argocd_login_field_that_the_browser_filled_follows_a_change_of_the_theme(
    chrome_page: Page,
) -> None:
    """Argo CD holds the ground of a filled field for 5000 s. When the theme class changes with the
    login page open, the field is on the ground of the new theme and its text has 4.5:1 or more."""
    page = chrome_page
    fields = ("#username", "#password")
    cdp = page.context.new_cdp_session(page)
    cdp.send("DOM.enable")
    cdp.send("CSS.enable")
    faults: dict[tuple[str, str, int], dict[str, object]] = {}
    for start in THEME_MODES:
        end: ThemeMode = "light" if start == "dark" else "dark"
        for place in range(len(_ARGOCD_STYLES) + 1):
            _open_argocd_page(page, _LOGIN_PAGE, start, system=start, bundle_place=place)
            root = cdp.send("DOM.getDocument")["root"]["nodeId"]
            for field in fields:
                node = cdp.send("DOM.querySelector", {"nodeId": root, "selector": field})
                cdp.send(
                    "CSS.forcePseudoState",
                    {"nodeId": node["nodeId"], "forcedPseudoClasses": ["autofill"]},
                )
            held = page.evaluate(
                "() => getComputedStyle(document.querySelector('#username')).transitionDuration"
            )
            assert held == "5000s"
            for theme in (start, end):
                page.evaluate(
                    "(theme) => { document.querySelector('#app > :first-child').className ="
                    " `theme-${theme}`; }",
                    theme,
                )
                colors = _read_colors(page, fields)
                fault: dict[str, object] = dict(_low_contrast(colors))
                fault |= {
                    f"ground {field}": ground
                    for field, (_, ground) in colors.items()
                    if ground != tokens(theme)["color-bg"]
                }
                if fault:
                    faults[start, theme, place] = fault

    assert faults == {}


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_argocd_page_follows_the_theme_class_and_not_the_system_theme(chrome_page: Page) -> None:
    """A page inside the layout of Argo CD has the colors of its theme class for each system theme,
    so its text has 4.5:1 or more on the grounds of the bundle and of Argo CD. The icon of each
    item of the sidebar has the color of the item and 3:1 or more."""
    page = chrome_page
    faults: dict[tuple[str, str], dict[str, object]] = {}
    for system in THEME_MODES:
        for theme in THEME_MODES:
            _open_argocd_page(page, _LAYOUT_PAGE, theme, system=system)
            colors = _read_colors(page, _LAYOUT_TEXTS)
            fault: dict[str, object] = dict(_low_contrast(colors))
            icons = _read_colors(page, tuple(f"{item} > i" for item in _SIDEBAR_ITEMS))
            fault |= _low_contrast(icons, 3)
            if list(icons.values()) != [colors[item] for item in _SIDEBAR_ITEMS]:
                fault["icons"] = icons
            if colors["#text"] != (tokens(theme)["color-fg"], tokens(theme)["color-bg"]):
                fault["page"] = colors["#text"]
            scheme = page.evaluate("() => getComputedStyle(document.body).colorScheme")
            if scheme != theme:
                fault["color-scheme"] = scheme
            if fault:
                faults[system, theme] = fault

    assert faults == {}


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_argocd_focus_outline_shows_its_four_sides_on_each_link_and_button(
    chrome_page: Page,
) -> None:
    """The reader sees the four sides of the focus outline on each link and button of the layout, in
    each theme. No parent cuts the outline and no element covers it. On the shared side of a split
    button, the outline is on the other half, which has the same color as the outline. At the width of
    this test, an outside outline of the revision link shows no side."""
    page = chrome_page
    page.set_viewport_size({"width": 1100, "height": 1000})
    faults: dict[str, dict[str, object]] = {}
    for theme in THEME_MODES:
        _open_argocd_page(page, _LAYOUT_PAGE, theme, system=theme)
        fault = _drawn_outline_faults(page, _LAYOUT_STOPS)
        if fault:
            faults[theme] = fault

    assert faults == {}


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_argocd_focus_outline_covers_no_part_of_a_link_or_button(chrome_page: Page) -> None:
    """Each link and button with an outside outline looks the same inside its box with the outline and
    without it. An inside outline covers most of an icon or of a number with one digit."""
    page = chrome_page
    page.set_viewport_size({"width": 1100, "height": 1000})
    covered: list[tuple[str, str]] = []
    for theme in THEME_MODES:
        _open_argocd_page(page, _LAYOUT_PAGE, theme, system=theme)
        for stop in _OUTSIDE_STOPS:
            page.focus(stop)
            page.evaluate(
                "() => document.getAnimations().forEach((animation) => animation.finish())"
            )
            box: dict[str, float] = page.evaluate(_OUTLINED_BOX, stop)
            clip: FloatRect = {
                "x": box["left"],
                "y": box["top"],
                "width": box["right"] - box["left"],
                "height": box["bottom"] - box["top"],
            }
            with_outline, without = _with_and_without_outline(page, stop, clip)
            if with_outline != without:
                covered.append((theme, stop))

    assert covered == []


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_argocd_shows_no_focus_outline_after_a_mouse_click(chrome_page: Page) -> None:
    """A click with the mouse puts the focus on a link or a button and shows no outline. In a link
    that holds a button, the button gets the click and the focus."""
    page = chrome_page
    page.set_viewport_size({"width": 1100, "height": 1000})
    outlines: dict[tuple[str, str], tuple[bool, str]] = {}
    for theme in THEME_MODES:
        _open_argocd_page(page, _LAYOUT_PAGE, theme, system=theme)
        for stop in _LAYOUT_STOPS:
            page.click(stop)
            focused, style = page.evaluate(
                "(selector) => [document.querySelector(selector).contains(document.activeElement),"
                " getComputedStyle(document.activeElement).outlineStyle]",
                stop,
            )
            outlines[theme, stop] = (focused, style)

    assert {stop: seen for stop, seen in outlines.items() if seen != (True, "none")} == {}


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_argocd_form_labels_are_readable_with_and_without_the_focus(chrome_page: Page) -> None:
    """The label of a form field has `color.fg-muted`, and `color.accent` while its field has the
    focus. Each has 4.5:1 or more in each theme, with the bundle before, between and after the
    styles of Argo CD."""
    page = chrome_page
    labels = tuple(f'label[for="{field}"]' for field in _FORM_FIELDS)
    faults: dict[tuple[str, int], dict[str, object]] = {}
    for theme in THEME_MODES:
        muted, accent = (tokens(theme)[name] for name in ("color-fg-muted", "color-accent"))
        for place in range(len(_ARGOCD_STYLES) + 1):
            _open_argocd_page(page, _LAYOUT_PAGE, theme, system=theme, bundle_place=place)
            at_rest = _read_colors(page, labels)
            with_focus: dict[str, tuple[str, str]] = {}
            for field, label in zip(_FORM_FIELDS, labels, strict=True):
                page.focus(f"#{field}")
                with_focus |= _read_colors(page, (label,))
            fault: dict[str, object] = {
                f"{state} {label}": (color, ground)
                for state, token, colors in (
                    ("rest", muted, at_rest),
                    ("focus", accent, with_focus),
                )
                for label, (color, ground) in colors.items()
                if color != token or label in _low_contrast(colors)
            }
            if fault:
                faults[theme, place] = fault

    assert faults == {}


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_argocd_links_buttons_and_menu_items_are_readable_in_each_state(chrome_page: Page) -> None:
    """Each kind of link, button and menu item has the tokens of its state, and its text has 4.5:1 or
    more, in each theme. At rest, the bundle comes after the main styles, as in Argo CD. In each other
    state, also while the reader presses the part, the order of the styles has no effect.

    A sidebar item, a notice, a status link, a tab and a table cell keep their colors in each state.
    A disabled split button, a toggle that is on and a regex button with an invalid pattern do too.
    The ground of a menu is the ground of the page. So a line of `color.border-strong` shows the menu,
    and a line of `color.border` is between its items."""
    faults: dict[tuple[str, int], dict[str, object]] = {}
    for theme in THEME_MODES:
        for place in (0, len(_ARGOCD_STYLES)):
            _open_argocd_page(chrome_page, _STATES_PAGE, theme, system=theme, bundle_place=place)
            if fault := _state_faults(chrome_page, theme, at_rest=place > 0):
                faults[theme, place] = fault

    assert faults == {}


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_argocd_error_page_is_readable_on_the_ground_that_the_layout_leaves(
    chrome_page: Page,
) -> None:
    """When Argo CD fails, it draws an error page with no theme class. The background that the
    dark layout wrote on the body stays there, and the text has 4.5:1 or more."""
    page = chrome_page
    markup = '<div id="app"><p>Something went wrong!</p><p><a href="#">Report</a></p></div>'
    low = {}
    for system in THEME_MODES:
        _open_argocd_page(page, markup, None, system=system, body_ground="#100f0f")
        low[system] = _low_contrast(_read_colors(page, ("p", "a")))

    assert low == {"light": {}, "dark": {}}


@pytest.mark.browser
@pytest.mark.live("google-chrome", "node")
def test_each_standalone_argocd_bundle_keeps_its_theme_and_its_color_scheme(
    chrome_page: Page,
) -> None:
    """`argocd-light.css` and `argocd-dark.css` hold one theme: no class and no system theme
    changes the tokens or the color scheme."""
    page = chrome_page
    found = set()
    for mode in THEME_MODES:
        for system in THEME_MODES:
            for theme in _ARGOCD_THEMES:
                _open_argocd_page(page, _LOGIN_PAGE, theme, system=system, mode=mode)
                scheme = page.evaluate("() => getComputedStyle(document.body).colorScheme")
                found.add((mode, scheme, _read_colors(page, (".login__box",))[".login__box"][1]))

    assert found == {(mode, mode, tokens(mode)["color-bg"]) for mode in THEME_MODES}
