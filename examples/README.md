# Formdown examples

These files are conformance fixtures for [`../SPEC.md`](../SPEC.md). Each
`*.formdown` file holds the source of a single `formdown` fenced block (the text
*between* the ``` ```formdown ``` fences). Each `*.html` file is the exact output a
conforming **Core** renderer produces for that source, per the
[Rendering](../SPEC.md#7-rendering-normative) section.

| Source | Output | Demonstrates |
| ------ | ------ | ------------ |
| [01-plain-markdown.md](01-plain-markdown.md) | — | GFM compatibility: a document with no form elements is ordinary Markdown. |
| [02-contact.formdown](02-contact.formdown) | [02-contact.html](02-contact.html) | Form declaration, text/email/textarea inputs, `help`, a submit button. |
| [03-survey.formdown](03-survey.formdown) | [03-survey.html](03-survey.html) | `select`, `checkbox`, `radio`, `options`, default `value`, `layout=vertical`, headings inside a form. |
| [04-field-types.formdown](04-field-types.formdown) | [04-field-types.html](04-field-types.html) | Text-input family (`url`, `number`, `color`, `range`), `file` (auto `enctype`), boolean attrs. |

The `.html` fixtures were produced by the reference implementation,
[`formdown_renderer.py`](https://github.com/curtcox/Viewer/blob/dev/formdown_renderer.py).
Re-rendering any source MUST yield a byte-identical fixture.
