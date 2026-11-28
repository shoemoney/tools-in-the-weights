// readit fetches a page and prints its main content as clean Markdown.
package main

import (
	"context"
	"errors"
	"fmt"
	"io"
	"net/url"
	"os"
	"regexp"
	"strings"
	"time"
	"unicode"
	"unicode/utf8"

	"llm_web_tools/internal/netutil"
)

const defaultMaxChars = 8000

type options struct {
	maxChars int
	offset   int
	links    bool
	json     bool
	grep     string
	context  int
	caseSens bool
}

func newTool(o *options) *netutil.Tool {
	return &netutil.Tool{
		Name:       "readit",
		Usage:      "readit [--max-chars N] [--offset N] [--grep PATTERN [-C N] [--case]] [--links] [--json] <url | ->",
		Example:    "readit --max-chars 4000 https://example.com/",
		ExamplePos: []string{"https://example.com/"},
		MaxPos:     1,
		Expect:     "one URL",
		PosOK:      looksLikeURL,
		Flags: []*netutil.Flag{
			{Name: "max-chars", Kind: netutil.Int, I: &o.maxChars, Min: 50, Max: 1000000, Default: "8000"},
			{Name: "offset", Kind: netutil.Int, I: &o.offset, Min: 0, Max: 100000000, Default: "0"},
			{Name: "grep", Kind: netutil.String, S: &o.grep},
			{Name: "C", Kind: netutil.Int, I: &o.context, Min: 0, Max: 20, Default: "1"},
			{Name: "case", Kind: netutil.Bool, B: &o.caseSens},
			{Name: "links", Kind: netutil.Bool, B: &o.links},
			{Name: "json", Kind: netutil.Bool, B: &o.json},
		},
		Help: helpText,
	}
}

const helpText = `readit - read one web page as clean Markdown

Usage:
  readit [--max-chars N] [--offset N] [--grep PATTERN [-C N] [--case]] [--links] [--json] <url | ->
  <urls> | readit [flags]

The URL can also arrive on stdin, either with "-" or when input is piped. If
several URLs are piped, the first is read and the rest are ignored. With no
URL and an open, silent stdin it gives up after 2 seconds. Pages are read up
to 2 MB of HTML; a longer page is cut and marked as truncated.

Flags:
  --max-chars N   characters of page text to print (default 8000, 50 to 1000000);
                  the cut falls at a paragraph or word boundary
  --offset N      start N characters into the page text (default 0, 0 to
                  100000000); the cut marker names the offset that continues
  --grep PATTERN  print only the paragraphs (lines, for plain text) that match
                  PATTERN, a Go regular expression (RE2); case-insensitive
                  unless --case
  -C N            paragraphs of context around each match (default 1, 0 to 20);
                  used with --grep
  --case          make --grep case-sensitive
  --links         keep inline links as [text](url) (default: link text only)
  --json          print {"url","final_url","title","content","char_count",
                  "total_chars","truncated","next_offset"}; next_offset is null
                  when nothing remains
  -h, --help      show this help

Output (default):
  # <Page Title>
  Source: <final URL>

  <Markdown body>
  [...truncated: N more chars. Continue with --offset M]    (only when cut)

Output with --grep:
  # <Page Title>
  Source: <final URL>
  matches: K

  <group>

  --

  <group>

Groups are runs of matching paragraphs with their context, separated by a line
"--" with a blank line on each side. With --grep, --offset and --max-chars count the characters of the grep
output. A page with no match prints "no results" and exits 3.

Google News wrapper links (news.google.com/rss/articles/...) are resolved to
the article first. A page that only redirects (a meta refresh) is followed
once. Only public http and https pages are fetched; addresses on private or
local networks are refused.
Exit codes: 0 ok, 1 could not fetch or nothing readable, 2 bad call, 3 --grep
found no match.

Examples:
  readit https://example.com/
  readit --max-chars 2000 --links https://example.com/docs
  readit --max-chars 2000 --offset 2000 https://example.com/docs
  readit --grep "install|setup" -C 2 https://example.com/docs
  fetch_trending -n 1 --urls-only space | readit
`

func main() {
	piped := false
	if st, err := os.Stdin.Stat(); err == nil {
		piped = st.Mode()&os.ModeCharDevice == 0
	}
	os.Exit(run(os.Args[1:], os.Stdin, piped, os.Stdout, os.Stderr))
}

