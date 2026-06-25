package formdown

import "strings"

// shlexSplit splits s into tokens using POSIX shell word-splitting, matching
// Python's shlex.split(s, posix=True) (with whitespace_split=True), as required
// by SPEC.md §4.3. The standard library has no equivalent, so it is implemented
// here directly. The rules:
//
//   - Unquoted whitespace ( \t\r\n) separates tokens.
//   - A backslash outside quotes escapes the next character literally.
//   - Single quotes are literal: every character up to the next single quote is
//     taken verbatim, with no escape processing.
//   - Inside double quotes a backslash escapes only " and \ (yielding " and \);
//     before any other character the backslash is kept literally.
//
// A separate value-unescape pass (§4.3.1) later decodes \n, \\ and \" within
// attribute values, so this function deliberately does not interpret them.
func shlexSplit(s string) []string {
	var tokens []string
	var cur strings.Builder
	started := false // whether the current token has begun (handles empty "")

	r := []rune(s)
	n := len(r)
	for i := 0; i < n; {
		c := r[i]
		switch {
		case isShlexSpace(c):
			if started {
				tokens = append(tokens, cur.String())
				cur.Reset()
				started = false
			}
			i++

		case c == '\'':
			started = true
			i++
			for i < n && r[i] != '\'' {
				cur.WriteRune(r[i])
				i++
			}
			if i < n { // consume closing quote (a missing one is tolerated)
				i++
			}

		case c == '"':
			started = true
			i++
			for i < n && r[i] != '"' {
				if r[i] == '\\' && i+1 < n && (r[i+1] == '"' || r[i+1] == '\\') {
					cur.WriteRune(r[i+1])
					i += 2
					continue
				}
				cur.WriteRune(r[i]) // includes a backslash before any other char
				i++
			}
			if i < n {
				i++
			}

		case c == '\\':
			started = true
			if i+1 < n {
				cur.WriteRune(r[i+1])
				i += 2
			} else {
				i++ // trailing backslash: nothing follows
			}

		default:
			started = true
			cur.WriteRune(c)
			i++
		}
	}
	if started {
		tokens = append(tokens, cur.String())
	}
	return tokens
}

func isShlexSpace(c rune) bool {
	return c == ' ' || c == '\t' || c == '\r' || c == '\n'
}
