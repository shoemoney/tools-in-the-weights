package netutil

import (
	"encoding/json"
	"fmt"
	"net/url"
	"regexp"
	"strings"
	"unicode"
	"unicode/utf8"

	"golang.org/x/net/html"
)

// OneLine makes outside text safe to print: control and invisible formatting
// characters are removed, every run of whitespace becomes one space.
func OneLine(s string) string {
	var sb strings.Builder
	sb.Grow(len(s))
	space := false
	for _, r := range s {
		switch {
		case r == utf8.RuneError, unicode.Is(unicode.Cf, r):
			continue
		case unicode.IsSpace(r), r == ' ', r == ' ':
			space = true
			continue
		case unicode.IsControl(r):
			continue
		}
		if space && sb.Len() > 0 {
			sb.WriteByte(' ')
		}
		space = false
		sb.WriteRune(r)
	}
	return sb.String()
}

var urlInText = regexp.MustCompile(`(?i)https?://\S+`)

// Text prepares outside text (a title, snippet or source name) for printing on
// one line. URLs inside it are replaced with [link], so the only URL on a line
// is the one the tool prints itself.
func Text(s string) string {
	return OneLine(urlInText.ReplaceAllString(OneLine(s), "[link]"))
}

// EscapeMarkdown backslash-escapes the characters that build Markdown links.
func EscapeMarkdown(s string) string {
	return strings.NewReplacer("[", `\[`, "]", `\]`, "(", `\(`, ")", `\)`).Replace(s)
}

// StripControls removes C0 and C1 control characters, including ESC and
// backspace, from text that is printed as is. Newline and tab stay; a
// carriage return that ends a line is folded into the newline.
func StripControls(s string) string {
	s = strings.ReplaceAll(s, "\r\n", "\n")
	return strings.Map(func(r rune) rune {
		switch {
		case r == '\n' || r == '\t':
			return r
		case r < 0x20 || r == 0x7f || (r >= 0x80 && r <= 0x9f):
			return -1
		}
		return r
	}, s)
}

// HostOf returns the host name of a URL without a leading www., or "".
func HostOf(raw string) string {
	u, err := url.Parse(raw)
	if err != nil {
		return ""
	}
	return strings.TrimPrefix(strings.ToLower(u.Hostname()), "www.")
}

// SafeURL returns raw when it is an absolute http or https URL with a host and
// no whitespace or control characters; otherwise ok is false. Credentials in
// the URL are removed.
func SafeURL(raw string) (string, bool) {
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return "", false
	}
	for _, r := range raw {
		if unicode.IsSpace(r) || unicode.IsControl(r) || unicode.Is(unicode.Cf, r) {
			return "", false
		}
	}
	u, err := url.Parse(raw)
	if err != nil || (u.Scheme != "http" && u.Scheme != "https") || u.Hostname() == "" {
		return "", false
	}
	if u.User != nil {
		u.User = nil
		return u.String(), true
	}
	return raw, true
}

// HTMLText strips tags from an HTML fragment, decodes entities and collapses
// whitespace to one line.
func HTMLText(s string) string {
	if !strings.ContainsAny(s, "<&") {
		return OneLine(s)
	}
	z := html.NewTokenizer(strings.NewReader(s))
	var sb strings.Builder
	for {
		switch z.Next() {
		case html.ErrorToken:
			return OneLine(sb.String())
		case html.TextToken:
			sb.Write(z.Text())
		case html.StartTagToken, html.EndTagToken, html.SelfClosingTagToken:
			sb.WriteByte(' ')
		}
	}
}

var danglingNumber = regexp.MustCompile(`\s+\d{1,3}\.$`)

