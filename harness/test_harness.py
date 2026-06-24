#!/usr/bin/env python3
"""Self-tests for the conformance harness itself.

These do not test any Formdown renderer; they verify that the harness
correctly discovers fixtures, drives a command over stdin/stdout, compares
bytes, and reports the right pass/fail/error/missing status and exit code.

Run directly (no dependencies)::

    python3 harness/test_harness.py

or under pytest::

    pytest harness/test_harness.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import conformance as c  # noqa: E402

# A renderer command that copies stdin to stdout verbatim (identity).
IDENTITY = [sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read())"]
# A renderer that appends a stray trailing newline.
EXTRA_NL = [
    sys.executable,
    "-c",
    "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read() + b'\\n')",
]
# A renderer that fails.
BOOM = [sys.executable, "-c", "import sys; sys.exit(3)"]


def _write(dir_: Path, stem: str, source: bytes, expected: bytes | None) -> None:
    (dir_ / f"{stem}.formdown").write_bytes(source)
    if expected is not None:
        (dir_ / f"{stem}.html").write_bytes(expected)


def test_pass_fail_missing_and_error() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        _write(d, "01-match", b"<div>hi</div>\n", b"<div>hi</div>\n")  # identical -> pass
        _write(d, "02-diff", b"<div>hi</div>\n", b"<div>BYE</div>\n")  # differs -> fail
        _write(d, "03-orphan", b"<div>x</div>\n", None)  # no .html -> missing

        fixtures = c.discover_fixtures(d)
        assert [f.name for f in fixtures] == ["01-match", "02-diff", "03-orphan"]

        results = {
            r.fixture.name: r
            for r in (
                c.run_one(fx, IDENTITY, timeout=10, allow_trailing_newline=False)
                for fx in fixtures
            )
        }
        assert results["01-match"].status == c.PASS
        assert results["02-diff"].status == c.FAIL
        assert "BYE" in results["02-diff"].detail
        assert results["03-orphan"].status == c.MISSING


def test_renderer_error_is_reported() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        _write(d, "x", b"in\n", b"in\n")
        (fx,) = c.discover_fixtures(d)
        r = c.run_one(fx, BOOM, timeout=10, allow_trailing_newline=False)
        assert r.status == c.ERROR
        assert "exited 3" in r.detail


def test_missing_command_binary_is_error_not_crash() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        _write(d, "x", b"in\n", b"in\n")
        (fx,) = c.discover_fixtures(d)
        r = c.run_one(fx, ["definitely-not-a-real-binary-xyz"], timeout=10, allow_trailing_newline=False)
        assert r.status == c.ERROR
        assert "not found" in r.detail


def test_trailing_newline_tolerance() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        _write(d, "x", b"<div>hi</div>\n", b"<div>hi</div>\n")
        (fx,) = c.discover_fixtures(d)
        strict = c.run_one(fx, EXTRA_NL, timeout=10, allow_trailing_newline=False)
        lax = c.run_one(fx, EXTRA_NL, timeout=10, allow_trailing_newline=True)
        assert strict.status == c.FAIL  # byte-identical required by default
        assert lax.status == c.PASS


def test_main_exit_codes() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        _write(d, "ok", b"same\n", b"same\n")
        assert c.main(["--no-color", "--examples", str(d), "--"] + IDENTITY) == 0

        _write(d, "bad", b"a\n", b"b\n")
        assert c.main(["--no-color", "--examples", str(d), "--"] + IDENTITY) == 1

    # No fixtures at all -> usage error (exit 2).
    with tempfile.TemporaryDirectory() as tmp:
        assert c.main(["--no-color", "--examples", tmp, "--"] + IDENTITY) == 2


def _run_all() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failures = 0
    for t in tests:
        try:
            t()
            print(f"  ok   {t.__name__}")
        except AssertionError as e:
            failures += 1
            print(f"  FAIL {t.__name__}: {e}")
        except Exception as e:  # noqa: BLE001
            failures += 1
            print(f"  ERR  {t.__name__}: {type(e).__name__}: {e}")
    print(f"\n{len(tests) - failures}/{len(tests)} harness self-tests passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(_run_all())
