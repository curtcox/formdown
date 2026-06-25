#!/usr/bin/env python3
"""Build the Formdown GitHub Pages site into ``_site/``.

The generated site has four pages, all built from in-repo sources so it can
never drift from what the repository actually contains:

  * ``index.html``    — README.md rendered as the landing page.
  * ``spec.html``     — SPEC.md rendered.
  * ``results.html``  — implementation **evaluation results**: the conformance
                        harness (``harness/conformance.py``) run against every
                        renderer, with a per-fixture PASS/FAIL table.
  * ``examples.html`` — a gallery of the ``examples/*.formdown`` sources and
                        their rendered forms shown live.

This reuses the harness's own discovery/execution code (``run_one``,
``discover_fixtures``) rather than re-implementing or scraping its terminal
output, so the published results match a local ``conformance.py`` run exactly.

Usage::

    python3 site/build_site.py [--out _site]

Markdown rendering uses the ``markdown`` package when available; without it the
prose pages fall back to a ``<pre>`` of the raw source (the results and example
pages are unaffected). The Go renderer is included automatically when the ``go``
toolchain is present (or ``FORMDOWN_GO_BIN`` points at a prebuilt binary).
"""

from __future__ import annotations

import argparse
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "harness"))

# Reuse the conformance harness rather than duplicating its logic.
from conformance import (  # noqa: E402
    ERROR,
    FAIL,
    MISSING,
    PASS,
    Result,
    discover_fixtures,
    run_one,
)

GITHUB_REPO = "https://github.com/curtcox/formdown"
GITHUB_BLOB = f"{GITHUB_REPO}/blob/main/"

NAV = [
    ("index.html", "Home"),
    ("spec.html", "Spec"),
    ("results.html", "Results"),
    ("examples.html", "Examples"),
]


@dataclass
class Implementation:
    name: str
    command: list[str]
    source_dir: str


# --------------------------------------------------------------------------- #
# Markdown
# --------------------------------------------------------------------------- #
def render_markdown(md_text: str) -> str:
    """Render Markdown to an HTML fragment, rewriting in-repo links."""
    try:
        import markdown  # type: ignore

        body = markdown.markdown(
            md_text,
            extensions=["extra", "tables", "fenced_code", "sane_lists", "toc"],
        )
    except Exception:  # pragma: no cover - dependency-free fallback
        body = f"<pre>{html.escape(md_text)}</pre>"
    return rewrite_links(body)


def rewrite_links(body: str) -> str:
    """Point in-repo relative links at the site or the GitHub source."""

    def repl(match: re.Match[str]) -> str:
        attr, quote, target = match.group(1), match.group(2), match.group(3)
        new = target
        if target.startswith(("http://", "https://", "mailto:", "#")):
            new = target
        elif target.startswith("SPEC.md"):
            new = "spec.html" + target[len("SPEC.md") :]
        elif target.startswith("README.md"):
            new = "index.html" + target[len("README.md") :]
        else:
            new = GITHUB_BLOB + target
        return f"{attr}={quote}{new}{quote}"

    return re.sub(r'(href|src)=(["\'])([^"\']*)\2', repl, body)


# --------------------------------------------------------------------------- #
# Page shell
# --------------------------------------------------------------------------- #
def page(title: str, active: str, content: str) -> str:
    nav_links = "".join(
        f'<a href="{href}" class="{"active" if href == active else ""}">{label}</a>'
        for href, label in NAV
    )
    built = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} · Formdown</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<header>
  <div class="brand"><a href="index.html">Formdown</a></div>
  <nav>{nav_links}</nav>
  <a class="gh" href="{GITHUB_REPO}">GitHub ↗</a>
