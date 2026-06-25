// Package formdown implements the Core layer of the Formdown specification
// (SPEC.md §4–§7). The single public entry point is RenderHTML(source): it
// takes the text of a "formdown" fenced block (the contents of a *.formdown
// file) and returns the Core HTML defined in SPEC.md §7.
//
// The output is deterministic and byte-stable: attributes are emitted in
// ASCII-sorted key order so that the examples/*.html fixtures reproduce
// exactly (SPEC.md §10.4). Extensions (SPEC.md §8) are intentionally not
// implemented; unrecognised constructs fall back to Core behaviour — an
// unknown field type renders to nothing, and stray "@" lines become
// paragraphs.
//
// This is a port of the Python reference implementation (python/formdown.py),
// which is normative for Core. Notably, escaping matches Python's
// html.escape(quote=True) (so ' becomes &#x27; and " becomes &quot;), and
// descriptor tokenization matches Python's shlex.split(posix=True); neither
// uses Go's standard html/shell helpers, whose output differs.
package formdown

import (
	"regexp"
	"sort"
	"strconv"
	"strings"
)

// --------------------------------------------------------------------------- //
// Grammar (SPEC.md §4.1–§4.2)
// --------------------------------------------------------------------------- //

var (
	fieldRE = regexp.MustCompile(
		`^@(?P<name>[a-zA-Z0-9_]+)(?:\((?P<label>[^)]*)\))?:\s*\[(?P<descriptor>[^\]]+)\]$`)
	formRE    = regexp.MustCompile(`^@form\[(?P<descriptor>[^\]]+)\]$`)
	headingRE = regexp.MustCompile(`^(#+)\s*(.*)$`)
	slugRE    = regexp.MustCompile(`[^A-Za-z0-9_-]`)
)

// --------------------------------------------------------------------------- //
// Attribute vocabulary (SPEC.md §5.4)
// --------------------------------------------------------------------------- //

var booleanAttrs = map[string]bool{
	"autofocus": true, "checked": true, "disabled": true,
	"multiple": true, "readonly": true, "required": true,
}

var boolTrue = map[string]bool{"": true, "1": true, "true": true, "yes": true}

// reservedAttrs are consumed by the renderer rather than emitted verbatim on a
// control. "value" gets element-specific handling and is added on top of this
// per type.
var reservedAttrs = map[string]bool{
	"label": true, "help": true, "options": true,
	"layout": true, "class": true, "id": true,
}

// Control types, grouped by how they render (SPEC.md §5.3).
var inputTypes = map[string]bool{
	"text": true, "email": true, "url": true, "tel": true,
	"number": true, "range": true, "date": true, "color": true, "file": true,
}
var choiceTypes = map[string]bool{"radio": true, "checkbox": true}
var buttonTypes = map[string]bool{"submit": true, "reset": true}

// --------------------------------------------------------------------------- //
// Attribute mapping
// --------------------------------------------------------------------------- //

// attrVal is a rendered attribute value. A bare boolean attribute (e.g.
// "required") sets bare=true; any other attribute carries a string val.
type attrVal struct {
	bare bool
	val  string
}

func valued(s string) attrVal { return attrVal{val: s} }

var bareAttr = attrVal{bare: true}

// renderAttrs renders an attribute mapping in ASCII-sorted key order
// (SPEC.md §5.4/§7). A bare value emits a bare boolean attribute; any other
// value emits key="escaped-value".
func renderAttrs(attrs map[string]attrVal) string {
	keys := make([]string, 0, len(attrs))
	for k := range attrs {
		keys = append(keys, k)
	}
	sort.Strings(keys) // ASCII byte order, matching Python's sorted()
	parts := make([]string, 0, len(keys))
	for _, k := range keys {
		v := attrs[k]
		if v.bare {
			parts = append(parts, k)
		} else {
			parts = append(parts, k+`="`+escape(v.val)+`"`)
		}
	}
	return strings.Join(parts, " ")
}

// --------------------------------------------------------------------------- //
// Escaping helpers
// --------------------------------------------------------------------------- //

