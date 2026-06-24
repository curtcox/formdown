# Formdown — Python implementation

A conforming **Core** Formdown renderer (SPEC.md §4–§7), with no third-party
dependencies (Python 3.10+).

| File | Purpose |
| --- | --- |
| [`formdown.py`](formdown.py) | The renderer. Public API: `render_formdown_html(source) -> str`. |
| [`formdown_cli.py`](formdown_cli.py) | stdin → stdout adapter for the [conformance harness](../harness/). |
| [`test_formdown.py`](test_formdown.py) | Tests: the fixture round-trip plus spec corners. |

## Use as a library

```python
from formdown import render_formdown_html

html = render_formdown_html("@form[action=/contact method=post]\n@email(Email): [email required]")
```

`source` is the text *between* the ` ```formdown ` fences (the contents of a
`*.formdown` file). The result is the Core HTML of §7, wrapped in
`<div class="formdown-document">…</div>` and ending with a single newline.

## Verify conformance

The renderer reproduces every `examples/*.html` fixture byte-for-byte (SPEC.md
§10.4):

```sh
# Against the language-agnostic harness:
python3 harness/conformance.py -- python3 python/formdown_cli.py

# The implementation's own tests (standalone, no deps):
python3 python/test_formdown.py
# or: pytest python/test_formdown.py
```

## Scope

Core only. Extensions (SPEC.md §8) are not implemented; per §8 they fall back to
Core behaviour — an unrecognised control type renders to nothing, and an `@` line
that is not a valid field becomes a paragraph.
