// fetch_trending lists current headlines and direct URLs for a few topics.
package main

import (
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"strings"
	"sync"
	"time"
	"unicode/utf8"

	"llm_web_tools/internal/netutil"
)

const (
	defaultN    = 5
	maxTopics   = 12
	defaultList = "tech space trucks games"
)

type options struct {
	n        int
	maxChars int
	hours    int
	urlsOnly bool
	markdown bool
	json     bool
}

func newTool(o *options) *netutil.Tool {
	return &netutil.Tool{
		Name:    "fetch_trending",
		Usage:   "fetch_trending [-n N] [--hours N] [--urls-only | --markdown | --json] [--max-chars N] [topic...]",
		Example: "fetch_trending -n 3 space",
		Flags: []*netutil.Flag{
			{Name: "n", Kind: netutil.Int, I: &o.n, Min: 1, Max: 50, Default: "5"},
			{Name: "hours", Kind: netutil.Int, I: &o.hours, Min: 1, Max: 168, Default: "24"},
			{Name: "max-chars", Kind: netutil.Int, I: &o.maxChars, Min: 50, Max: 1000000},
			{Name: "urls-only", Kind: netutil.Bool, B: &o.urlsOnly},
			{Name: "markdown", Kind: netutil.Bool, B: &o.markdown},
			{Name: "json", Kind: netutil.Bool, B: &o.json},
		},
		Exclusive: []string{"urls-only", "markdown", "json"},
		Help:      helpText,
	}
}

const helpText = `fetch_trending - what is current, as one numbered list of headlines with direct URLs

Usage:
  fetch_trending [-n N] [--hours N] [--urls-only | --markdown | --json] [--max-chars N] [topic...]

With no topic it uses: tech space trucks games
Presets (any case): tech, space, trucks, games. Any other word or phrase is
searched as a news topic.

Flags:
  -n N            items per topic (default 5, 1 to 50)
  --hours N       keep only items published in the last N hours (1 to 168);
                  items with no date are dropped. Without it, news items older
                  than 7 days are left out and undated items stay.
  --urls-only     print only the URLs, one per line
  --markdown      print "<number>. [title](url) — source, age"
  --json          print [{"index","topic","title","source","url"}] and nothing else;
                  items may also carry "published" (RFC 3339), and an item that is
                  an error line carries "error": true
  --max-chars N   cap the total output by dropping whole trailing lines or items
                  (default: no cap; minimum 50). Text output then ends with the
                  line "[...truncated at N chars]"; --json and --urls-only
                  print a note on stderr instead.
  -h, --help      show this help

Output (default):
  1. <title> (<source>, <age>) - <url>
  <age> is 45m, 3h or 2d, and is left out with its comma when the feed gave no date.

A topic that fails shows up as one line "Error fetching '<topic>': <reason>"
in its place (and on stderr) and the others still print.
Exit codes: 0 at least one item, 1 every topic failed, 2 bad call, 3 the
sources answered but nothing recent was found (stdout "no results", or [] with
--json).

Examples:
  fetch_trending
  fetch_trending -n 3 space "electric trucks"
  fetch_trending -n 3 --hours 6 space
  fetch_trending -n 1 --urls-only space | readit
`

func main() {
	os.Exit(run(os.Args[1:], os.Stdout, os.Stderr))
}

type slot struct {
	items []Item
	err   error
}

