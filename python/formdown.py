#!/usr/bin/env python3
"""A conforming Core Formdown renderer.

This module implements the **Core** layer of the Formdown specification
(``SPEC.md`` sections 4-7). The single public entry point is
``render_formdown_html(source) -> str``: it takes the text of a ``formdown``
fenced block (the contents of a ``*.formdown`` file) and returns the Core HTML
defined in SPEC.md section 7.

The output is deterministic and byte-stable: attributes are emitted in
ASCII-sorted key order so that the ``examples/*.html`` fixtures reproduce
exactly (SPEC.md section 10.4). Extensions (SPEC.md section 8) are intentionally
not implemented; unrecognised constructs fall back to the Core behaviour
(an unknown field type renders to nothing, stray ``@`` lines become paragraphs).
"""

from __future__ import annotations

import html
import re
import shlex
from dataclasses import dataclass, field as dataclass_field

# --------------------------------------------------------------------------- #
# Grammar (SPEC.md sections 4.1-4.2)
# --------------------------------------------------------------------------- #
FIELD_RE = re.compile(
    r"^@(?P<name>[a-zA-Z0-9_]+)(?:\((?P<label>[^)]*)\))?:\s*\[(?P<descriptor>[^\]]+)\]$"
)
FORM_RE = re.compile(r"^@form\[(?P<descriptor>[^\]]+)\]$")
HEADING_RE = re.compile(r"^(?P<hashes>#+)\s*(?P<text>.*)$")

# --------------------------------------------------------------------------- #
# Attribute vocabulary (SPEC.md section 5.4)
# --------------------------------------------------------------------------- #
BOOLEAN_ATTRS = frozenset(
    {"autofocus", "checked", "disabled", "multiple", "readonly", "required"}
)
BOOL_TRUE = frozenset({"", "1", "true", "yes"})

# Attributes consumed by the renderer rather than emitted verbatim on a control.
# ``value`` gets element-specific handling and so is added on top of this per type.
RESERVED_ATTRS = frozenset({"label", "help", "options", "layout", "class", "id"})

# Control types, grouped by how they render (SPEC.md section 5.3).
INPUT_TYPES = frozenset(
    {"text", "email", "url", "tel", "number", "range", "date", "color", "file"}
)
CHOICE_TYPES = frozenset({"radio", "checkbox"})
BUTTON_TYPES = frozenset({"submit", "reset"})

# Sentinel marking a bare (valueless) boolean attribute in an attribute mapping.
_BARE = object()


# --------------------------------------------------------------------------- #
# Escaping helpers
# --------------------------------------------------------------------------- #
def _esc(text: str) -> str:
    """HTML-escape text/attribute content (``&``, ``<``, ``>``, ``"``, ``'``)."""
    return html.escape(text, quote=True)


def _bool_on(name: str, value: str) -> bool:
    """Whether boolean attribute ``name`` is enabled by ``value`` (section 5.4)."""
    v = value.strip().lower()
    return v in BOOL_TRUE or v == name


def _render_attrs(attrs: dict[str, object]) -> str:
    """Render an attribute mapping in ASCII-sorted key order (section 5.4/7).

    A value of ``_BARE`` emits a bare boolean attribute; any other value emits
    ``key="escaped-value"``.
    """
    parts: list[str] = []
    for key in sorted(attrs):
        value = attrs[key]
        if value is _BARE:
            parts.append(key)
        else:
            parts.append(f'{key}="{_esc(str(value))}"')
    return " ".join(parts)


def _combine_classes(defaults: str, author: str | None) -> str:
    """Default classes followed by author tokens, de-duplicated (section 7.9)."""
    seen: list[str] = []
    for token in defaults.split() + (author.split() if author else []):
        if token not in seen:
            seen.append(token)
    return " ".join(seen)


# --------------------------------------------------------------------------- #
# Descriptor tokenization (SPEC.md section 4.3)
# --------------------------------------------------------------------------- #
def _unescape_value(value: str) -> str:
    """Decode value escapes in the order required by section 4.3.1."""
    value = value.replace("\\n", "\n")
    value = value.replace("\\\\", "\\")
    value = value.replace('\\"', '"')
    return value


