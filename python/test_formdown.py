#!/usr/bin/env python3
"""Tests for the Core Formdown renderer.

Runs standalone (``python3 python/test_formdown.py``) or under pytest. The
fixture round-trip is the normative check (SPEC.md section 10.4); the remaining
tests pin down spec corners the example corpus does not exercise.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from formdown import render_formdown_html  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = REPO_ROOT / "examples"


# --------------------------------------------------------------------------- #
# Normative: every fixture renders byte-for-byte (SPEC.md section 10.4)
# --------------------------------------------------------------------------- #
def test_fixtures_round_trip() -> None:
    sources = sorted(EXAMPLES.glob("*.formdown"))
    assert sources, "no fixtures found"
    for source in sources:
        expected = source.with_suffix(".html").read_bytes()
        actual = render_formdown_html(source.read_text()).encode("utf-8")
        assert actual == expected, f"{source.name} did not match its fixture"


# --------------------------------------------------------------------------- #
# Document wrapper and GFM transparency
# --------------------------------------------------------------------------- #
def test_empty_source_is_just_the_wrapper() -> None:
    assert render_formdown_html("") == '<div class="formdown-document">\n</div>\n'


def test_blank_lines_do_not_close_a_form() -> None:
    out = render_formdown_html("@form[action=/x]\n\n@a(A): [text]\n\n@b(B): [text]")
    assert out.count("<form") == 1
    assert "</form>" in out


# --------------------------------------------------------------------------- #
# Text nodes (section 5.5)
# --------------------------------------------------------------------------- #
def test_headings_outside_and_inside_form() -> None:
    out = render_formdown_html("# Title\nsome prose")
    assert '<h1 class="formdown-heading">Title</h1>' in out
    assert '<p class="formdown-paragraph">some prose</p>' in out

    out = render_formdown_html("@form[action=/x]\n## Inside")
    assert '<h2 class="formdown-heading formdown-heading--form">Inside</h2>' in out


def test_deep_heading_clamped_to_level_3() -> None:
    out = render_formdown_html("##### Deep")
    assert '<h3 class="formdown-heading">Deep</h3>' in out


def test_horizontal_rule() -> None:
    assert '<hr class="formdown-rule">' in render_formdown_html("---")
    assert '<hr class="formdown-rule formdown-rule--form">' in render_formdown_html(
        "@form[action=/x]\n---"
    )


def test_unmatched_at_line_is_a_paragraph() -> None:
    out = render_formdown_html("@notafield because no descriptor")
    assert '<p class="formdown-paragraph">@notafield because no descriptor</p>' in out


# --------------------------------------------------------------------------- #
# Escaping (section 7, section 9)
# --------------------------------------------------------------------------- #
def test_text_and_attributes_are_escaped() -> None:
    out = render_formdown_html('@x(A & B <c>): [text placeholder="\\"q\\" & <x>"]')
    assert "A &amp; B &lt;c&gt;" in out
    assert 'placeholder="&quot;q&quot; &amp; &lt;x&gt;"' in out


# --------------------------------------------------------------------------- #
# Forms (section 7.2)
# --------------------------------------------------------------------------- #
def test_form_defaults_and_anonymous_form() -> None:
    # A field with no open form opens an anonymous form with default attrs.
    out = render_formdown_html("@x(X): [text]")
    assert '<form action="" class="formdown-form" method="get">' in out


def test_file_field_triggers_enctype() -> None:
    out = render_formdown_html("@form[action=/x]\n@f(F): [file]")
    assert 'enctype="multipart/form-data"' in out


def test_author_enctype_is_not_overridden() -> None:
    out = render_formdown_html("@form[action=/x enctype=text/plain]\n@f(F): [file]")
    assert 'enctype="text/plain"' in out
    assert "multipart/form-data" not in out


def test_form_class_combination_dedupes() -> None:
    out = render_formdown_html('@form[action=/x class="card formdown-form"]')
    assert '<form action="/x" class="formdown-form card" method="get">' in out


def test_method_is_lowercased() -> None:
    out = render_formdown_html("@form[action=/x method=POST]")
    assert 'method="post"' in out


# --------------------------------------------------------------------------- #
# Boolean attributes (section 5.4)
# --------------------------------------------------------------------------- #
def test_boolean_attribute_truthiness() -> None:
    for descriptor in ("text required", "text required=true", "text required=yes",
                        "text required=required", "text required=1"):
        assert "required" in render_formdown_html(f"@x(X): [{descriptor}]")
    out = render_formdown_html("@x(X): [text required=false]")
    assert "required" not in out


# --------------------------------------------------------------------------- #
# ID generation (section 7.7)
# --------------------------------------------------------------------------- #
def test_duplicate_ids_are_disambiguated() -> None:
    out = render_formdown_html("@form[action=/x]\n@a(A): [text]\n@a(B): [text]")
    assert 'id="a"' in out
    assert 'id="a-2"' in out


def test_explicit_id_wins() -> None:
    out = render_formdown_html("@form[action=/x]\n@a(A): [text id=custom]")
    assert 'id="custom"' in out


# --------------------------------------------------------------------------- #
# Labels and buttons (section 5.2, 7.8)
# --------------------------------------------------------------------------- #
def test_label_falls_back_to_attr_then_name() -> None:
    assert ">paren<" in render_formdown_html("@x(paren): [text label=attr]")  # (Label) wins
    assert ">attr<" in render_formdown_html("@x: [text label=attr]")  # label attr
    assert ">x<" in render_formdown_html("@x: [text]")  # name


def test_button_text_prefers_label_attr() -> None:
    # For buttons, label= attribute outranks the (Label), unlike field labels.
    out = render_formdown_html("@b(Paren): [submit label=Go]")
    assert ">Go</button>" in out


# --------------------------------------------------------------------------- #
# Unknown types (section 5.3)
# --------------------------------------------------------------------------- #
def test_unknown_type_renders_to_nothing() -> None:
    out = render_formdown_html("@form[action=/x]\n@p(P): [password]\n@k(K): [text]")
    assert "password" not in out
    assert 'name="k"' in out  # the known field still renders


# --------------------------------------------------------------------------- #
# Options (section 5.6)
# --------------------------------------------------------------------------- #
def test_option_separators_and_empties() -> None:
    out = render_formdown_html('@s(S): [select options="a,b|Bee,c=Cee,,"]')
    assert '<option value="a">a</option>' in out
    assert '<option value="b">Bee</option>' in out
    assert '<option value="c">Cee</option>' in out
    assert out.count("<option") == 3  # stray commas skipped


def _run_standalone() -> int:
    funcs = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failures = 0
    for fn in funcs:
        try:
            fn()
            print(f"  ok   {fn.__name__}")
        except AssertionError as exc:
            failures += 1
            print(f"  FAIL {fn.__name__}: {exc}")
    print(f"\n{len(funcs) - failures}/{len(funcs)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(_run_standalone())
