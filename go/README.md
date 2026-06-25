# Formdown — Go implementation

A conforming **Core** Formdown renderer (SPEC.md §4–§7), with no third-party
dependencies (Go 1.21+).

| File | Purpose |
| --- | --- |
| [`formdown.go`](formdown.go) | The renderer. Public API: `formdown.RenderHTML(source string) string`. |
| [`shlex.go`](shlex.go) | POSIX shell word-splitting for descriptors (§4.3), matching Python's `shlex.split(posix=True)`. |
| [`cmd/formdown`](cmd/formdown/main.go) | stdin → stdout adapter for the [conformance harness](../harness/). |
| [`formdown_test.go`](formdown_test.go) | Tests: the fixture round-trip plus spec corners. |

## Use as a library

```go
import formdown "github.com/curtcox/formdown/go"

html := formdown.RenderHTML("@form[action=/contact method=post]\n@email(Email): [email required]")
```

`source` is the text *between* the ` ```formdown ` fences (the contents of a
`*.formdown` file). The result is the Core HTML of §7, wrapped in
`<div class="formdown-document">…</div>` and ending with a single newline.

## Verify conformance

The renderer reproduces every `examples/*.html` fixture byte-for-byte (SPEC.md
§10.4).

```sh
# The implementation's own tests (includes the fixture round-trip):
cd go && go test ./...

# Against the language-agnostic harness, build the CLI first, then point the
# harness at the binary (run from the repository root):
go -C go build -o formdown-cli ./cmd/formdown
python3 harness/conformance.py -- ./go/formdown-cli
```

> The harness runs the renderer command from the repository root, so a bare
> `go run ./go/cmd/formdown` can't resolve the module that lives in `go/`.
> Build the binary (as above) or run `go run ./cmd/formdown` from inside `go/`.

## Notes on fidelity

Two details are handled explicitly so the Go output is byte-identical to the
Python reference (rather than merely "valid HTML"):

- **Escaping** matches Python's `html.escape(quote=True)` — `'` → `&#x27;` and
  `"` → `&quot;`. Go's `html.EscapeString` differs (`&#39;`, `&#34;`), so it is
  not used.
- **Descriptor tokenization** matches `shlex.split(posix=True)` (see
  [`shlex.go`](shlex.go)); the standard library has no equivalent.

## Scope

Core only. Extensions (SPEC.md §8) are not implemented; per §8 they fall back to
Core behaviour — an unrecognised control type renders to nothing, and an `@` line
that is not a valid field becomes a paragraph.