def _parse_descriptor(descriptor: str) -> tuple[str, dict[str, str]]:
    """Split a descriptor into ``(first_token, attrs)`` (section 4.3).

    The first token is the control type (field lines); for form declarations the
    caller treats every token as an attribute. ``key=value`` sets an attribute;
    a bare ``key`` sets it to ``""``. Last duplicate wins.
    """
    tokens = shlex.split(descriptor, posix=True)
    first = tokens[0] if tokens else ""
    attrs: dict[str, str] = {}
    for token in tokens[1:]:
        key, sep, raw = token.partition("=")
        attrs[key] = _unescape_value(raw) if sep else ""
    return first, attrs


def _parse_form_attrs(descriptor: str) -> dict[str, str]:
    """Tokenize a form descriptor as if prefixed with ``form`` (section 5.1)."""
    _first, attrs = _parse_descriptor("form " + descriptor)
    return attrs


# --------------------------------------------------------------------------- #
# Document model
# --------------------------------------------------------------------------- #
@dataclass
class Field:
    name: str
    label: str | None  # the parenthesised (Label), or None if absent
    type: str
    attrs: dict[str, str]


@dataclass
class TextNode:
    kind: str  # "heading" | "paragraph" | "rule"
    text: str = ""
    level: int = 0


@dataclass
class FormBlock:
    attrs: dict[str, str]
    elements: list[object] = dataclass_field(default_factory=list)


# --------------------------------------------------------------------------- #
# Parsing (SPEC.md section 6)
# --------------------------------------------------------------------------- #
def _parse_text_node(stripped: str) -> TextNode:
    if stripped == "---":
        return TextNode(kind="rule")
    m = HEADING_RE.match(stripped)
    if m:
        level = min(len(m.group("hashes")), 3)  # input clamp (section 5.5)
        return TextNode(kind="heading", text=m.group("text"), level=level)
    return TextNode(kind="paragraph", text=stripped)


def _parse_field(m: re.Match) -> Field:
    ctype, attrs = _parse_descriptor(m.group("descriptor"))
    return Field(
        name=m.group("name"),
        label=m.group("label"),  # None when no (Label) was given
        type=ctype.lower(),  # control type matched case-insensitively
        attrs=attrs,
    )


def parse(source: str) -> list[object]:
    """Parse Formdown source into document-level nodes (section 6)."""
    nodes: list[object] = []
    current: FormBlock | None = None

    for line in source.splitlines():
        s = line.strip()
        if not s:  # blank lines never close a form
            continue

        form_match = FORM_RE.match(s)
        if form_match:
            if current is not None:
                nodes.append(current)
            current = FormBlock(attrs=_parse_form_attrs(form_match.group("descriptor")))
            continue

        if s.startswith("@"):
            field_match = FIELD_RE.match(s)
            if field_match:
                if current is None:  # implicit anonymous form (section 5.1)
                    current = FormBlock(attrs={})
                current.elements.append(_parse_field(field_match))
                continue

        node = _parse_text_node(s)
        if current is not None:
            current.elements.append(node)
        else:
            nodes.append(node)

    if current is not None:
        nodes.append(current)
    return nodes


# --------------------------------------------------------------------------- #
# ID generation (SPEC.md section 7.7)
# --------------------------------------------------------------------------- #
class _IdAllocator:
    """Assigns unique control ids within one form block."""

    def __init__(self) -> None:
        self._counts: dict[str, int] = {}

    @staticmethod
    def _slug(name: str) -> str:
        slug = re.sub(r"[^A-Za-z0-9_-]", "-", name).strip("-")
        return slug or "field"

    def allocate(self, field: Field) -> str:
        explicit = field.attrs.get("id")
        base = explicit if explicit else self._slug(field.name)
        count = self._counts.get(base, 0) + 1
        self._counts[base] = count
        return base if count == 1 else f"{base}-{count}"


# --------------------------------------------------------------------------- #
# Field rendering helpers
# --------------------------------------------------------------------------- #
def _field_label(field: Field) -> str:
    """Label text for a control: (Label), else ``label=`` attr, else name."""
    if field.label is not None:
        return field.label
    return field.attrs.get("label", field.name)


def _add_passthrough(attrs: dict[str, object], field: Field, reserved: frozenset) -> None:
    """Copy non-reserved field attributes onto an element (section 5.4)."""
    for key, value in field.attrs.items():
        if key in reserved:
            continue
        if key in BOOLEAN_ATTRS:
            if _bool_on(key, value):
                attrs[key] = _BARE
        else:
            attrs[key] = value


