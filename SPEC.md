# Formdown Specification

**Version:** 0.1 (draft) · **Status:** Working draft · **Date:** 2026-06-24

Formdown is a small markup language for embedding HTML forms in Markdown
documents. A Formdown document is a **strict superset of [GitHub Flavored
Markdown](https://github.github.com/gfm/) (GFM)**: any document that contains no
Formdown form elements is ordinary GFM and renders identically on GitHub and in
any Formdown renderer.

This specification is built from three starting points:

- the syntax surface of <https://formdown.dev/>,
- the reference implementation
  [`formdown_renderer.py`](https://github.com/curtcox/Viewer/blob/dev/formdown_renderer.py)
  (the *Viewer* renderer), which defines the normative **Core**, and
- GFM, which defines everything outside of form blocks.

---

## 1. Conformance and terminology

The key words **MUST**, **MUST NOT**, **REQUIRED**, **SHOULD**, **SHOULD NOT**,
**MAY**, and **OPTIONAL** are to be interpreted as described in RFC 2119.

This document defines two conformance layers:

- **Core** (§4–§7) — REQUIRED. A *conforming Core renderer* MUST accept the Core
  syntax and produce the Core HTML defined in §7.
- **Extensions** (§8) — OPTIONAL. A *conforming renderer* MAY additionally
  support any subset of the Extensions. Extensions are derived from
  `formdown.dev` syntax that the reference implementation does not yet implement.

A renderer MUST advertise which layer(s) it implements. A renderer that
implements only Core is conforming. The fixtures in [`examples/`](examples/) are
normative for Core: re-rendering a `*.formdown` source MUST produce its
byte-identical `*.html` fixture.

### 1.1 Terminology

- **Document** — a complete Markdown text that may contain Formdown blocks.
- **Formdown block** — a fenced code block with the info string `formdown`
  (§3). Its contents are *Formdown source*.
- **Form block** — a `<form>`-producing region introduced by `@form` (§5.1).
- **Field** — a single form control, introduced by a *field line* (§5.2).
- **Descriptor** — the bracketed `[type attr=value …]` part of a field line.
- **Text node** — a heading, paragraph, or horizontal rule (§5.5).

---

## 2. Relationship to GitHub Flavored Markdown

Formdown adds **exactly one** construct to GFM: the `formdown` fenced code block
(§3). Everything else in a document is GFM and MUST be processed by a conforming
GFM processor.

The following guarantees hold:

1. **Superset.** Every valid GFM document is a valid Formdown document.
2. **Transparency.** A document containing no `formdown` fenced block renders
   identically under Formdown and under plain GFM.
3. **Graceful degradation.** On a platform that does not understand Formdown
   (e.g. github.com), a `formdown` block is displayed verbatim as a normal
   fenced code block. It never corrupts the surrounding document.

A renderer MUST NOT alter, reinterpret, or strip Markdown that lies outside a
`formdown` block.

See [`examples/01-plain-markdown.md`](examples/01-plain-markdown.md).

---

## 3. Embedding: the `formdown` fenced block

Form elements live inside a [GFM fenced code
block](https://github.github.com/gfm/#fenced-code-blocks) whose info string is
`formdown`:

````markdown
```formdown
@form[action=/contact method=post]
@email(Email): [email required]
@send(Send): [submit]
```
````

Rules:

- The info string MUST be exactly `formdown` (case-insensitive; leading/trailing
  whitespace ignored, consistent with GFM info-string parsing).
- The block MAY use either backtick (`` ``` ``) or tilde (`~~~`) fences, per GFM.
- The text between the fences is the *Formdown source* parsed per §4–§5.
- A document MAY contain any number of `formdown` blocks; each is parsed
  independently and produces its own document wrapper (§7.1).
- A renderer that does not support Formdown treats the block as an ordinary code
  block (guarantee §2.3).

> **Why a fenced block?** It is the only embedding that keeps a Formdown document
> valid, non-corrupting GFM on platforms without a Formdown renderer. Inline
> `@field:` syntax in the document body is reserved for a future Extension (§8.6)
> and is not part of Core.

---

## 4. Lexical structure of Formdown source

Formdown source is processed **line by line**. For each line, leading and
trailing whitespace is stripped before classification.

| If the stripped line… | …it is a |
| --- | --- |
| is empty | ignored (does **not** terminate a form block) |
| matches `@form[ … ]` (§5.1) | form declaration |
| begins with `@` **and** matches the field pattern (§5.2) | field line |
| begins with `#`, `##`, or `###` | heading (§5.5) |
| equals `---` | horizontal rule (§5.5) |
| anything else | paragraph (§5.5) |

A line beginning with `@` that does **not** match the field pattern is treated as
a paragraph, not an error.

### 4.1 Field-line pattern (normative)

A field line MUST match this regular expression (anchored to the whole stripped
line):

```
^@(?P<name>[a-zA-Z0-9_]+)(?:\((?P<label>[^)]*)\))?:\s*\[(?P<descriptor>[^\]]+)\]$
```

That is: `@`, a **name** (ASCII letters, digits, underscore), an OPTIONAL
parenthesized **label**, a colon, optional whitespace, and a **descriptor** in
square brackets.

### 4.2 Form-declaration pattern (normative)

```
^@form\[(?P<descriptor>[^\]]+)\]$
```

### 4.3 Descriptor tokenization (normative)

A descriptor is tokenized with POSIX shell word-splitting (equivalent to Python
`shlex.split(descriptor, posix=True)`):

- The **first token** is the control type (field lines) or is the literal `form`
  (form declarations; see §5.1).
- Each remaining token is an **attribute**:
  - `key=value` sets attribute `key` to `value`.
  - A bare `key` (no `=`) sets attribute `key` to the empty string `""`.
- Quoting follows shell rules, so values may contain spaces:
  `placeholder="Enter your name"`.
- On a duplicate key, the **last** occurrence wins.

#### 4.3.1 Attribute-value unescaping

After tokenization, each attribute *value* has the following escape sequences
decoded, in this order: `\n` → newline, `\\` → `\`, `\"` → `"`.

---

## 5. Core syntax

### 5.1 Form declaration — `@form[…]`

```
@form[action=/submit method=post id=contact class="card"]
```

- Introduces a new form block. If a form block is already open, it is closed
  first and the new one begins.
- The descriptor is tokenized per §4.3 as if prefixed with `form `; the first
  token (`form`) is discarded and the rest become **form attributes**.
- All attributes are OPTIONAL. Recognized attributes with special handling:
  `action`, `method`, `id`, `class`, `enctype` (§7.2). Any other attribute is
  emitted verbatim on the `<form>` element.
- A field line that appears with **no** open form block opens an *anonymous*
  form block (`@form[]` with no attributes) implicitly.

### 5.2 Field line — `@name(Label): [descriptor]`

```
@email(Email address): [email required placeholder="you@example.com"]
```

- **name** (REQUIRED) — becomes the control's `name` attribute and the basis of
  its `id` (§7.7). Charset: `[a-zA-Z0-9_]+`.
- **(Label)** (OPTIONAL) — human-readable label. If absent, the label is the
  `label` attribute if present, otherwise the `name` (§7).
- **descriptor** (REQUIRED) — `[type attr=value …]` per §4.3. The first token is
  the **control type** (§5.3), matched case-insensitively.

A field line outside any open form opens an anonymous form (§5.1).

### 5.3 Control types (Core)

| Category | Types | Rendered as |
| --- | --- | --- |
| Text inputs | `text`, `email`, `url`, `tel`, `number`, `range`, `date`, `color` | `<input type=…>` (§7.4) |
| Multi-line | `textarea` | `<textarea>` (§7.5) |
| Single choice list | `select` | `<select>` (§7.6) |
| Choice group | `radio`, `checkbox` | `<fieldset>` of inputs (§7.3) |
| File upload | `file` | `<input type=file>`; triggers form `enctype` (§7.2) |
| Actions | `submit`, `reset` | `<button type=…>` (§7.8) |

An unrecognized control type renders to **nothing** (empty string). A renderer
MAY instead emit a diagnostic, but MUST NOT abort the document.

### 5.4 Attributes

Two kinds of attributes exist.

**Boolean attributes.** The set is exactly:

```
autofocus  checked  disabled  multiple  readonly  required
```

A boolean attribute is emitted (as a bare attribute) when its value, lowercased
and trimmed, is one of `""`, `1`, `true`, `yes`, or the attribute's own name;
otherwise it is omitted. Thus `required`, `required=true`, and `required=yes` all
emit `required`, while `required=false` emits nothing.

**Valued attributes.** Any other attribute is emitted as `key="value"` with the
value HTML-escaped. Common examples: `placeholder`, `min`, `max`, `step`,
`minlength`, `maxlength`, `pattern`, `accept`, `rows`, `cols`, `value`,
`class`, `id`.

**Reserved attributes** consumed by the renderer (not emitted verbatim): `label`,
`help`, `options`, `layout`, plus `id`/`class`/`value` which receive the special
handling described in §7.

> Attributes are emitted in **ASCII-sorted key order** within each element. This
> is a normative property of Core output so that fixtures are deterministic.

### 5.5 Text content inside and outside forms

Within Formdown source, three Markdown-like constructs are recognized directly
(this is a deliberately small subset; full GFM applies *outside* the block):

- `#`, `##`, `###` → headings of level 1, 2, 3. Deeper `#` runs are stripped to
  the leading text and clamped to level 3 on input (output level clamped to
  1–6).
- `---` → horizontal rule.
- anything else → paragraph.

These nodes render at the document level when no form is open, and **inside** the
`<form>` when a form is open (gaining a `--form` modifier class, §7).

> Note: text inside a `formdown` block is plain text, not full GFM — it is
> HTML-escaped and does not process emphasis, links, lists, or tables. Put rich
> prose *outside* the `formdown` block, where full GFM applies.

### 5.6 Options syntax (for `select`, `radio`, `checkbox`)

Choice controls take an `options` attribute: a **comma-separated** list. Each
entry maps a submitted *value* to a displayed *label*:

| Entry form | Value | Label |
| --- | --- | --- |
| `apple` | `apple` | `apple` |
| `apple\|Apple` | `apple` | `Apple` |
| `apple=Apple` | `apple` | `Apple` |

```
@fruit(Fruit): [select options="apple|Apple,banana|Banana,kiwi"]
```

- Separators are tried in order: `|` first, then `=`; the first separator present
  splits value from label. An entry with neither is used as both value and
  label.
- Empty entries (from stray commas) are skipped.
- **Limitation:** because entries are comma-separated, a *label* cannot contain a
  comma. (Extension §8.5 offers a comma-safe inline form.)

**Default selection.** The `value` attribute selects initial options. It is a
comma-separated list of *values* to mark `selected`/`checked`:

```
@langs(Languages): [checkbox options="py|Python,rs|Rust,go|Go" value="py,rs"]
```

**Layout.** `layout=vertical` adds a modifier class to a `radio`/`checkbox`
group's option container (§7.3). Any other value is the default (inline) layout.

**Help text.** `help="…"` renders explanatory text below the control (§7).

---

## 6. Parsing algorithm (normative summary)

```
nodes      ← []          # document-level nodes
current    ← null        # open FormBlock or null
for each line in source:
    s ← strip(line)
    if s is empty:                      continue
    if s matches FORM pattern:
        if current ≠ null: append current to nodes
        current ← new FormBlock(attrs = parse_form(s))
        continue
    if s starts with '@' and s matches FIELD pattern:
        field ← parse_field(s)
        if current = null: current ← new FormBlock(attrs = {})
        append field to current.elements
        continue
    node ← parse_text_node(s)           # heading | hr | paragraph
    if current ≠ null: append node to current.elements
    else:              append node to nodes
if current ≠ null: append current to nodes
```

Key consequences:

- A blank line does **not** close a form. Only a new `@form`, or the end of the
  source, closes one.
- Headings/paragraphs/rules that follow an `@form` are pulled **into** that form
  until the next `@form`.

---

## 7. Rendering (normative)

All text emitted into HTML is HTML-escaped (`&`, `<`, `>`, `"`, `'`). Attribute
values are escaped with quotes enabled. Within each element, attributes are
emitted in ASCII-sorted key order (§5.4).

### 7.1 Document wrapper

The output of one `formdown` block is wrapped:

```html
<div class="formdown-document">
  …rendered nodes…
</div>
```

### 7.2 Form block

```html
<form action="…" class="formdown-form" method="…">
  …elements…
</form>
```

- `method` defaults to `get` (lowercased).
- `action` defaults to the empty string.
- `class` is always `formdown-form`, with any author `class` tokens appended and
  de-duplicated (§7.9).
- `id` is emitted only if supplied.
- If the form contains any `file` field and the author did not set `enctype`,
  the renderer MUST add `enctype="multipart/form-data"`.
- Remaining author attributes are emitted verbatim. Attribute order is
  ASCII-sorted.

### 7.3 Choice group (`radio`, `checkbox`)

```html
<fieldset class="formdown-field formdown-field--choices">
<legend class="formdown-label">Label</legend>
<div class="formdown-options">            <!-- + formdown-options--vertical if layout=vertical -->
<label class="formdown-option" for="ID-1"><input … type="radio" value="v1"><span class="formdown-option-label">L1</span></label>
…
</div>
<div class="formdown-help">…</div>        <!-- only if help= present -->
</fieldset>
```

- Each option input gets `id` = `<field-id>-<n>` (1-based).
- An option whose value is in the `value` list gets `checked`.
- Every non-reserved field attribute (e.g. `required`, `disabled`) is applied to
  **each** option input.

### 7.4 Text input

```html
<div class="formdown-field">
<label class="formdown-label" for="ID">Label</label>
<input class="formdown-input formdown-input--TYPE" id="ID" name="NAME" type="TYPE" …>
<div class="formdown-help">…</div>        <!-- only if help= present -->
</div>
```

### 7.5 Textarea

As §7.4 but the control is `<textarea …>VALUE</textarea>`; the `value` attribute
becomes the element's text content. Class modifier: `formdown-input--textarea`.

### 7.6 Select

```html
<div class="formdown-field">
<label class="formdown-label" for="ID">Label</label>
<select class="formdown-input formdown-input--select" id="ID" name="NAME">
<option value="v1">L1</option>
<option selected value="v2">L2</option>     <!-- selected if v2 in value list -->
</select>
<div class="formdown-help">…</div>
</div>
```

### 7.7 ID generation

A control's `id` is:

1. the explicit `id` attribute if present; else
2. a slug of `name`: characters outside `[A-Za-z0-9_-]` collapse to `-`, the
   result is trimmed of `-`, and falls back to `field` if empty.

Within one form block, duplicate slugs are disambiguated by appending `-2`,
`-3`, … to later occurrences.

### 7.8 Action buttons (`submit`, `reset`)

```html
<button class="formdown-button formdown-button--submit" name="NAME" type="submit">TEXT</button>
```

- `type` is `submit` for `submit`, otherwise `reset`.
- The visible **TEXT** is the `label` attribute, else the field's `(Label)`,
  else the `name`. **Note:** `value="…"` sets the button's `value` attribute, not
  its visible text — use the `(Label)` form to set button text.

### 7.9 Class combination

Where an element has both default classes and an author `class`, the result is
the default classes followed by the author's space-separated tokens, with
duplicate tokens removed while preserving first-seen order.

---

## 8. Extensions (optional, non-Core)

These come from `formdown.dev` and are NOT part of Core. A renderer MAY implement
any subset; each implemented Extension MUST behave as specified here. A Core-only
renderer treats unrecognized Extension syntax under the existing fallbacks
(e.g. an inline field marker is just paragraph text).

### 8.1 Additional control types

`password`, `time`, `datetime-local`, `search`, `hidden`, and a generic
`button`. Each renders as the corresponding `<input type=…>` (or `<button>` for
`button`) following §7.4/§7.8.

### 8.2 Required marker

`@name*: [text]` is equivalent to `@name: [text required]`.

### 8.3 Shorthand type markers

Compact descriptors that expand to a Core descriptor:

| Shorthand | Expands to |
| --- | --- |
| `@[]` | `[email]` |
| `#[]` | `[number]` |
| `***[]` | `[password]` (Extension type) |
| `http://[]` | `[url]` |
| `tel:[]` | `[tel]` |
| `date:[]` | `[date]` |
| `T[]` / `T5[]` | `[textarea]` / `[textarea rows=5]` |
| `(A,B,C)` | `[radio options="A,B,C"]` |
| `v[A,B,C]` | `[select options="A,B,C"]` |

### 8.4 Pattern marker

`@username{^[a-zA-Z0-9_]{3,20}$}: []` is equivalent to adding
`pattern="^[a-zA-Z0-9_]{3,20}$"` to the descriptor.

### 8.5 Inline options and "other"

`@gender{Male|Female|Other}: [radio]` supplies options via `{…}` (pipe-separated,
**comma-safe**, unlike §5.6). An `*` option, optionally `*(Custom label)`, emits
an "other" free-text input alongside the choice:

```
@browser{Chrome|Firefox|Safari|*(Other browser)}: [radio]
```

### 8.6 Inline fields in the document body

A field may appear inline within prose using `___@name[descriptor]`:

```
My name is ___@name[text required] and I am ___@age[number] years old.
```

Inline fields render as inline `<input>` elements within the surrounding
paragraph. Because this places `@`-syntax in the raw Markdown body, it does **not**
degrade cleanly on github.com (the raw markers show as text); renderers SHOULD
document this trade-off. This is why Core embeds forms only in fenced blocks (§3).

---

## 9. Security considerations

- All author-supplied text and attribute values MUST be HTML-escaped on output
  (§7). The Core grammar admits no raw HTML.
- Renderers SHOULD treat `action` URLs as untrusted and MAY restrict schemes.
- Formdown produces forms only; it never produces script. Core output requires no
  client-side JavaScript.

---

## 10. Conformance checklist

A Core renderer is conforming iff:

1. It passes through non-`formdown` content unchanged (§2).
2. It parses Formdown source per §4–§6.
3. It produces HTML matching §7, including ASCII-sorted attribute order,
   `formdown-*` classes, ID generation, and automatic `enctype`.
4. It reproduces every `examples/*.html` fixture byte-for-byte from its
   `examples/*.formdown` source.

---

## Appendix A. Reference implementation

The normative Core behavior is defined by
[`formdown_renderer.py`](https://github.com/curtcox/Viewer/blob/dev/formdown_renderer.py)
(`render_formdown_html(source) -> str`). Where this prose and that implementation
disagree on Core behavior, the implementation governs and this document is in
error and should be corrected.

## Appendix B. Quick reference

```formdown
@form[action=/signup method=post]
## Create your account

@name(Full name): [text required placeholder="Ada Lovelace"]
@email(Email): [email required]
@password(Password): [text minlength=8 help="At least 8 characters."]
@plan(Plan): [radio options="free|Free,pro|Pro,team|Team" value="free"]
@topics(Interests): [checkbox options="ai|AI,web|Web,data|Data" layout=vertical]
@country(Country): [select options="us|United States,ca|Canada,uk|United Kingdom"]
@bio(About you): [textarea rows=4]
@agree(I accept the terms): [checkbox options="yes|Yes"]
@create(Create account): [submit]
@reset(Reset): [reset]
```
