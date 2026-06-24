#!/usr/bin/env python3
"""Formdown conformance harness.

Validates a candidate Formdown renderer against the normative example
fixtures in ``examples/`` (see SPEC.md §1 and §10). The renderer under test
is supplied as a command line. For each ``examples/*.formdown`` source the
harness:

    1. feeds the source bytes on the command's **stdin**, and
    2. compares the command's **stdout**, byte-for-byte, against the
       sibling ``*.html`` fixture.

A conforming Core renderer reproduces every fixture exactly (SPEC.md §10.4).

Renderer contract
-----------------
The command under test MUST:

  * read a single Formdown source (the text between ``​```formdown`` fences,
    i.e. the full contents of a ``*.formdown`` file) from **stdin**, and
  * write the rendered Core HTML to **stdout** and nothing else.

This is the CLI form of the reference ``render_formdown_html(source) -> str``.
Any language is fine as long as it honours the stdin->stdout contract.

Usage
-----
    python3 harness/conformance.py -- <renderer-command> [args...]

Examples
--------
    # A Python CLI that reads stdin and writes HTML to stdout:
    python3 harness/conformance.py -- python3 formdown_cli.py

    # Any executable honouring the same contract:
    python3 harness/conformance.py -- ./my-renderer --core

    # Just list the fixtures the harness would run:
    python3 harness/conformance.py --list

Exit status is 0 only when every fixture passes.
"""

from __future__ import annotations

import argparse
import difflib
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EXAMPLES = REPO_ROOT / "examples"

PASS = "pass"
FAIL = "fail"
ERROR = "error"
MISSING = "missing"


@dataclass
class Fixture:
    """A (source, expected-output) pair."""

    name: str
    source_path: Path
    expected_path: Path


@dataclass
class Result:
    fixture: Fixture
    status: str
    detail: str = ""


# --------------------------------------------------------------------------- #
# Discovery
# --------------------------------------------------------------------------- #
def discover_fixtures(examples_dir: Path, select: str | None = None) -> list[Fixture]:
    """Return every ``*.formdown`` source under ``examples_dir`` (sorted).

    The sibling ``*.html`` (same stem) is the expected output. Sources whose
    sibling is missing are still returned; the runner reports them as
    ``missing`` so a half-added fixture cannot silently pass.
    """
    fixtures: list[Fixture] = []
    for source in sorted(examples_dir.glob("*.formdown")):
        if select and select not in source.name:
            continue
        fixtures.append(
            Fixture(
                name=source.stem,
                source_path=source,
                expected_path=source.with_suffix(".html"),
            )
        )
    return fixtures


# --------------------------------------------------------------------------- #
# Comparison
# --------------------------------------------------------------------------- #
def matches(expected: bytes, actual: bytes, allow_trailing_newline: bool) -> bool:
    if expected == actual:
        return True
    if allow_trailing_newline:
        return expected.rstrip(b"\n") == actual.rstrip(b"\n")
    return False


def render_diff(expected: bytes, actual: bytes, name: str) -> str:
    """A unified diff of the two outputs, decoded leniently for display."""
    exp = expected.decode("utf-8", errors="replace").splitlines(keepends=True)
    act = actual.decode("utf-8", errors="replace").splitlines(keepends=True)
    diff = difflib.unified_diff(
        exp, act, fromfile=f"{name}.html (expected)", tofile=f"{name} (renderer stdout)"
    )
    text = "".join(diff)
    if not text:  # differ only in trailing newline / bytes that split the same
        text = (
            f"expected {len(expected)} bytes, got {len(actual)} bytes "
            f"(no line-level diff; likely a trailing-newline difference)\n"
        )
    return text


# --------------------------------------------------------------------------- #
# Execution
# --------------------------------------------------------------------------- #
def run_one(
    fixture: Fixture,
    command: list[str],
    *,
    timeout: float,
    allow_trailing_newline: bool,
) -> Result:
    if not fixture.expected_path.exists():
        return Result(fixture, MISSING, f"no expected fixture at {fixture.expected_path}")

    source = fixture.source_path.read_bytes()
    expected = fixture.expected_path.read_bytes()

    try:
        proc = subprocess.run(
            command,
            input=source,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
        )
    except FileNotFoundError:
        return Result(fixture, ERROR, f"renderer command not found: {command[0]!r}")
    except subprocess.TimeoutExpired:
        return Result(fixture, ERROR, f"renderer timed out after {timeout}s")

    if proc.returncode != 0:
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        return Result(
            fixture,
            ERROR,
            f"renderer exited {proc.returncode}" + (f": {stderr}" if stderr else ""),
        )

    if matches(expected, proc.stdout, allow_trailing_newline):
        return Result(fixture, PASS)
    return Result(fixture, FAIL, render_diff(expected, proc.stdout, fixture.name))


