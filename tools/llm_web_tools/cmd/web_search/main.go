// web_search runs a web search and prints a flat numbered list of results.
package main

import (
	"context"
	"fmt"
	"io"
	"net/url"
	"os"
	"strings"
	"unicode/utf8"

	"llm_web_tools/internal/netutil"
)

const defaultN = 5

type options struct {
	n        int
	maxChars int
	urlsOnly bool
	json     bool
	searxng  string
}

func newTool(o *options) *netutil.Tool {
	return &netutil.Tool{
		Name:       "web_search",
		Usage:      "web_search [-n N] [--urls-only | --json] [--max-chars N] [--searxng URL] <query...>",
		Example:    "web_search -n 5 rust async",
		ExamplePos: []string{"rust", "async"},
		Flags: []*netutil.Flag{
			{Name: "n", Kind: netutil.Int, I: &o.n, Min: 1, Max: 50, Default: "5"},
			{Name: "max-chars", Kind: netutil.Int, I: &o.maxChars, Min: 50, Max: 1000000},
			{Name: "urls-only", Kind: netutil.Bool, B: &o.urlsOnly},
			{Name: "json", Kind: netutil.Bool, B: &o.json},
			{Name: "searxng", Kind: netutil.String, S: &o.searxng},
		},
		Exclusive: []string{"urls-only", "json"},
		Help:      helpText,
	}
}

const helpText = `web_search - search the web, get titles, snippets and direct URLs

Usage:
  web_search [-n N] [--urls-only | --json] [--max-chars N] [--searxng URL] <query...>

Flags:
  -n N            number of results (default 5, 1 to 50)
  --urls-only     print only the URLs, one per line
  --json          print [{"index","title","snippet","url"}] and nothing else
  --max-chars N   cap the total output by dropping whole trailing results
                  (default: no cap; minimum 50). Text output then ends with the
                  line "[...truncated at N chars]"; --json and --urls-only
                  print a note on stderr instead.
  --searxng URL   use this SearXNG instance first (scheme, host, optional port
                  and path only). An instance named by the SEARXNG_URL
                  environment variable may be on a local network; one given
                  here is checked like any other URL.
  -h, --help      show this help

Output (default):
  1. <Title> - <URL>
     <snippet>

Backends, in order: SearXNG (if set), DuckDuckGo, Bing. When an earlier one
fails, one line on stderr says which backend answered.
Exit codes: 0 results, 1 request failed, 2 bad call, 3 no results.

Examples:
  web_search rust async
  web_search -n 3 --json "pickup truck towing capacity"
  web_search --urls-only linux kernel 7.0 release | head -1
`

func main() {
	os.Exit(run(os.Args[1:], os.Stdout, os.Stderr))
}

