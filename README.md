# formdown

Formdown is a small markup language for embedding HTML forms in Markdown. A
Formdown document is a **strict superset of [GitHub Flavored
Markdown](https://github.github.com/gfm/)**: with no form elements it is ordinary
Markdown and renders identically on GitHub.

Form elements live in a ` ```formdown ` fenced code block, so a document stays
valid (and harmless) on platforms that don't understand Formdown.

```formdown
@form[action=/contact method=post]
@name(Your name): [text required]
@email(Email): [email required]
@message(Message): [textarea rows=5]
@send(Send message): [submit]
```

## This repository

- **[SPEC.md](SPEC.md)** — the Formdown specification (Core + optional Extensions).
- **[examples/](examples/)** — conformance fixtures: `*.formdown` sources and their
  exact rendered `*.html`.
- **[harness/](harness/)** — a language-agnostic conformance harness that checks any
  renderer against the fixtures: `python3 harness/conformance.py -- <renderer-command>`.
- **Implementations** — conforming **Core** renderers that reproduce the fixtures
  byte-for-byte:
  - **[python/](python/)** — `render_formdown_html(source) -> str`.
  - **[go/](go/)** — `formdown.RenderHTML(source string) string`.

The normative Core is defined by the reference implementation
[`formdown_renderer.py`](https://github.com/curtcox/Viewer/blob/dev/formdown_renderer.py).
The syntax surface draws on <https://formdown.dev/>.