# --------------------------------------------------------------------------- #
# Reporting
# --------------------------------------------------------------------------- #
class _Style:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def _wrap(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.enabled else text

    def green(self, t: str) -> str:
        return self._wrap("32", t)

    def red(self, t: str) -> str:
        return self._wrap("31", t)

    def yellow(self, t: str) -> str:
        return self._wrap("33", t)

    def dim(self, t: str) -> str:
        return self._wrap("2", t)


def report(results: list[Result], style: _Style, *, quiet: bool) -> None:
    badges = {
        PASS: style.green("PASS"),
        FAIL: style.red("FAIL"),
        ERROR: style.red("ERR "),
        MISSING: style.yellow("MISS"),
    }
    for r in results:
        if quiet and r.status == PASS:
            continue
        print(f"  {badges[r.status]}  {r.fixture.name}")
        if r.detail and r.status != PASS:
            for line in r.detail.rstrip("\n").splitlines():
                print(style.dim(f"        {line}"))


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def _split_argv(argv: list[str]) -> tuple[list[str], list[str]]:
    """Split harness args from the renderer command at the first ``--``."""
    if "--" in argv:
        i = argv.index("--")
        return argv[:i], argv[i + 1 :]
    return argv, []


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="conformance.py",
        description="Validate a Formdown renderer against the example fixtures.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Put the renderer command after `--`, e.g.:\n"
        "  python3 harness/conformance.py -- python3 formdown_cli.py",
    )
    p.add_argument(
        "command",
        nargs="*",
        help="Renderer command (preferably placed after `--`).",
    )
    p.add_argument(
        "--examples",
        type=Path,
        default=DEFAULT_EXAMPLES,
        metavar="DIR",
        help=f"Directory of *.formdown / *.html fixtures (default: {DEFAULT_EXAMPLES}).",
    )
    p.add_argument(
        "--select",
        metavar="SUBSTR",
        help="Only run fixtures whose filename contains SUBSTR.",
    )
    p.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        metavar="SECS",
        help="Per-fixture renderer timeout (default: 30).",
    )
    p.add_argument(
        "--allow-trailing-newline",
        action="store_true",
        help="Tolerate a single extra/missing trailing newline in stdout. "
        "SPEC.md §10.4 requires byte-identical output, so leave this off for "
        "a true conformance check; it only eases debugging.",
    )
    p.add_argument("--list", action="store_true", help="List discovered fixtures and exit.")
    p.add_argument("--quiet", action="store_true", help="Only print failures and the summary.")
    p.add_argument("--no-color", action="store_true", help="Disable ANSI colour.")
    return p


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    pre, post = _split_argv(raw)
    args = build_parser().parse_args(pre)
    command = post or args.command

    style = _Style(enabled=not args.no_color and sys.stdout.isatty())

    examples_dir: Path = args.examples
    if not examples_dir.is_dir():
        print(f"error: examples directory not found: {examples_dir}", file=sys.stderr)
        return 2

    fixtures = discover_fixtures(examples_dir, args.select)
    if not fixtures:
        where = f" matching {args.select!r}" if args.select else ""
        print(f"error: no *.formdown fixtures found in {examples_dir}{where}", file=sys.stderr)
        return 2

    if args.list:
        for fx in fixtures:
            has = "ok" if fx.expected_path.exists() else "MISSING .html"
            print(f"  {fx.name:<24} {has}")
        return 0

    if not command:
        print(
            "error: no renderer command given.\n"
            "  usage: python3 harness/conformance.py -- <renderer-command> [args...]",
            file=sys.stderr,
        )
        return 2

    print(f"Formdown conformance: {len(fixtures)} fixture(s) in {examples_dir}")
    print(f"Renderer: {' '.join(command)}\n")

    results = [
        run_one(
            fx,
            command,
            timeout=args.timeout,
            allow_trailing_newline=args.allow_trailing_newline,
        )
        for fx in fixtures
    ]
    report(results, style, quiet=args.quiet)

    counts = {s: sum(1 for r in results if r.status == s) for s in (PASS, FAIL, ERROR, MISSING)}
    total = len(results)
    summary = (
        f"\n{counts[PASS]}/{total} passed"
        f"  ({counts[FAIL]} failed, {counts[ERROR]} errored, {counts[MISSING]} missing)"
    )
    ok = counts[PASS] == total
    print(style.green(summary) if ok else style.red(summary))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