</header>
<main>
{content}
</main>
<footer>Built {built} · <a href="{GITHUB_REPO}">curtcox/formdown</a></footer>
</body>
</html>
"""


# --------------------------------------------------------------------------- #
# Implementations & results
# --------------------------------------------------------------------------- #
def build_go_binary() -> str | None:
    """Return a path to a built Go renderer, or ``None`` if unavailable."""
    prebuilt = os.environ.get("FORMDOWN_GO_BIN")
    if prebuilt and Path(prebuilt).exists():
        return prebuilt
    if shutil.which("go") is None:
        return None
    out = Path(tempfile.gettempdir()) / "formdown-go"
    proc = subprocess.run(
        ["go", "build", "-o", str(out), "./cmd/formdown"],
        cwd=REPO_ROOT / "go",
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        print(f"warning: go build failed, skipping Go renderer:\n{proc.stderr}", file=sys.stderr)
        return None
    return str(out)


def implementations() -> list[Implementation]:
    impls = [
        Implementation(
            "Python",
            [sys.executable, str(REPO_ROOT / "python" / "formdown_cli.py")],
            "python/",
        )
    ]
    go_bin = build_go_binary()
    if go_bin:
        impls.append(Implementation("Go", [go_bin], "go/"))
    else:
        print("note: Go renderer not built; results page will omit it.", file=sys.stderr)
    return impls


STATUS_LABELS = {PASS: "PASS", FAIL: "FAIL", ERROR: "ERROR", MISSING: "MISSING"}


def evaluate(impl: Implementation) -> list[Result]:
    fixtures = discover_fixtures(REPO_ROOT / "examples")
    return [
        run_one(fx, impl.command, timeout=30.0, allow_trailing_newline=False)
        for fx in fixtures
    ]


def results_table(results: list[Result]) -> str:
    rows = []
    for r in results:
        status = r.status
        detail = ""
        if r.detail and status != PASS:
            detail = f'<details><summary>diff</summary><pre>{html.escape(r.detail)}</pre></details>'
        rows.append(
            f'<tr class="{status}"><td>{html.escape(r.fixture.name)}</td>'
            f'<td><span class="badge {status}">{STATUS_LABELS[status]}</span></td>'
            f"<td>{detail}</td></tr>"
        )
    return (
        '<table class="results"><thead><tr><th>Fixture</th><th>Status</th>'
        "<th>Detail</th></tr></thead><tbody>" + "".join(rows) + "</tbody></table>"
    )


def build_results_page() -> tuple[str, bool]:
    impls = implementations()
    sections = []
    summary_cards = []
    all_pass = True
    for impl in impls:
        results = evaluate(impl)
        total = len(results)
        passed = sum(1 for r in results if r.status == PASS)
        ok = passed == total
        all_pass = all_pass and ok
        card_state = "ok" if ok else "bad"
        summary_cards.append(
            f'<div class="card {card_state}"><div class="impl">{html.escape(impl.name)}</div>'
            f'<div class="score">{passed}/{total}</div>'
            f'<div class="note">fixtures passing</div>'
            f'<a href="{GITHUB_BLOB}{impl.source_dir}">{html.escape(impl.source_dir)}</a></div>'
        )
        sections.append(
            f"<h2>{html.escape(impl.name)} <span class=\"sub\">{passed}/{total} passing</span></h2>"
            + results_table(results)
        )

    intro = (
        "<h1>Implementation evaluation</h1>"
        "<p>Each conforming renderer is run through "
        f'<a href="{GITHUB_BLOB}harness/conformance.py">harness/conformance.py</a> against every '
        f'<a href="{GITHUB_BLOB}examples/">example fixture</a>. Per '
        f'<a href="spec.html#10-conformance-checklist">SPEC.md §10.4</a> a conforming '
        "<strong>Core</strong> renderer must reproduce every fixture byte-for-byte.</p>"
    )
    content = (
        intro
        + '<div class="cards">'
        + "".join(summary_cards)
        + "</div>"
        + "".join(sections)
    )
    return page("Results", "results.html", content), all_pass


# --------------------------------------------------------------------------- #
# Examples gallery
# --------------------------------------------------------------------------- #
def build_examples_page() -> str:
    examples_dir = REPO_ROOT / "examples"
    cards = []
    for source in sorted(examples_dir.glob("*.formdown")):
        html_path = source.with_suffix(".html")
        src_text = source.read_text()
        rendered = html_path.read_text() if html_path.exists() else ""
        live = (
            f'<div class="rendered-form">{rendered}</div>'
            if rendered
            else '<p class="muted">No rendered output.</p>'
        )
        cards.append(
            f'<section class="example">'
            f"<h2>{html.escape(source.name)}</h2>"
            f'<div class="cols">'
            f'<div><h3>Source</h3><pre>{html.escape(src_text)}</pre></div>'
            f"<div><h3>Rendered form</h3>{live}</div>"
            f"</div></section>"
        )
    intro = (
        "<h1>Examples</h1>"
        "<p>The conformance fixtures: each "
        f'<a href="{GITHUB_BLOB}examples/">Formdown source</a> beside the exact form a '
        "conforming Core renderer produces, shown live.</p>"
    )
    return page("Examples", "examples.html", intro + "".join(cards))


# --------------------------------------------------------------------------- #
# Prose pages
# --------------------------------------------------------------------------- #
def build_prose_page(md_file: Path, title: str, active: str) -> str:
    content = f'<article class="prose">{render_markdown(md_file.read_text())}</article>'
    return page(title, active, content)


# --------------------------------------------------------------------------- #
# CSS
# --------------------------------------------------------------------------- #
STYLE = """\
:root {
  --fg: #1b1f23; --muted: #57606a; --bg: #ffffff; --soft: #f6f8fa;
  --border: #d0d7de; --link: #0969da; --pass: #1a7f37; --fail: #cf222e;
  --pass-bg: #dafbe1; --fail-bg: #ffebe9; --warn: #9a6700; --warn-bg: #fff8c5;
}
* { box-sizing: border-box; }
body {
  margin: 0; color: var(--fg); background: var(--bg);
  font: 16px/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif;
}
header {
  display: flex; align-items: center; gap: 1.5rem; padding: 0.75rem 1.5rem;
  border-bottom: 1px solid var(--border); position: sticky; top: 0; background: var(--bg); z-index: 5;
}
header .brand a { font-weight: 700; font-size: 1.1rem; color: var(--fg); text-decoration: none; }
header nav { display: flex; gap: 1rem; }
header nav a { color: var(--muted); text-decoration: none; }
header nav a.active, header nav a:hover { color: var(--link); }
header .gh { margin-left: auto; color: var(--muted); text-decoration: none; }
main { max-width: 980px; margin: 0 auto; padding: 2rem 1.5rem 4rem; }
a { color: var(--link); }
h1 { margin-top: 0; }
h2 .sub, h2 .muted { font-size: 0.9rem; font-weight: 400; color: var(--muted); }
footer { text-align: center; color: var(--muted); padding: 2rem; border-top: 1px solid var(--border); font-size: 0.9rem; }
pre {
  background: var(--soft); border: 1px solid var(--border); border-radius: 6px;
  padding: 0.85rem 1rem; overflow: auto; font-size: 0.85rem;
}
code { background: var(--soft); padding: 0.1em 0.3em; border-radius: 4px; font-size: 0.9em; }
pre code { background: none; padding: 0; }
.prose table { border-collapse: collapse; }
.prose th, .prose td { border: 1px solid var(--border); padding: 0.4rem 0.7rem; }
.cards { display: flex; flex-wrap: wrap; gap: 1rem; margin: 1.5rem 0 2rem; }
.card {
  flex: 1 1 180px; border: 1px solid var(--border); border-radius: 8px; padding: 1rem;
  text-align: center; background: var(--soft);
}
.card.ok { border-color: var(--pass); }
.card.bad { border-color: var(--fail); }
.card .impl { font-weight: 600; }
.card .score { font-size: 2rem; font-weight: 700; }
.card.ok .score { color: var(--pass); }
.card.bad .score { color: var(--fail); }
.card .note { color: var(--muted); font-size: 0.85rem; }
table.results { border-collapse: collapse; width: 100%; margin-bottom: 2rem; }
table.results th, table.results td { border: 1px solid var(--border); padding: 0.5rem 0.75rem; text-align: left; vertical-align: top; }
table.results th { background: var(--soft); }
.badge { font-size: 0.75rem; font-weight: 700; padding: 0.15rem 0.5rem; border-radius: 999px; }
.badge.pass { color: var(--pass); background: var(--pass-bg); }
.badge.fail, .badge.error { color: var(--fail); background: var(--fail-bg); }
.badge.missing { color: var(--warn); background: var(--warn-bg); }
details summary { cursor: pointer; color: var(--link); }
.example { margin: 2.5rem 0; }
.cols { display: grid; grid-template-columns: 1fr 1fr; gap: 1.5rem; }
.cols h3 { margin: 0 0 0.5rem; font-size: 0.85rem; text-transform: uppercase; color: var(--muted); }
.rendered-form { border: 1px solid var(--border); border-radius: 6px; padding: 1rem; }
.rendered-form input, .rendered-form textarea, .rendered-form select {
  font: inherit; padding: 0.3rem 0.45rem; border: 1px solid var(--border); border-radius: 5px;
}
.rendered-form label { display: inline-block; margin: 0.4rem 0 0.15rem; font-weight: 500; }
.muted { color: var(--muted); }
@media (max-width: 720px) { .cols { grid-template-columns: 1fr; } header { gap: 0.75rem; flex-wrap: wrap; } }
"""


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the Formdown Pages site.")
    parser.add_argument("--out", type=Path, default=REPO_ROOT / "_site", help="Output directory.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit non-zero if any implementation fails conformance.",
    )
    args = parser.parse_args(argv)

    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)

    (out / "style.css").write_text(STYLE)
    (out / "index.html").write_text(
        build_prose_page(REPO_ROOT / "README.md", "Home", "index.html")
    )
    (out / "spec.html").write_text(
        build_prose_page(REPO_ROOT / "SPEC.md", "Spec", "spec.html")
    )
    results_html, all_pass = build_results_page()
    (out / "results.html").write_text(results_html)
    (out / "examples.html").write_text(build_examples_page())

    print(f"Built site in {out} ({'all passing' if all_pass else 'failures present'}).")
    if args.strict and not all_pass:
        print("error: --strict set and at least one implementation failed conformance.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