var urlInText = regexp.MustCompile(`https?://[^\s<>"']+`)

func extractURLs(text string) []string {
	var out []string
	for _, m := range urlInText.FindAllString(text, -1) {
		m = strings.TrimRight(m, ".,;:!?]")
		for strings.HasSuffix(m, ")") && strings.Count(m, ")") > strings.Count(m, "(") {
			m = strings.TrimSuffix(m, ")")
		}
		out = append(out, m)
	}
	return out
}

// stdinWait is how long readit waits for a URL on a silent stdin. Agent
// harnesses often leave stdin open and empty.
var stdinWait = 2 * time.Second

func readStdin(stdin io.Reader) (string, bool) {
	ch := make(chan string, 1)
	go func() {
		data, _ := io.ReadAll(io.LimitReader(stdin, 1<<20))
		ch <- string(data)
	}()
	select {
	case s := <-ch:
		return s, true
	case <-time.After(stdinWait):
		return "", false
	}
}

// stubChars is the length under which a page counts as a redirect stub when it
// says so.
const stubChars = 200

var redirectPhrase = regexp.MustCompile(`(?i)redirect|click here|if you are not|moved (permanently|to)|taking you`)

func looksLikeURL(s string) bool {
	s = strings.TrimSpace(s)
	if hostLike.MatchString(s) && !strings.Contains(s, "://") {
		return true
	}
	_, err := netutil.ValidateURL(s, false)
	return err == nil
}

var hostLike = regexp.MustCompile(`^[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(:[0-9]+)?([/?#].*)?$`)
var ipLike = regexp.MustCompile(`^[0-9]{1,3}(\.[0-9]{1,3}){3}(:[0-9]+)?([/?#].*)?$`)

// searchHint is a web_search command, built from the words in a URL, that the
// caller can run to find the page again.
func searchHint(raw string) string {
	words := []string{}
	if u, err := url.Parse(raw); err == nil {
		segs := strings.Split(strings.Trim(u.Path, "/"), "/")
		for k := len(segs) - 1; k >= 0 && len(words) < 4; k-- {
			var seg []string
			for _, w := range strings.FieldsFunc(segs[k], func(r rune) bool { return !unicode.IsLetter(r) }) {
				if len(w) > 2 && w != "html" && w != "htm" && w != "php" {
					seg = append(seg, w)
				}
			}
			words = append(seg, words...)
		}
		if len(words) == 0 {
			words = []string{strings.TrimPrefix(u.Hostname(), "www.")}
		}
	}
	if len(words) == 0 {
		words = []string{"topic"}
	}
	if len(words) > 8 {
		words = words[:8]
	}
	return "web_search " + netutil.Quote(strings.Join(words, " "))
}

// suggestURL turns a URL the tool refuses on syntax grounds into one it would
// accept: https, no credentials.
func suggestURL(raw string) string {
	u, err := url.Parse(raw)
	if err != nil || u.Host == "" {
		if h := strings.TrimPrefix(strings.TrimPrefix(raw, "http:/"), "https:/"); hostLike.MatchString(strings.TrimLeft(h, "/")) || ipLike.MatchString(strings.TrimLeft(h, "/")) {
			return "https://" + strings.TrimLeft(h, "/")
		}
		return "https://example.com/"
	}
	u.Scheme, u.User = "https", nil
	return u.String()
}

