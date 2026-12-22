# Design: #10918

The frame has four sources. `phosphor.css` gives the components. The templates of `overrides/` put the classes of the components into the markup where a small template or a block permits it. The option `pymdownx.highlight.css_class` gives each code block the class of the screen panel. `theme.css` sets the look of each part that keeps the markup of the theme.

The stage writes `phosphor.css`. `zensical.toml` names `docs/assets/css/phosphor.css` in `extra_css`, and `stage_site` writes `export_text("phosphor.css")` to that path of the staged pages. The repository holds no copy under `docs/`, so the site always has the stylesheet of the design package at the commit of the build, and a change of `phosphor.css` needs no second file. A site that does not name the path gets no file.

The theme sets the root font size to 125 %, and to 137.5 % and 150 % in a window from 1600 px and from 2000 px. A token with a length in rem is then too large in `phosphor.css`. `theme.css` keeps the root font size at 125 % at each width. On the body element it holds each such token divided by 1.25 under a second name (`--docs-space-6`), and each child of the body element takes that value under the name of the token (`--space-6`). Two steps are necessary, because a custom property cannot read its own name on one element. The dark token file sets its values on the body element, so the division reads the values of the scheme in use. The two band sizes have a length in rem in the light theme only, thus their two lines are under the selector of the light scheme. `tests/docs/test_site_theme.py` reads the three token files and fails when a token with a length in rem has no line. An `@media` width in rem does not change with the root font size, so the breakpoints stay 40rem and 75rem.

The brand is `partials/logo.html`: the name of the site in a `phosphor-menu__brand` with a `phosphor-menu__cursor`. The theme puts the partial in the link to the home page. `theme.css` shows that link at each width and hides the plain name of the site, which the theme shows a second time. The drawer of a narrow window keeps the plain name and hides the link.

The kicker is the block `content` of `main.html`: a `phosphor-rule` with the kicker `$ cat` and the path of the source file, then the content of the theme. The path is `page.edit_url` without `repo_url` and `edit_uri`. A page with no edit link gets no rule.

An `h2` is a section, as in `docs-site.css`: `space.16` above it, a 1 px rule and `space.6` padding. A document that puts a line (`---`) before an `h2` keeps that line as the rule of the section. The rules for headings select the children of the text column only, so a heading in a card or in the 404 page keeps the rule of its component.

The copy button of the theme is in the `pre` element. `theme.css` puts it in the top right corner of the text area, beside the feed strip, so it covers no feed hole. A line that fills the panel goes under the button until the reader scrolls the line, as in the theme.

A page has no index cards. A card needs a `<div>` in the Markdown source, and the Vue renderer, which builds the published site from the same source, shows HTML as text.

The open page of the navigation has `color.phosphor` on no background. The rule of `theme.css` holds the selector of the theme for the open page (`.md-nav--primary .md-nav__item .md-nav__link--active`), because that selector outranks a shorter one. The search button keeps `color.surface` on hover and with focus, where the theme puts `color.fg` on a muted background. No rule sets `order`, so the order on the screen is the order of the keyboard focus.

The layout check gets the parts of the frame from one script in the page: each selector with no element, the text of the kicker, the font of the brand, the count of code blocks that are not in a screen panel, the width of an element of `var(--space-6)`, and the color and the background of the open page of the navigation.

## Differences from the concept

- The header, the tabs and the navigation keep the markup of the theme. They have the fonts and the colors of the menu bar from `theme.css`, and they do not have the class `phosphor-menu`. The menu bar has two rows: the brand with the tools of the theme, and the tabs.
- A tab has no hot key in brackets, and the menu has no call-to-action item.
- The search is the button and the dialog of the theme. The dialog is in a shadow root with its own colors, sizes and corner radius, so a stylesheet of the site cannot set its look. The theme switch is the one icon of the theme, and the header shows the repository facts of the theme.
- A page has the navigation column and the column "On this page" of the theme. The concept has one column.
- A page has one section rule with a kicker, above its `h1`. An `h2` has a rule with no kicker, as in the sites of the Vue renderer.
- A page has no hero, no terminal lines and no line art: each page is a document.
- No page has cards.
- A code block keeps its syntax colors and the copy button of the theme.
- A page keeps the path line, the edit button and the view button of the theme above its text.
- The footer holds the links to the previous and the next page, the build data and the 88x31 button.
- A GitHub alert (`> [!IMPORTANT]`) of the README shows as a quote, as before.

## Rejected alternatives

- **Index cards in `docs/index.md` with `md_in_html`.** Rejected: the Vue renderer builds the published site from the same file and shows each `<div>` as text.
- **Copy `partials/header.html` and `partials/tabs-item.html` to add the classes of the menu bar.** Rejected: the copies hold logic of the theme, and each release of the theme can change it.
- **Replace the class in the HTML of the header with a `replace` filter around `super()`.** Rejected: it changes text that the theme owns, and it stops with no error when the theme changes that text.
- **Set the root font size to 100 %.** Rejected: each length of the theme is in rem for a root font size of 125 %, so each part of the theme gets 20 % smaller.
- **Hold a copy of `phosphor.css` in `docs/assets/css/`.** Rejected: the copy and the file of the design package can differ.
- **Copy the rules of the screen panel into `theme.css` for the class `highlight`.** Rejected: the option `css_class` gives the class with no copy.
- **Add a script that puts the classes into the page.** Rejected: the frame then shows after the page, and a reader without scripts gets the old frame.
- **Open the 404 page in the layout check.** Rejected: the page loads its files from the path of the published site, and a second server path only for that page adds code to the check. The check reads the HTML.
