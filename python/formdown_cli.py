#!/usr/bin/env python3
"""Stdin -> stdout adapter for the conformance harness.

Reads one Formdown source on stdin, writes the rendered Core HTML to stdout,
and nothing else (the contract in ``harness/README.md``). This is the CLI form
of ``render_formdown_html(source) -> str``.

    python3 harness/conformance.py -- python3 python/formdown_cli.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from formdown import render_formdown_html  # noqa: E402


def main() -> int:
    sys.stdout.write(render_formdown_html(sys.stdin.read()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