func run(args []string, stdin io.Reader, stdinPiped bool, stdout, stderr io.Writer) int {
	var o options
	o.maxChars = defaultMaxChars
	o.context = 1
	tool := newTool(&o)
	pos, help, uerr := tool.Parse(args)
	if uerr != nil {
		return tool.Report(stderr, uerr)
	}
	if help {
		fmt.Fprint(stdout, helpText)
		return netutil.ExitOK
	}

	var raw string
	switch {
	case len(pos) == 1 && pos[0] != "-":
		raw = pos[0]
	case stdinPiped || (len(pos) == 1 && pos[0] == "-"):
		text, ok := readStdin(stdin)
		urls := extractURLs(text)
		if len(urls) == 0 {
			if f := strings.Fields(text); len(f) > 0 {
				urls = []string{f[0]}
			}
		}
		if len(urls) == 0 {
			msg := "no URL on stdin"
			if !ok {
				msg = fmt.Sprintf("no URL arrived on stdin within %s", stdinWait)
			}
			return tool.Report(stderr, &netutil.UsageError{Msg: msg, Pos: []string{"https://example.com/"}})
		}
		raw = urls[0]
		if len(urls) > 1 {
			fmt.Fprintf(stderr, "Note: %d more URL(s) on stdin ignored; read the first only. Run readit once per URL.\n", len(urls)-1)
		}
	default:
		return tool.Report(stderr, &netutil.UsageError{Msg: "missing URL"})
	}

	raw = strings.TrimSpace(raw)
	if hostLike.MatchString(raw) && !strings.Contains(raw, "://") {
		raw = "https://" + raw
	}
	u, err := netutil.ValidateURL(raw, false)
	if err != nil {
		var be *netutil.BlockedError
		if errors.As(err, &be) {
			return fail(stderr, fmt.Sprintf("%v. Use a public http or https URL", err))
		}
		return tool.Report(stderr, &netutil.UsageError{Msg: err.Error(), Pos: []string{suggestURL(raw)}})
	}

	var re *regexp.Regexp
	if tool.Flag("grep").Set {
		if strings.TrimSpace(o.grep) == "" || utf8.RuneCountInString(o.grep) > 500 {
			return tool.Report(stderr, &netutil.UsageError{Msg: "--grep needs a pattern of 1 to 500 characters", Drop: []string{"grep"}})
		}
		re, err = netutil.GrepPattern(o.grep, o.caseSens)
		if err != nil {
			try := tool.Corrected([]string{"grep"}, 0, nil)
			try = strings.Replace(try, "readit ", "readit --grep "+netutil.Quote(regexp.QuoteMeta(o.grep))+" ", 1)
			return tool.Report(stderr, &netutil.UsageError{Msg: "invalid --grep pattern: " + strings.ReplaceAll(netutil.OneLine(err.Error()), "(?i)", ""), Try: try})
		}
	}

	ctx, cancel := context.WithTimeout(context.Background(), netutil.RunDeadline)
	defer cancel()
	target := u.String()
	if id, ok := isGoogleWrapper(u); ok {
		dest, err := resolveGoogle(ctx, id)
		if err != nil {
			return fail(stderr, "could not resolve Google News link. Open it in a browser, or search for the article's headline with web_search")
		}
		target = dest
	}

	var resp *netutil.Response
	var title, body string
	for followed := false; ; followed = true {
		resp, err = netutil.Fetch(ctx, netutil.Request{URL: target})
		if err != nil {
			return fail(stderr, fmt.Sprintf("%v. %s", err, hintFor(err, target)))
		}
		if !resp.OK() {
			return fail(stderr, fmt.Sprintf("%s answered HTTP %d. %s", resp.FinalURL, resp.Status, statusHint(resp.Status, target)))
		}
		isHTML := resp.ContentType == "text/html" || resp.ContentType == "application/xhtml+xml"
		if isHTML {
			base, _ := url.Parse(resp.FinalURL)
			title, body, err = netutil.HTMLToMarkdown(resp.Body, netutil.ReadOptions{Links: o.links, Base: base})
			if err != nil {
				return fail(stderr, fmt.Sprintf("could not convert the page: %v. To find another source run: %s", err, searchHint(target)))
			}
			if !followed && utf8.RuneCountInString(body) < stubChars {
				if next, ok := netutil.MetaRefreshTarget(resp.Body, base); ok && next != resp.FinalURL {
					target = next
					continue
				}
			}
		} else {
			title, body = "", strings.TrimSpace(netutil.StripControls(resp.Body))
		}
		break
	}
	n := utf8.RuneCountInString(body)
	if readableRunes(body) < 20 || (n < stubChars && redirectPhrase.MatchString(body)) {
		return fail(stderr, fmt.Sprintf("no readable text on this page (it may need JavaScript, or it is empty). To find another source run: %s", searchHint(target)))
	}
	title = netutil.Text(title)
	if title == "" {
		if fu, err := url.Parse(resp.FinalURL); err == nil {
			title = fu.Host
		}
	}
	body = dropDuplicateHeading(body, title)

	head := fmt.Sprintf("# %s\nSource: %s\n", title, resp.FinalURL)
	content := body
	if re != nil {
		plain := !(resp.ContentType == "text/html" || resp.ContentType == "application/xhtml+xml")
		joiner := "\n\n"
		if plain {
			joiner = "\n"
		}
		var matches int
		content, matches = netutil.GrepBlocks(netutil.SplitBlocks(body, plain), re, o.context, joiner)
		if matches == 0 {
			if o.json {
				return printJSON(stdout, stderr, jsonOut{URL: raw, FinalURL: resp.FinalURL, Title: title, NextOffset: nil}, netutil.ExitNoMatch)
			}
			fmt.Fprintln(stdout, "no results")
			return netutil.ExitNoMatch
		}
		head += fmt.Sprintf("matches: %d\n", matches)
	}

	total := utf8.RuneCountInString(content)
	if o.offset >= total {
		what := "the page text"
		if re != nil {
			what = "the grep output"
		}
		return fail(stderr, fmt.Sprintf("--offset %d is at or past the end of %s (%d chars). Use an offset below %d, or leave --offset out to start at the top", o.offset, what, total, total))
	}
	ch := netutil.CutChunk(content, o.offset, o.maxChars)
	out := ch.Text
	truncated := ch.Next >= 0
	var next *int
	if truncated {
		out += "\n" + netutil.ContinueMarker(ch.Remaining, ch.Next)
		next = &ch.Next
	} else if resp.Truncated {
		out += fmt.Sprintf("\n[...truncated: the page is larger than %d MB]", resp.Limit>>20)
		truncated = true
	}
	if o.json {
		return printJSON(stdout, stderr, jsonOut{raw, resp.FinalURL, title, out, utf8.RuneCountInString(out), total, truncated, next}, netutil.ExitOK)
	}
	fmt.Fprintf(stdout, "%s\n%s\n", head, out)
	return netutil.ExitOK
}

