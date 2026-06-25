// Command formdown is the stdin → stdout adapter for the conformance harness.
//
// It reads one Formdown source on stdin, writes the rendered Core HTML to
// stdout, and nothing else (the contract in harness/README.md). This is the CLI
// form of formdown.RenderHTML(source).
//
//	go run ./go/cmd/formdown < examples/02-contact.formdown
//	python3 harness/conformance.py -- go run ./go/cmd/formdown
package main

import (
	"fmt"
	"io"
	"os"

	formdown "github.com/curtcox/formdown/go"
)

func main() {
	source, err := io.ReadAll(os.Stdin)
	if err != nil {
		fmt.Fprintln(os.Stderr, "formdown: read error:", err)
		os.Exit(1)
	}
	if _, err := io.WriteString(os.Stdout, formdown.RenderHTML(string(source))); err != nil {
		fmt.Fprintln(os.Stderr, "formdown: write error:", err)
		os.Exit(1)
	}
}
