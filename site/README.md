# Formdown documentation site

[`build_site.py`](build_site.py) generates the static site published to GitHub
Pages by [`.github/workflows/pages.yml`](../.github/workflows/pages.yml). It
produces four pages into an output directory (default `_site/`):

| Page | Source |
| --- | --- |
| `index.html` | [`../README.md`](../README.md) rendered. |
| `spec.html` | [`../SPEC.md`](../SPEC.md) rendered. |
| `results.html` | **Implementation evaluation** — [`../harness/conformance.py`](../harness/conformance.py) run against each renderer, with a per-fixture PASS/FAIL table. |
| `examples.html` | The [`../examples/`](../examples/) fixtures, each source beside its live rendered form. |

The results page reuses the conformance harness's own
`discover_fixtures`/`run_one`, so the published evaluation matches a local
`conformance.py` run exactly.

## Building locally

```sh
pip install markdown            # optional: prose falls back to <pre> without it
python3 site/build_site.py      # writes ./_site
python3 -m http.server -d _site # preview at http://localhost:8000
```

The **Go** renderer is included automatically when the `go` toolchain is on
`PATH` (or `FORMDOWN_GO_BIN` points at a prebuilt binary); otherwise the results
page covers Python only and prints a note.

`--strict` makes the build exit non-zero when any implementation fails
conformance. The Pages workflow intentionally omits it so that failures are
*published* (visible on the results page) rather than blocking the deploy.

## Enabling Pages

The workflow uses the official Actions deployment. One-time setup: in the
repository, **Settings → Pages → Build and deployment → Source → "GitHub
Actions"**. After that, every push to `main` rebuilds and republishes the site.