type jsonOut struct {
	URL        string `json:"url"`
	FinalURL   string `json:"final_url"`
	Title      string `json:"title"`
	Content    string `json:"content"`
	CharCount  int    `json:"char_count"`
	TotalChars int    `json:"total_chars"`
	Truncated  bool   `json:"truncated"`
	NextOffset *int   `json:"next_offset"`
}

func printJSON(stdout, stderr io.Writer, v jsonOut, code int) int {
	b, err := netutil.MarshalJSON(v)
	if err != nil {
		return fail(stderr, "could not format output: "+err.Error())
	}
	fmt.Fprintln(stdout, b)
	return code
}

func fail(stderr io.Writer, msg string) int {
	fmt.Fprintf(stderr, "Error: %s\n", msg)
	return netutil.ExitFailed
}

func hintFor(err error, target string) string {
	msg := err.Error()
	switch {
	case strings.HasPrefix(msg, "timed out"):
		return "The site was too slow; retry later or find another source with: " + searchHint(target)
	case strings.HasPrefix(msg, "unsupported content type"), strings.HasPrefix(msg, "unsupported charset"):
		return "Find a different page for the same information with: " + searchHint(target)
	case strings.HasPrefix(msg, "stopped after"), strings.Contains(msg, "redirect to a different host"):
		return "Open the URL in a browser to see where it leads"
	case strings.HasPrefix(msg, "blocked"):
		return "Use a public http or https URL"
	}
	return "Check the URL and the network connection, or find the page again with: " + searchHint(target)
}

func statusHint(status int, target string) string {
	switch status {
	case 401, 403, 429:
		return "The site refused automated access; try another source with: " + searchHint(target)
	case 404, 410:
		return "The page is gone or the URL is wrong; find it again with: " + searchHint(target)
	}
	return "Retry later or try another source with: " + searchHint(target)
}

func readableRunes(s string) int {
	n := 0
	for _, r := range s {
		if unicode.IsLetter(r) || unicode.IsDigit(r) {
			n++
		}
	}
	return n
}

func dropDuplicateHeading(body, title string) string {
	first, rest, _ := strings.Cut(body, "\n")
	if !strings.HasPrefix(first, "# ") {
		return body
	}
	h, t := strings.ToLower(netutil.OneLine(first[2:])), strings.ToLower(title)
	if len(h) >= 8 && (strings.Contains(t, h) || strings.Contains(h, t)) {
		return strings.TrimLeft(rest, "\n")
	}
	return body
}
