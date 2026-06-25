package formdown

import (
	"os"
	"path/filepath"
	"sort"
	"strings"
	"testing"
)

// examplesDir is the normative fixture corpus, relative to this package (which
// is the `go` directory). Tests run with the package dir as the working dir.
const examplesDir = "../examples"

// --------------------------------------------------------------------------- //
// Normative: every fixture renders byte-for-byte (SPEC.md §10.4)
// --------------------------------------------------------------------------- //

func TestFixturesRoundTrip(t *testing.T) {
	sources, err := filepath.Glob(filepath.Join(examplesDir, "*.formdown"))
	if err != nil {
		t.Fatal(err)
	}
	if len(sources) == 0 {
		t.Fatal("no fixtures found")
	}
	sort.Strings(sources)
	for _, src := range sources {
		src := src
		t.Run(filepath.Base(src), func(t *testing.T) {
			source, err := os.ReadFile(src)
			if err != nil {
				t.Fatal(err)
			}
			expected, err := os.ReadFile(strings.TrimSuffix(src, ".formdown") + ".html")
			if err != nil {
				t.Fatal(err)
			}
			got := RenderHTML(string(source))
			if got != string(expected) {
				t.Errorf("%s did not match its fixture\n--- expected ---\n%s\n--- got ---\n%s",
					filepath.Base(src), expected, got)
			}
		})
	}
}

// --------------------------------------------------------------------------- //
// Document wrapper and GFM transparency
// --------------------------------------------------------------------------- //

func TestEmptySourceIsJustTheWrapper(t *testing.T) {
	if got := RenderHTML(""); got != "<div class=\"formdown-document\">\n</div>\n" {
		t.Errorf("got %q", got)
	}
}

func TestBlankLinesDoNotCloseAForm(t *testing.T) {
	out := RenderHTML("@form[action=/x]\n\n@a(A): [text]\n\n@b(B): [text]")
	if n := strings.Count(out, "<form"); n != 1 {
		t.Errorf("expected 1 <form, got %d", n)
	}
	if !strings.Contains(out, "</form>") {
		t.Error("missing </form>")
	}
}

// --------------------------------------------------------------------------- //
// Text nodes (§5.5)
// --------------------------------------------------------------------------- //

func TestHeadingsOutsideAndInsideForm(t *testing.T) {
	out := RenderHTML("# Title\nsome prose")
	mustContain(t, out, `<h1 class="formdown-heading">Title</h1>`)
	mustContain(t, out, `<p class="formdown-paragraph">some prose</p>`)

	out = RenderHTML("@form[action=/x]\n## Inside")
	mustContain(t, out, `<h2 class="formdown-heading formdown-heading--form">Inside</h2>`)
}

func TestDeepHeadingClampedToLevel3(t *testing.T) {
	mustContain(t, RenderHTML("##### Deep"), `<h3 class="formdown-heading">Deep</h3>`)
}

func TestHorizontalRule(t *testing.T) {
	mustContain(t, RenderHTML("---"), `<hr class="formdown-rule">`)
	mustContain(t, RenderHTML("@form[action=/x]\n---"), `<hr class="formdown-rule formdown-rule--form">`)
}

func TestUnmatchedAtLineIsAParagraph(t *testing.T) {
	out := RenderHTML("@notafield because no descriptor")
	mustContain(t, out, `<p class="formdown-paragraph">@notafield because no descriptor</p>`)
}

// --------------------------------------------------------------------------- //
// Escaping (§7, §9)
// --------------------------------------------------------------------------- //

func TestTextAndAttributesAreEscaped(t *testing.T) {
	out := RenderHTML(`@x(A & B <c>): [text placeholder="\"q\" & <x>"]`)
	mustContain(t, out, "A &amp; B &lt;c&gt;")
	mustContain(t, out, `placeholder="&quot;q&quot; &amp; &lt;x&gt;"`)
}

// --------------------------------------------------------------------------- //
// Forms (§7.2)
// --------------------------------------------------------------------------- //

func TestFormDefaultsAndAnonymousForm(t *testing.T) {
	out := RenderHTML("@x(X): [text]")
	mustContain(t, out, `<form action="" class="formdown-form" method="get">`)
}

func TestFileFieldTriggersEnctype(t *testing.T) {
	mustContain(t, RenderHTML("@form[action=/x]\n@f(F): [file]"), `enctype="multipart/form-data"`)
}

func TestAuthorEnctypeIsNotOverridden(t *testing.T) {
	out := RenderHTML("@form[action=/x enctype=text/plain]\n@f(F): [file]")
	mustContain(t, out, `enctype="text/plain"`)
	mustNotContain(t, out, "multipart/form-data")
}