// escape HTML-escapes text/attribute content, matching Python's
// html.escape(text, quote=True): & < > " ' become &amp; &lt; &gt; &quot; &#x27;.
// Order matters: & is replaced first.
var htmlEscaper = strings.NewReplacer(
	"&", "&amp;",
	"<", "&lt;",
	">", "&gt;",
	`"`, "&quot;",
	"'", "&#x27;",
)

func escape(s string) string { return htmlEscaper.Replace(s) }

// boolOn reports whether boolean attribute name is enabled by value (§5.4).
func boolOn(name, value string) bool {
	v := strings.ToLower(strings.TrimSpace(value))
	return boolTrue[v] || v == name
}

// combineClasses returns the default classes followed by author tokens,
// de-duplicated while preserving first-seen order (SPEC.md §7.9).
func combineClasses(defaults, author string) string {
	seen := make(map[string]bool)
	var out []string
	for _, tok := range append(strings.Fields(defaults), strings.Fields(author)...) {
		if !seen[tok] {
			seen[tok] = true
			out = append(out, tok)
		}
	}
	return strings.Join(out, " ")
}

// --------------------------------------------------------------------------- //
// Descriptor tokenization (SPEC.md §4.3)
// --------------------------------------------------------------------------- //

// unescapeValue decodes value escapes in the order required by §4.3.1:
// \n → newline, \\ → \, \" → ".
func unescapeValue(value string) string {
	value = strings.ReplaceAll(value, `\n`, "\n")
	value = strings.ReplaceAll(value, `\\`, `\`)
	value = strings.ReplaceAll(value, `\"`, `"`)
	return value
}

// parseDescriptor splits a descriptor into (firstToken, attrs) per §4.3. The
// first token is the control type (field lines); for form declarations the
// caller treats every token as an attribute. key=value sets an attribute; a
// bare key sets it to "". Last duplicate wins.
func parseDescriptor(descriptor string) (string, map[string]string) {
	tokens := shlexSplit(descriptor)
	first := ""
	if len(tokens) > 0 {
		first = tokens[0]
	}
	attrs := make(map[string]string)
	for _, tok := range tokens[min(1, len(tokens)):] {
		key, raw, hasEq := strings.Cut(tok, "=")
		if hasEq {
			attrs[key] = unescapeValue(raw)
		} else {
			attrs[key] = ""
		}
	}
	return first, attrs
}

// parseFormAttrs tokenizes a form descriptor as if prefixed with "form" (§5.1).
func parseFormAttrs(descriptor string) map[string]string {
	_, attrs := parseDescriptor("form " + descriptor)
	return attrs
}

// --------------------------------------------------------------------------- //
// Document model
// --------------------------------------------------------------------------- //

type field struct {
	name     string
	label    string // the parenthesised (Label)
	hasLabel bool   // whether a (Label) was present
	typ      string
	attrs    map[string]string
}

type textNode struct {
	kind  string // "heading" | "paragraph" | "rule"
	text  string
	level int
}

type formBlock struct {
	attrs    map[string]string
	elements []any // *field or *textNode
}

// --------------------------------------------------------------------------- //
// Parsing (SPEC.md §6)
// --------------------------------------------------------------------------- //

func parseTextNode(stripped string) *textNode {
	if stripped == "---" {
		return &textNode{kind: "rule"}
	}
	if m := headingRE.FindStringSubmatch(stripped); m != nil {
		level := len(m[1])
		if level > 3 { // input clamp (§5.5)
			level = 3
		}
		return &textNode{kind: "heading", text: m[2], level: level}
	}
	return &textNode{kind: "paragraph", text: stripped}
}

func parseField(m []string) *field {
	// groups: 0 full, 1 name, 2 label, 3 descriptor
	ctype, attrs := parseDescriptor(m[3])
	return &field{
		name:  m[1],
		label: m[2],
		// The regexp captures both an absent label group and an empty "()" as
		// "", so distinguish them by looking at the source: a label group is
		// present iff the text after "@name" begins with "(" (cf. Python's
		// m.group("label") returning None vs "").
		hasLabel: strings.HasPrefix(strings.TrimPrefix(m[0], "@"+m[1]), "("),
		typ:      strings.ToLower(ctype), // control type matched case-insensitively
		attrs:    attrs,
	}
}

// parse turns Formdown source into document-level nodes (*formBlock or
// *textNode), per the algorithm in §6.
func parse(source string) []any {
	var nodes []any
	var current *formBlock

	for _, line := range strings.Split(source, "\n") {
		s := strings.TrimSpace(line)
		if s == "" { // blank lines never close a form
			continue
		}

		if m := formRE.FindStringSubmatch(s); m != nil {
			if current != nil {
				nodes = append(nodes, current)
			}
			current = &formBlock{attrs: parseFormAttrs(m[1])}
			continue
		}

		if strings.HasPrefix(s, "@") {
			if m := fieldRE.FindStringSubmatch(s); m != nil {
				if current == nil { // implicit anonymous form (§5.1)
					current = &formBlock{attrs: map[string]string{}}
				}
				current.elements = append(current.elements, parseField(m))
				continue
			}
		}

		node := parseTextNode(s)
		if current != nil {
			current.elements = append(current.elements, node)
		} else {
			nodes = append(nodes, node)
		}
	}

	if current != nil {
		nodes = append(nodes, current)
	}
	return nodes
}

// --------------------------------------------------------------------------- //
// ID generation (SPEC.md §7.7)
// --------------------------------------------------------------------------- //

// idAllocator assigns unique control ids within one form block.
type idAllocator struct {
	counts map[string]int
}

func newIDAllocator() *idAllocator { return &idAllocator{counts: map[string]int{}} }

func slug(name string) string {
	s := strings.Trim(slugRE.ReplaceAllString(name, "-"), "-")
	if s == "" {
		return "field"
	}
	return s
}

func (a *idAllocator) allocate(f *field) string {
	base := slug(f.name)
	if explicit, ok := f.attrs["id"]; ok && explicit != "" {
		base = explicit
	}
	a.counts[base]++
	if a.counts[base] == 1 {
		return base
	}
	return base + "-" + strconv.Itoa(a.counts[base])
}

// --------------------------------------------------------------------------- //
// Field rendering helpers
// --------------------------------------------------------------------------- //

// fieldLabel returns the label text for a control: (Label), else the label=
// attribute, else the name.
func fieldLabel(f *field) string {
	if f.hasLabel {
		return f.label
	}
	if v, ok := f.attrs["label"]; ok {
		return v
	}
	return f.name
}

// addPassthrough copies non-reserved field attributes onto an element (§5.4).
func addPassthrough(attrs map[string]attrVal, f *field, reserved map[string]bool) {
	for key, value := range f.attrs {
		if reserved[key] {
			continue
		}
		if booleanAttrs[key] {
			if boolOn(key, value) {
				attrs[key] = bareAttr
			}
		} else {
			attrs[key] = valued(value)
		}
	}
}

func helpLine(f *field) []string {
	if v, ok := f.attrs["help"]; ok {
		return []string{`<div class="formdown-help">` + escape(v) + `</div>`}
	}
	return nil
}

type option struct{ value, label string }

// parseOptions parses the options attribute into (value, label) pairs (§5.6).
func parseOptions(f *field) []option {
	raw := f.attrs["options"]
	var pairs []option
	for _, entry := range strings.Split(raw, ",") {
		if strings.TrimSpace(entry) == "" { // skip empties from stray commas
			continue
		}
		var value, label string
		if strings.Contains(entry, "|") {
			value, label, _ = strings.Cut(entry, "|")
		} else if strings.Contains(entry, "=") {
			value, label, _ = strings.Cut(entry, "=")
		} else {
			value, label = entry, entry
		}
		pairs = append(pairs, option{value, label})
	}
	return pairs
}

// selectedValues returns the comma-separated value list of pre-selected values.
func selectedValues(f *field) map[string]bool {
	raw, ok := f.attrs["value"]
	if !ok || raw == "" {
		return nil
	}
	set := make(map[string]bool)
	for _, v := range strings.Split(raw, ",") {
		set[v] = true
	}
	return set
}

// --------------------------------------------------------------------------- //
// Per-control renderers
// --------------------------------------------------------------------------- //

func reservedWith(extra ...string) map[string]bool {
	m := make(map[string]bool, len(reservedAttrs)+len(extra))
	for k := range reservedAttrs {
		m[k] = true
	}
	for _, k := range extra {
		m[k] = true
	}
	return m
}

func labelLine(ctrlID, text string) string {
	return `<label class="formdown-label" for="` + escape(ctrlID) + `">` + escape(text) + `</label>`
}

func renderInput(f *field, ctrlID string) []string {
	attrs := map[string]attrVal{
		"class": valued(combineClasses("formdown-input formdown-input--"+f.typ, f.attrs["class"])),
		"id":    valued(ctrlID),
		"name":  valued(f.name),
		"type":  valued(f.typ),
	}
	addPassthrough(attrs, f, reservedAttrs)
	lines := []string{
		`<div class="formdown-field">`,
		labelLine(ctrlID, fieldLabel(f)),
		"<input " + renderAttrs(attrs) + ">",
	}
	lines = append(lines, helpLine(f)...)
	return append(lines, "</div>")
}

func renderTextarea(f *field, ctrlID string) []string {
	attrs := map[string]attrVal{
		"class": valued(combineClasses("formdown-input formdown-input--textarea", f.attrs["class"])),
		"id":    valued(ctrlID),
		"name":  valued(f.name),
	}
	addPassthrough(attrs, f, reservedWith("value"))
	content := escape(f.attrs["value"])
	lines := []string{
		`<div class="formdown-field">`,
		labelLine(ctrlID, fieldLabel(f)),
		"<textarea " + renderAttrs(attrs) + ">" + content + "</textarea>",
	}
	lines = append(lines, helpLine(f)...)
	return append(lines, "</div>")
}

func renderSelect(f *field, ctrlID string) []string {
	attrs := map[string]attrVal{
		"class": valued(combineClasses("formdown-input formdown-input--select", f.attrs["class"])),
		"id":    valued(ctrlID),
		"name":  valued(f.name),
	}
	addPassthrough(attrs, f, reservedWith("value"))
	selected := selectedValues(f)
	lines := []string{
		`<div class="formdown-field">`,
		labelLine(ctrlID, fieldLabel(f)),
		"<select " + renderAttrs(attrs) + ">",
	}
	for _, opt := range parseOptions(f) {
		oa := map[string]attrVal{"value": valued(opt.value)}
		if selected[opt.value] {
			oa["selected"] = bareAttr
		}
		lines = append(lines, "<option "+renderAttrs(oa)+">"+escape(opt.label)+"</option>")
	}
	lines = append(lines, "</select>")
	lines = append(lines, helpLine(f)...)
	return append(lines, "</div>")
}

func renderChoices(f *field, ctrlID string) []string {
	selected := selectedValues(f)
	container := "formdown-options"
	if f.attrs["layout"] == "vertical" {
		container += " formdown-options--vertical"
	}
	lines := []string{
		`<fieldset class="formdown-field formdown-field--choices">`,
		`<legend class="formdown-label">` + escape(fieldLabel(f)) + `</legend>`,
		`<div class="` + container + `">`,
	}
	for i, opt := range parseOptions(f) {
		optionID := ctrlID + "-" + strconv.Itoa(i+1)
		oa := map[string]attrVal{
			"class": valued(combineClasses("formdown-input formdown-input--"+f.typ, f.attrs["class"])),
			"id":    valued(optionID),
			"name":  valued(f.name),
			"type":  valued(f.typ),
			"value": valued(opt.value),
		}
		if selected[opt.value] {
			oa["checked"] = bareAttr
		}
		// Every non-reserved field attribute is applied to each option input.
		addPassthrough(oa, f, reservedWith("value"))
		lines = append(lines,
			`<label class="formdown-option" for="`+escape(optionID)+`">`+
				"<input "+renderAttrs(oa)+">"+
				`<span class="formdown-option-label">`+escape(opt.label)+`</span></label>`)
	}
	lines = append(lines, "</div>")
	lines = append(lines, helpLine(f)...)
	return append(lines, "</fieldset>")
}

func renderButton(f *field) []string {
	btnType := "reset"
	if f.typ == "submit" {
		btnType = "submit"
	}
	// Button text: label= attribute, else (Label), else name (§7.8).
	var text string
	if v, ok := f.attrs["label"]; ok {
		text = v
	} else if f.hasLabel {
		text = f.label
	} else {
		text = f.name
	}
	attrs := map[string]attrVal{
		"class": valued(combineClasses("formdown-button formdown-button--"+btnType, f.attrs["class"])),
		"name":  valued(f.name),
		"type":  valued(btnType),
	}
	addPassthrough(attrs, f, reservedAttrs)
	return []string{"<button " + renderAttrs(attrs) + ">" + escape(text) + "</button>"}
}

func renderField(f *field, ids *idAllocator) []string {
	switch {
	case buttonTypes[f.typ]:
		return renderButton(f)
	case f.typ == "textarea":
		return renderTextarea(f, ids.allocate(f))
	case f.typ == "select":
		return renderSelect(f, ids.allocate(f))
	case choiceTypes[f.typ]:
		return renderChoices(f, ids.allocate(f))
	case inputTypes[f.typ]:
		return renderInput(f, ids.allocate(f))
	default:
		return nil // unrecognised control type renders to nothing (§5.3)
	}
}

// --------------------------------------------------------------------------- //
// Text-node and form rendering
// --------------------------------------------------------------------------- //

func renderTextNode(node *textNode, inForm bool) []string {
	cls := func(base string) string {
		if inForm {
			return base + " " + base + "--form"
		}
		return base
	}
	switch node.kind {
	case "rule":
		return []string{`<hr class="` + cls("formdown-rule") + `">`}
	case "heading":
		level := node.level // output clamp 1–6 (§5.5)
		if level < 1 {
			level = 1
		}
		if level > 6 {
			level = 6
		}
		h := strconv.Itoa(level)
		return []string{"<h" + h + ` class="` + cls("formdown-heading") + `">` + escape(node.text) + "</h" + h + ">"}
	default:
		return []string{`<p class="` + cls("formdown-paragraph") + `">` + escape(node.text) + "</p>"}
	}
}

func formAttrs(form *formBlock) map[string]attrVal {
	author := form.attrs
	hasFile := false
	for _, e := range form.elements {
		if f, ok := e.(*field); ok && f.typ == "file" {
			hasFile = true
			break
		}
	}
	method := "get"
	if v, ok := author["method"]; ok {
		method = strings.ToLower(v)
	}
	out := map[string]attrVal{
		"action": valued(author["action"]),
		"class":  valued(combineClasses("formdown-form", author["class"])),
		"method": valued(method),
	}
	if v, ok := author["id"]; ok {
		out["id"] = valued(v)
	}
	if v, ok := author["enctype"]; ok {
		out["enctype"] = valued(v)
	} else if hasFile {
		out["enctype"] = valued("multipart/form-data")
	}

	handled := map[string]bool{"action": true, "class": true, "method": true, "id": true, "enctype": true}
	for key, value := range author {
		if handled[key] {
			continue
		}
		if booleanAttrs[key] {
			if boolOn(key, value) {
				out[key] = bareAttr
			}
		} else {
			out[key] = valued(value)
		}
	}
	return out
}

func renderForm(form *formBlock) []string {
	ids := newIDAllocator()
	lines := []string{"<form " + renderAttrs(formAttrs(form)) + ">"}
	for _, e := range form.elements {
		switch el := e.(type) {
		case *field:
			lines = append(lines, renderField(el, ids)...)
		case *textNode:
			lines = append(lines, renderTextNode(el, true)...)
		}
	}
	return append(lines, "</form>")
}

// --------------------------------------------------------------------------- //
// Public entry point
// --------------------------------------------------------------------------- //

// RenderHTML renders Formdown source to Core HTML (SPEC.md §7). The rendered
// nodes are wrapped in the formdown-document div and the result ends with a
// single trailing newline, matching the normative fixtures.
func RenderHTML(source string) string {
	var lines []string
	for _, node := range parse(source) {
		switch n := node.(type) {
		case *formBlock:
			lines = append(lines, renderForm(n)...)
		case *textNode:
			lines = append(lines, renderTextNode(n, false)...)
		}
	}

	body := strings.Join(lines, "\n")
	inner := "\n"
	if body != "" {
		inner = "\n" + body + "\n"
	}
	return `<div class="formdown-document">` + inner + "</div>\n"
}
