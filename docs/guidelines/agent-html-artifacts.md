# Agent HTML artifacts

Each HTML artifact and report uses the shared token stylesheet and layout from `devops_cli.design`.

## Stylesheet bundle

Inline `report_css()` inside a `<style>` element in `<head>`. The helper concatenates the base, light, dark, and explicit-dark token layers with the shared `report.css` layout rules so the artifact adapts to system theme preferences and supports explicit light or dark selection via `data-theme` on `<html>`.

## Fonts

Load Source Serif 4, Source Sans 3, and Source Code Pro from the Google Fonts css2 API with `display=swap`:

```html
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Source+Code+Pro:wght@400;600&family=Source+Sans+3:wght@400;600&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400&display=swap">
```

No other remote font host is permitted by the artifact Content Security Policy.

## Layout and accessibility

- Render tabular values with `tabular-nums lining-nums`, right-align numeric columns, and place `Table N-M.` captions above the table outside its scroll box.
- Wrap tables, code blocks, and static SVG charts in scroll boxes (`tabindex="0"`, `role="region"`, and an accessible label) so narrow screens never scroll sideways.
- Show status states with an inline SVG shape alongside a text label (`OK`, `Warn`, `Fail`, `Info`, `Not known`), never color alone.