func run(args []string, stdout, stderr io.Writer) int {
	var o options
	o.n = defaultN
	tool := newTool(&o)
	pos, help, uerr := tool.Parse(args)
	if uerr != nil {
		return tool.Report(stderr, uerr)
	}
	if help {
		fmt.Fprint(stdout, helpText)
		return netutil.ExitOK
	}
	query := netutil.OneLine(strings.Join(pos, " "))
	if query == "" {
		return tool.Report(stderr, &netutil.UsageError{Msg: "missing query"})
	}
	if utf8.RuneCountInString(query) > 400 {
		return tool.Report(stderr, &netutil.UsageError{Msg: "query is longer than 400 characters", Pos: []string{string([]rune(query)[:100])}})
	}

	env := strings.TrimSpace(os.Getenv("SEARXNG_URL"))
	searx := strings.TrimSpace(o.searxng)
	exempt := false
	if searx == "" {
		searx, exempt = env, true
	} else {
		exempt = env != "" && searx == env
	}
	var chain []backend
	if searx != "" {
		if err := checkSearxngURL(searx); err != nil {
			e := &netutil.UsageError{Msg: err.Error(), Drop: []string{"searxng"}}
			if o.searxng == "" {
				e.Msg = "SEARXNG_URL: " + e.Msg
				e.Try = "env -u SEARXNG_URL " + tool.Corrected(nil, 0, nil)
			}
			return tool.Report(stderr, e)
		}
		chain = append(chain, searxngBackend(searx, exempt))
	}
	chain = append(chain, ddgBackend(), bingBackend())

	ctx, cancel := context.WithTimeout(context.Background(), netutil.RunDeadline)
	defer cancel()
	var notes []string
	answered := false
	for _, b := range chain {
		res, err := b.run(ctx, query, o.n)
		switch {
		case err != nil:
			if b.name == "searxng" {
				notes = append(notes, "searxng unavailable")
			} else {
				notes = append(notes, fmt.Sprintf("%s: %s", b.name, netutil.Text(err.Error())))
			}
		case len(res) == 0:
			answered = true
			notes = append(notes, fmt.Sprintf("%s: no results", b.name))
		default:
			for i := range res {
				res[i].Index = i + 1
			}
			if len(notes) > 0 {
				fmt.Fprintf(stderr, "Note: %s; results from %s.\n", strings.Join(notes, "; "), b.name)
			}
			out, cut, err := render(res, o)
			if err != nil {
				fmt.Fprintf(stderr, "Error: could not format output: %v\n", err)
				return netutil.ExitFailed
			}
			if cut && (o.json || o.urlsOnly) {
				fmt.Fprintf(stderr, "Note: output cut to fit --max-chars %d; later results were left out.\n", o.maxChars)
			}
			fmt.Fprintln(stdout, out)
			return netutil.ExitOK
		}
	}

	if answered {
		if len(notes) > 1 {
			fmt.Fprintf(stderr, "Note: %s.\n", strings.Join(notes, "; "))
		}
		switch {
		case o.json:
			fmt.Fprintln(stdout, "[]")
		case o.urlsOnly:
			fmt.Fprintln(stderr, "no results")
		default:
			fmt.Fprintln(stdout, "no results")
		}
		return netutil.ExitNoMatch
	}
	fmt.Fprintf(stderr, "Error: search failed on every backend (%s). Check the network connection and retry, or read a page you already know with readit followed by its URL\n", strings.Join(notes, "; "))
	return netutil.ExitFailed
}

// checkSearxngURL accepts scheme, host, optional port and path, nothing else.
func checkSearxngURL(raw string) error {
	u, err := url.Parse(raw)
	switch {
	case err != nil || (u.Scheme != "http" && u.Scheme != "https") || u.Host == "":
		return fmt.Errorf("invalid SearXNG URL %q (it must look like http://host:port/path)", raw)
	case u.User != nil:
		return fmt.Errorf("the SearXNG URL must not contain credentials")
	case strings.ContainsAny(raw, "?#"):
		return fmt.Errorf("the SearXNG URL must be only scheme, host, optional port and path, with no query string or fragment")
	}
	return nil
}

func render(res []Result, o options) (string, bool, error) {
	if o.json {
		cut := false
		for {
			b, err := netutil.MarshalJSON(res)
			if err != nil {
				return "", false, err
			}
			if o.maxChars <= 0 || utf8.RuneCountInString(b) <= o.maxChars || len(res) == 0 {
				return b, cut, nil
			}
			res, cut = res[:len(res)-1], true
		}
	}
	blocks := make([]string, 0, len(res))
	for _, r := range res {
		switch {
		case o.urlsOnly:
			blocks = append(blocks, r.URL)
		case r.Snippet == "":
			blocks = append(blocks, fmt.Sprintf("%d. %s - %s", r.Index, r.Title, r.URL))
		default:
			blocks = append(blocks, fmt.Sprintf("%d. %s - %s\n   %s", r.Index, r.Title, r.URL, r.Snippet))
		}
	}
	if o.maxChars > 0 {
		if o.urlsOnly {
			kept, dropped := netutil.FitLines(blocks, o.maxChars)
			return strings.Join(kept, "\n"), dropped, nil
		}
		s, dropped := netutil.FitBlocks(blocks, o.maxChars)
		return s, dropped, nil
	}
	return strings.Join(blocks, "\n"), false, nil
}