def _help_line(field: Field) -> list[str]:
    if "help" in field.attrs:
        return [f'<div class="formdown-help">{_esc(field.attrs["help"])}</div>']
    return []


def _parse_options(field: Field) -> list[tuple[str, str]]:
    """Parse the ``options`` attribute into (value, label) pairs (section 5.6)."""
    raw = field.attrs.get("options", "")
    pairs: list[tuple[str, str]] = []
    for entry in raw.split(","):
        if not entry.strip():  # skip empties from stray commas
            continue
        if "|" in entry:
            value, _sep, label = entry.partition("|")
        elif "=" in entry:
            value, _sep, label = entry.partition("=")
        else:
            value = label = entry
        pairs.append((value, label))
    return pairs


def _selected_values(field: Field) -> set[str]:
    """The comma-separated ``value`` list of pre-selected option values."""
    raw = field.attrs.get("value")
    if not raw:
        return set()
    return {v for v in raw.split(",")}


# --------------------------------------------------------------------------- #
# Per-control renderers
# --------------------------------------------------------------------------- #
def _render_input(field: Field, ctrl_id: str) -> list[str]:
    attrs: dict[str, object] = {
        "class": _combine_classes(
            f"formdown-input formdown-input--{field.type}", field.attrs.get("class")
        ),
        "id": ctrl_id,
        "name": field.name,
        "type": field.type,
    }
    _add_passthrough(attrs, field, RESERVED_ATTRS)
    return [
        '<div class="formdown-field">',
        f'<label class="formdown-label" for="{_esc(ctrl_id)}">{_esc(_field_label(field))}</label>',
        f"<input {_render_attrs(attrs)}>",
        *_help_line(field),
        "</div>",
    ]


def _render_textarea(field: Field, ctrl_id: str) -> list[str]:
    attrs: dict[str, object] = {
        "class": _combine_classes(
            "formdown-input formdown-input--textarea", field.attrs.get("class")
        ),
        "id": ctrl_id,
        "name": field.name,
    }
    _add_passthrough(attrs, field, RESERVED_ATTRS | {"value"})
    content = _esc(field.attrs.get("value", ""))
    return [
        '<div class="formdown-field">',
        f'<label class="formdown-label" for="{_esc(ctrl_id)}">{_esc(_field_label(field))}</label>',
        f"<textarea {_render_attrs(attrs)}>{content}</textarea>",
        *_help_line(field),
        "</div>",
    ]


def _render_select(field: Field, ctrl_id: str) -> list[str]:
    attrs: dict[str, object] = {
        "class": _combine_classes(
            "formdown-input formdown-input--select", field.attrs.get("class")
        ),
        "id": ctrl_id,
        "name": field.name,
    }
    _add_passthrough(attrs, field, RESERVED_ATTRS | {"value"})
    selected = _selected_values(field)
    lines = [
        '<div class="formdown-field">',
        f'<label class="formdown-label" for="{_esc(ctrl_id)}">{_esc(_field_label(field))}</label>',
        f"<select {_render_attrs(attrs)}>",
    ]
    for value, label in _parse_options(field):
        opt: dict[str, object] = {"value": value}
        if value in selected:
            opt["selected"] = _BARE
        lines.append(f"<option {_render_attrs(opt)}>{_esc(label)}</option>")
    lines.append("</select>")
    lines.extend(_help_line(field))
    lines.append("</div>")
    return lines


def _render_choices(field: Field, ctrl_id: str) -> list[str]:
    selected = _selected_values(field)
    container = "formdown-options"
    if field.attrs.get("layout") == "vertical":
        container += " formdown-options--vertical"
    lines = [
        '<fieldset class="formdown-field formdown-field--choices">',
        f'<legend class="formdown-label">{_esc(_field_label(field))}</legend>',
        f'<div class="{container}">',
    ]
    for index, (value, label) in enumerate(_parse_options(field), start=1):
        option_id = f"{ctrl_id}-{index}"
        opt: dict[str, object] = {
            "class": _combine_classes(
                f"formdown-input formdown-input--{field.type}", field.attrs.get("class")
            ),
            "id": option_id,
            "name": field.name,
            "type": field.type,
            "value": value,
        }
        if value in selected:
            opt["checked"] = _BARE
        # Every non-reserved field attribute is applied to each option input.
        _add_passthrough(opt, field, RESERVED_ATTRS | {"value"})
        lines.append(
            f'<label class="formdown-option" for="{_esc(option_id)}">'
            f"<input {_render_attrs(opt)}>"
            f'<span class="formdown-option-label">{_esc(label)}</span></label>'
        )
    lines.append("</div>")
    lines.extend(_help_line(field))
    lines.append("</fieldset>")
    return lines


