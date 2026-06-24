# Formdown conformance harness

A small, language-agnostic test runner for validating any future Formdown
renderer against the normative fixtures in [`../examples/`](../examples/).

Per [SPEC.md §10.4](../SPEC.md#10-conformance-checklist), a conforming **Core**
renderer must *"reproduce every `examples/*.html` fixture byte-for-byte from its
`examples/*.formdown` source."* This harness automates exactly that check.

## The renderer contract

The harness treats the implementation under test as a black-box command. The
command **MUST**:

1. read one Formdown source — the full contents of a `*.formdown` file, i.e. the
   text that would appear *between* the ` ```formdown ` fences — from **stdin**;
2. write the rendered Core HTML to **stdout**, and nothing else (diagnostics go
   to stderr);
3. exit `0` on success.

This is the command-line form of the reference
`render_formdown_html(source) -> str`. Any language works as long as it honours
the stdin → stdout contract.

A minimal Python adapter looks like:

```python
#!/usr/bin/env python3
import sys
from my_formdown import render_formdown_html
sys.stdout.write(render_formdown_html(sys.stdin.read()))
```

## Usage

Put the renderer command after `--`:

```sh
# Validate a Python CLI:
python3 harness/conformance.py -- python3 path/to/formdown_cli.py

# Validate any executable that honours the contract:
python3 harness/conformance.py -- ./my-renderer --core

# List the fixtures the harness will run:
python3 harness/conformance.py --list

# Run a single fixture while debugging:
python3 harness/conformance.py --select 03-survey -- python3 formdown_cli.py
```

The harness prints a `PASS`/`FAIL` line per fixture (with a unified diff on
failure) and a summary. **Exit status is `0` only when every fixture passes**, so
it drops straight into CI:

```sh
python3 harness/conformance.py -- python3 formdown_cli.py || exit 1
```

### Options

| Flag | Effect |
| --- | --- |
| `--examples DIR` | Use a different fixture directory (default: `../examples`). |
| `--select SUBSTR` | Only run fixtures whose filename contains `SUBSTR`. |
| `--timeout SECS` | Per-fixture renderer timeout (default: 30). |
| `--allow-trailing-newline` | Tolerate one extra/missing trailing `\n`. **Debug aid only** — SPEC.md requires byte-identical output, so leave this off for a real conformance run. |
| `--quiet` | Print only failures and the summary. |
| `--no-color` | Disable ANSI colour (also auto-disabled when stdout is not a TTY). |
| `--list` | List discovered fixtures and exit. |

## Adding fixtures

The fixture corpus *is* the conformance suite — extend it as the spec grows. Each
new case is a pair sharing a stem in `examples/`:

- `NN-name.formdown` — the Formdown source.
- `NN-name.html` — the exact expected Core output (must end with a trailing
  newline, like the existing fixtures).

Generate the `.html` with the reference implementation so it is authoritative,
add a row to [`../examples/README.md`](../examples/README.md), and the harness
picks it up automatically. A `.formdown` with no sibling `.html` is reported as
`MISS` rather than silently skipped, so a half-added fixture can't pass by
accident.

## Scope: what this does *not* cover

- **GFM passthrough (SPEC.md §2).** Guarantees about documents that contain *no*
  `formdown` block — e.g. [`../examples/01-plain-markdown.md`](../examples/01-plain-markdown.md) —
  are properties of the host Markdown pipeline at the whole-document level, not
  of the block renderer this harness exercises. That fixture has no `.html` and
  is intentionally outside the corpus. Test §2 against your full document
  renderer, e.g. by asserting your Formdown output equals your plain-GFM output
  for such documents.
- **Extensions (SPEC.md §8).** The fixtures cover Core only. Add Extension
  fixtures (and run a separate harness invocation against them) if and when an
  implementation advertises Extension support.

## Testing the harness itself

The harness has its own self-tests (no renderer required) covering discovery,
the stdin/stdout contract, byte comparison, error/timeout handling, and exit
codes:

```sh
python3 harness/test_harness.py      # standalone, no dependencies
pytest harness/test_harness.py       # or under pytest
```