func TestFormClassCombinationDedupes(t *testing.T) {
	out := RenderHTML(`@form[action=/x class="card formdown-form"]`)
	mustContain(t, out, `<form action="/x" class="formdown-form card" method="get">`)
}

func TestMethodIsLowercased(t *testing.T) {
	mustContain(t, RenderHTML("@form[action=/x method=POST]"), `method="post"`)
}

// --------------------------------------------------------------------------- //
// Boolean attributes (§5.4)
// --------------------------------------------------------------------------- //

func TestBooleanAttributeTruthiness(t *testing.T) {
	for _, descriptor := range []string{
		"text required", "text required=true", "text required=yes",
		"text required=required", "text required=1",
	} {
		mustContain(t, RenderHTML("@x(X): ["+descriptor+"]"), "required")
	}
	mustNotContain(t, RenderHTML("@x(X): [text required=false]"), "required")
}

// --------------------------------------------------------------------------- //
// ID generation (§7.7)
// --------------------------------------------------------------------------- //

func TestDuplicateIDsAreDisambiguated(t *testing.T) {
	out := RenderHTML("@form[action=/x]\n@a(A): [text]\n@a(B): [text]")
	mustContain(t, out, `id="a"`)
	mustContain(t, out, `id="a-2"`)
}

func TestExplicitIDWins(t *testing.T) {
	mustContain(t, RenderHTML("@form[action=/x]\n@a(A): [text id=custom]"), `id="custom"`)
}

// --------------------------------------------------------------------------- //
// Labels and buttons (§5.2, §7.8)
// --------------------------------------------------------------------------- //

func TestLabelFallsBackToAttrThenName(t *testing.T) {
	mustContain(t, RenderHTML("@x(paren): [text label=attr]"), ">paren<") // (Label) wins
	mustContain(t, RenderHTML("@x: [text label=attr]"), ">attr<")         // label attr
	mustContain(t, RenderHTML("@x: [text]"), ">x<")                       // name
}

func TestButtonTextPrefersLabelAttr(t *testing.T) {
	// For buttons, label= attribute outranks the (Label), unlike field labels.
	mustContain(t, RenderHTML("@b(Paren): [submit label=Go]"), ">Go</button>")
}

// --------------------------------------------------------------------------- //
// Unknown types (§5.3)
// --------------------------------------------------------------------------- //

func TestUnknownTypeRendersToNothing(t *testing.T) {
	out := RenderHTML("@form[action=/x]\n@p(P): [password]\n@k(K): [text]")
	mustNotContain(t, out, "password")
	mustContain(t, out, `name="k"`) // the known field still renders
}

// --------------------------------------------------------------------------- //
// Options (§5.6)
// --------------------------------------------------------------------------- //

func TestOptionSeparatorsAndEmpties(t *testing.T) {
	out := RenderHTML(`@s(S): [select options="a,b|Bee,c=Cee,,"]`)
	mustContain(t, out, `<option value="a">a</option>`)
	mustContain(t, out, `<option value="b">Bee</option>`)
	mustContain(t, out, `<option value="c">Cee</option>`)
	if n := strings.Count(out, "<option"); n != 3 { // stray commas skipped
		t.Errorf("expected 3 options, got %d", n)
	}
}

// --------------------------------------------------------------------------- //
// shlex tokenization (§4.3)
// --------------------------------------------------------------------------- //

func TestShlexSplit(t *testing.T) {
	cases := []struct {
		in   string
		want []string
	}{
		{`text required`, []string{"text", "required"}},
		{`placeholder="Enter your name"`, []string{"placeholder=Enter your name"}},
		{`a 'b c' d`, []string{"a", "b c", "d"}},
		{`x="\"q\" & y"`, []string{`x="q" & y`}},
		{``, nil},
		{`   `, nil},
	}
	for _, c := range cases {
		got := shlexSplit(c.in)
		if !equalStrings(got, c.want) {
			t.Errorf("shlexSplit(%q) = %#v, want %#v", c.in, got, c.want)
		}
	}
}

// --------------------------------------------------------------------------- //
// Helpers
// --------------------------------------------------------------------------- //

func mustContain(t *testing.T, haystack, needle string) {
	t.Helper()
	if !strings.Contains(haystack, needle) {
		t.Errorf("expected output to contain %q\n--- output ---\n%s", needle, haystack)
	}
}

func mustNotContain(t *testing.T, haystack, needle string) {
	t.Helper()
	if strings.Contains(haystack, needle) {
		t.Errorf("expected output NOT to contain %q\n--- output ---\n%s", needle, haystack)
	}
}

func equalStrings(a, b []string) bool {
	if len(a) != len(b) {
		return false
	}
	for i := range a {
		if a[i] != b[i] {
			return false
		}
	}
	return true
}