func run(args []string, stdout, stderr io.Writer) int {
	var o options
	o.n = defaultN
	tool := newTool(&o)
	topics, help, uerr := tool.Parse(args)
	if uerr != nil {
		return tool.Report(stderr, uerr)
	}
	if help {
		fmt.Fprint(stdout, helpText)
		return netutil.ExitOK
	}
	if _, err := netutil.NowFromEnv(); err != nil {
		return tool.Report(stderr, &netutil.UsageError{Msg: err.Error(), Try: "env -u " + netutil.NowEnv + " " + tool.Corrected(nil, 0, nil)})
	}
	filter := ageFilter{max: maxAge}
	if o.hours > 0 {
		filter = ageFilter{max: time.Duration(o.hours) * time.Hour, strict: true}
	}
	var clean []string
	for _, t := range topics {
		if t = netutil.OneLine(t); t != "" {
			clean = append(clean, t)
		}
	}
	if len(clean) == 0 {
		clean = strings.Fields(defaultList)
	}
	if len(clean) > maxTopics {
		return tool.Report(stderr, &netutil.UsageError{
			Msg:   fmt.Sprintf("too many topics (%d, limit %d)", len(clean), maxTopics),
			Limit: 3,
		})
	}

	ctx, cancel := context.WithTimeout(context.Background(), netutil.RunDeadline)
	defer cancel()
	slots := make([]slot, len(clean))
	var wg sync.WaitGroup
	for i, t := range clean {
		wg.Add(1)
		go func() {
			defer wg.Done()
			items, err := fetchTopic(ctx, t, o.n, filter)
			slots[i] = slot{items: items, err: err}
		}()
	}
	wg.Wait()

	var all []Item
	var failures []string
	okCount, nothing := 0, 0
	for i, s := range slots {
		if s.err != nil {
			var en *errNothing
			if errors.As(s.err, &en) {
				nothing++
			}
			msg := fmt.Sprintf("Error fetching '%s': %s", clean[i], netutil.OneLine(s.err.Error()))
			failures = append(failures, msg)
			all = append(all, Item{Topic: clean[i], Title: msg, Source: "Error", Error: true})
			continue
		}
		okCount++
		all = append(all, s.items...)
	}
	for i := range all {
		all[i].Index = i + 1
	}

	if okCount == 0 {
		for _, f := range failures {
			fmt.Fprintln(stderr, f)
		}
		if nothing > 0 {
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
		fmt.Fprintf(stderr, "Error: every topic failed. Check the network connection and try again, or try a different topic: %s\n", tool.Example)
		return netutil.ExitFailed
	}

	for _, f := range failures {
		fmt.Fprintln(stderr, f)
	}
	out, cut, err := render(all, o)
	if err != nil {
		fmt.Fprintf(stderr, "Error: could not format output: %v\n", err)
		return netutil.ExitFailed
	}
	if cut {
		fmt.Fprintf(stderr, "Note: output cut to fit --max-chars %d; later items were left out.\n", o.maxChars)
	}
	fmt.Fprintln(stdout, out)
	return netutil.ExitOK
}

func render(items []Item, o options) (out string, cut bool, err error) {
	if o.json {
		return renderJSON(items, o.maxChars)
	}
	var lines []string
	for _, it := range items {
		switch {
		case o.urlsOnly:
			if it.URL != "" {
				lines = append(lines, it.URL)
			}
		case o.markdown:
			title, src := netutil.EscapeMarkdown(it.Title), netutil.EscapeMarkdown(it.Source)
			if age := formatAge(it.Published); age != "" {
				src += ", " + age
			}
			if it.URL == "" {
				lines = append(lines, fmt.Sprintf("%d. %s — %s", it.Index, title, src))
			} else {
				lines = append(lines, fmt.Sprintf("%d. [%s](%s) — %s", it.Index, title, mdURL(it.URL), src))
			}
		default:
			by := it.Source
			if age := formatAge(it.Published); age != "" {
				by += ", " + age
			}
			if it.URL == "" {
				lines = append(lines, fmt.Sprintf("%d. %s (%s)", it.Index, it.Title, by))
			} else {
				lines = append(lines, fmt.Sprintf("%d. %s (%s) - %s", it.Index, it.Title, by, it.URL))
			}
		}
	}
	if o.maxChars > 0 && len(lines) > 0 {
		if o.urlsOnly {
			kept, dropped := netutil.FitLines(lines, o.maxChars)
			return strings.Join(kept, "\n"), dropped, nil
		}
		s, dropped := netutil.FitBlocks(lines, o.maxChars)
		return s, dropped, nil
	}
	return strings.Join(lines, "\n"), false, nil
}

func mdURL(s string) string {
	return strings.NewReplacer("(", "%28", ")", "%29").Replace(s)
}

// renderJSON keeps the exact shape. Under a character budget it drops whole
// trailing items, down to an empty list, instead of cutting any text.
func renderJSON(items []Item, maxChars int) (string, bool, error) {
	cut := false
	for {
		b, err := netutil.MarshalJSON(items)
		if err != nil {
			return "", false, err
		}
		if maxChars <= 0 || utf8.RuneCountInString(b) <= maxChars || len(items) == 0 {
			return b, cut, nil
		}
		items, cut = items[:len(items)-1], true
	}
}