// Snippet shortens a description to at most two sentences and about 280
// characters, cut at a word boundary. A full stop after a bare number or a
// very short word ("2.", "No.") does not end a sentence.
func Snippet(s string) string {
	s = Text(HTMLText(s))
	const limit = 280
	count, end := 0, -1
	rs := []rune(s)
	for i := 0; i < len(rs)-1; i++ {
		if (rs[i] == '.' || rs[i] == '!' || rs[i] == '?') && rs[i+1] == ' ' && !shortToken(rs[:i]) {
			count++
			if count == 2 {
				end = i + 1
				break
			}
		}
	}
	if end > 0 {
		rs = rs[:end]
	}
	out := string(rs)
	if len(rs) > limit {
		cut := limit
		for cut > limit/2 && rs[cut] != ' ' {
			cut--
		}
		out = strings.TrimRight(string(rs[:cut]), " ,;:-") + "..."
	}
	return strings.TrimSpace(danglingNumber.ReplaceAllString(out, ""))
}

// shortToken reports whether the word that ends before a full stop is a bare
// number or at most two letters, so the stop is not a sentence end.
func shortToken(before []rune) bool {
	i := len(before)
	for i > 0 && before[i-1] != ' ' {
		i--
	}
	w := before[i:]
	if len(w) == 0 {
		return true
	}
	digits := true
	for _, r := range w {
		if r < '0' || r > '9' {
			digits = false
		}
	}
	return digits || len(w) <= 2
}

// Marker is the line appended when output is cut to fit a budget.
func Marker(max int) string { return fmt.Sprintf("\n[...truncated at %d chars]", max) }

// TruncateText cuts s to at most max characters at a paragraph boundary when
// one falls in the second half of the budget, else at a word boundary, and
// appends the truncation marker. The marker is not counted in the budget.
func TruncateText(s string, max int) (string, bool) {
	rs := []rune(s)
	if len(rs) <= max {
		return s, false
	}
	cut := max
	switch {
	case unicode.IsSpace(rs[max]):
		// the budget ends exactly between words
	default:
		best := -1
		for i := max - 1; i >= max/2; i-- {
			if rs[i] == '\n' && i > 0 && rs[i-1] == '\n' {
				best = i - 1
				break
			}
		}
		if best < 0 {
			for i := max - 1; i >= max/2; i-- {
				if unicode.IsSpace(rs[i]) {
					best = i
					break
				}
			}
		}
		if best >= 0 {
			cut = best
		}
	}
	out := strings.TrimRightFunc(string(rs[:cut]), unicode.IsSpace)
	if strings.Count(out, "\n```")%2 == 1 || (strings.HasPrefix(out, "```") && strings.Count(out, "```")%2 == 1) {
		out += "\n```"
	}
	return out + Marker(max), true
}

// FitBlocks joins blocks with newlines and keeps whole blocks while they fit
// in max characters. When anything is dropped the truncation marker is added.
// If even the first block does not fit it is cut like any other text.
func FitBlocks(blocks []string, max int) (string, bool) {
	var kept []string
	used := 0
	for _, b := range blocks {
		n := utf8.RuneCountInString(b)
		add := n
		if len(kept) > 0 {
			add++
		}
		if used+add > max {
			break
		}
		kept = append(kept, b)
		used += add
	}
	if len(kept) == len(blocks) {
		return strings.Join(blocks, "\n"), false
	}
	if len(kept) == 0 {
		return TruncateText(blocks[0], max)
	}
	return strings.Join(kept, "\n") + Marker(max), true
}

// MarshalJSON encodes v on one line without HTML escaping, so URLs keep a
// literal & instead of &.
func MarshalJSON(v any) (string, error) {
	var sb strings.Builder
	enc := json.NewEncoder(&sb)
	enc.SetEscapeHTML(false)
	if err := enc.Encode(v); err != nil {
		return "", err
	}
	return strings.TrimRight(sb.String(), "\n"), nil
}

// FitLines keeps whole lines while they fit in max characters and reports
// whether any were dropped. No marker is added, for output that must stay
// machine readable.
func FitLines(lines []string, max int) ([]string, bool) {
	used := 0
	for i, l := range lines {
		add := utf8.RuneCountInString(l)
		if i > 0 {
			add++
		}
		if used+add > max {
			return lines[:i], true
		}
		used += add
	}
	return lines, false
}