def _render_button(field: Field) -> list[str]:
    btn_type = "submit" if field.type == "submit" else "reset"
    # Button text: label= attribute, else (Label), else name (section 7.8).
    if "label" in field.attrs:
        text = field.attrs["label"]
    elif field.label is not None:
        text = field.label
    else:
        text = field.name
    attrs: dict[str, object] = {
        "class": _combine_classes(
            f"formdown-button formdown-button--{btn_type}", field.attrs.get("class")
        ),
        "name": field.name,
        "type": btn_type,
    }
    _add_passthrough(attrs, field, RESERVED_ATTRS)
    return [f"<button {_render_attrs(attrs)}>{_esc(text)}</button>"]


def _render_field(field: Field, ids: _IdAllocator) -> list[str]:
    if field.type in BUTTON_TYPES:
        return _render_button(field)
    if field.type == "textarea":
        return _render_textarea(field, ids.allocate(field))
    if field.type == "select":
        return _render_select(field, ids.allocate(field))
    if field.type in CHOICE_TYPES:
        return _render_choices(field, ids.allocate(field))
    if field.type in INPUT_TYPES:
        return _render_input(field, ids.allocate(field))
    return []  # unrecognised control type renders to nothing (section 5.3)


# --------------------------------------------------------------------------- #
# Text-node and form rendering
# --------------------------------------------------------------------------- #
def _render_text_node(node: TextNode, in_form: bool) -> list[str]:
    def cls(base: str) -> str:
        return f"{base} {base}--form" if in_form else base

    if node.kind == "rule":
        return [f'<hr class="{cls("formdown-rule")}">']
    if node.kind == "heading":
        level = min(max(node.level, 1), 6)  # output clamp (section 5.5)
        return [f'<h{level} class="{cls("formdown-heading")}">{_esc(node.text)}</h{level}>']
    return [f'<p class="{cls("formdown-paragraph")}">{_esc(node.text)}</p>']


def _form_attrs(form: FormBlock) -> dict[str, object]:
    author = form.attrs
    has_file = any(
        isinstance(e, Field) and e.type == "file" for e in form.elements
    )
    out: dict[str, object] = {
        "action": author.get("action", ""),
        "class": _combine_classes("formdown-form", author.get("class")),
        "method": author.get("method", "get").lower(),
    }
    if "id" in author:
        out["id"] = author["id"]
    if "enctype" in author:
        out["enctype"] = author["enctype"]
    elif has_file:
        out["enctype"] = "multipart/form-data"

    handled = {"action", "class", "method", "id", "enctype"}
    for key, value in author.items():
        if key in handled:
            continue
        if key in BOOLEAN_ATTRS:
            if _bool_on(key, value):
                out[key] = _BARE
        else:
            out[key] = value
    return out


def _render_form(form: FormBlock) -> list[str]:
    ids = _IdAllocator()
    lines = [f"<form {_render_attrs(_form_attrs(form))}>"]
    for element in form.elements:
        if isinstance(element, Field):
            lines.extend(_render_field(element, ids))
        else:
            lines.extend(_render_text_node(element, in_form=True))
    lines.append("</form>")
    return lines


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #
def render_formdown_html(source: str) -> str:
    """Render Formdown source to Core HTML (SPEC.md section 7).

    Wraps the rendered nodes in the ``formdown-document`` div and terminates
    with a single trailing newline, matching the normative fixtures.
    """
    lines: list[str] = []
    for node in parse(source):
        if isinstance(node, FormBlock):
            lines.extend(_render_form(node))
        else:
            lines.extend(_render_text_node(node, in_form=False))

    body = "\n".join(lines)
    inner = f"\n{body}\n" if body else "\n"
    return f'<div class="formdown-document">{inner}</div>\n'
