package main

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"fmt"
	"net/url"
	"strings"
	"time"

	"golang.org/x/net/html"

	"llm_web_tools/internal/netutil"
)

// Base URLs are variables so tests can point them at local servers.
var (
	ddgURL      = "https://html.duckduckgo.com/html/"
	bingWebBase = "https://www.bing.com"
)

// Result is one search hit.
type Result struct {
	Index   int    `json:"index"`
	Title   string `json:"title"`
	Snippet string `json:"snippet"`
	URL     string `json:"url"`
}

var errChallenge = errors.New("bot challenge page")

var retryPause = 400 * time.Millisecond

type backend struct {
	name string
	run  func(ctx context.Context, query string, n int) ([]Result, error)
}

func finish(res []Result, n int) []Result {
	seen := map[string]bool{}
	var out []Result
	for _, r := range res {
		r.Title = netutil.Text(r.Title)
		r.Snippet = netutil.Snippet(r.Snippet)
		u, ok := netutil.SafeURL(r.URL)
		if !ok || r.Title == "" || seen[u] {
			continue
		}
		seen[u] = true
		r.URL = u
		out = append(out, r)
		if len(out) == n {
			break
		}
	}
	return out
}

// ---- SearXNG ----

func searxngBackend(base string, exempt bool) backend {
	return backend{"searxng", func(ctx context.Context, q string, n int) ([]Result, error) {
		u := strings.TrimRight(base, "/") + "/search?q=" + url.QueryEscape(q) + "&format=json"
		if bu, err := url.Parse(base); err == nil {
			ctx = netutil.SameHostRedirects(ctx, bu.Host)
		}
		resp, err := netutil.Fetch(ctx, netutil.Request{URL: u, AllowPrivate: exempt})
		if err != nil {
			return nil, err
		}
		if !resp.OK() {
			hint := ""
			if resp.Status == 403 {
				hint = " (is the json format enabled on that instance?)"
			}
			return nil, fmt.Errorf("HTTP %d%s", resp.Status, hint)
		}
		return parseSearxng(resp.Body, n)
	}}
}

func parseSearxng(body string, n int) ([]Result, error) {
	var d struct {
		Results *[]struct {
			Title   string `json:"title"`
			URL     string `json:"url"`
			Content string `json:"content"`
		} `json:"results"`
	}
	if err := json.Unmarshal([]byte(body), &d); err != nil {
		return nil, fmt.Errorf("response was not SearXNG JSON")
	}
	if d.Results == nil {
		return nil, fmt.Errorf("the response has no results field; the API may have changed")
	}
	var res []Result
	for _, r := range *d.Results {
		res = append(res, Result{Title: r.Title, Snippet: r.Content, URL: r.URL})
	}
	out := finish(res, n)
	if len(*d.Results) > 0 && len(out) == 0 {
		return nil, fmt.Errorf("%d results in the response but none were usable; the API may have changed", len(*d.Results))
	}
	return out, nil
}

// ---- DuckDuckGo HTML ----

func ddgBackend() backend {
	return backend{"duckduckgo", func(ctx context.Context, q string, n int) ([]Result, error) {
		resp, err := netutil.Fetch(ctx, netutil.Request{
			URL:  ddgURL,
			Form: url.Values{"q": {q}, "b": {""}},
		})
		if err != nil {
			return nil, err
		}
		if resp.Status == 202 {
			return nil, errChallenge
		}
		if !resp.OK() {
			return nil, fmt.Errorf("HTTP %d", resp.Status)
		}
		res, err := parseDDG(resp.Body, n)
		if err != nil {
			return nil, err
		}
		if len(res) == 0 {
			if strings.Contains(resp.Body, "anomaly") {
				return nil, errChallenge
			}
			if !strings.Contains(resp.Body, "no-results") {
				return nil, fmt.Errorf("0 results parsed from a %d page; the page layout may have changed", resp.Status)
			}
		}
		return res, nil
	}}
}

func hasClass(n *html.Node, class string) bool {
	for _, a := range n.Attr {
		if a.Key == "class" {
			for _, c := range strings.Fields(a.Val) {
				if c == class {
					return true
				}
			}
		}
	}
	return false
}

func attrOf(n *html.Node, key string) string {
	for _, a := range n.Attr {
		if a.Key == key {
			return a.Val
		}
	}
	return ""
}

func textOf(n *html.Node) string {
	var sb strings.Builder
	var walk func(*html.Node)
	walk = func(x *html.Node) {
		if x.Type == html.TextNode {
			sb.WriteString(x.Data)
		}
		for c := x.FirstChild; c != nil; c = c.NextSibling {
			walk(c)
		}
	}
	walk(n)
	return sb.String()
}

func firstWithClass(n *html.Node, class string) *html.Node {
	if n.Type == html.ElementNode && hasClass(n, class) {
		return n
	}
	for c := n.FirstChild; c != nil; c = c.NextSibling {
		if r := firstWithClass(c, class); r != nil {
			return r
		}
	}
	return nil
}

func parseDDG(body string, n int) ([]Result, error) {
	doc, err := html.Parse(strings.NewReader(body))
	if err != nil {
		return nil, fmt.Errorf("unreadable page: %v", err)
	}
	var res []Result
	var walk func(*html.Node)
	walk = func(x *html.Node) {
		if x.Type == html.ElementNode && hasClass(x, "result") {
			if hasClass(x, "result--ad") {
				return
			}
			if a := firstWithClass(x, "result__a"); a != nil {
				r := Result{Title: textOf(a), URL: unwrapDDG(attrOf(a, "href"))}
				if s := firstWithClass(x, "result__snippet"); s != nil {
					r.Snippet = textOf(s)
				}
				if r.URL != "" {
					res = append(res, r)
				}
			}
			return
		}
		for c := x.FirstChild; c != nil; c = c.NextSibling {
			walk(c)
		}
	}
	walk(doc)
	return finish(res, n), nil
}

// unwrapDDG turns a //duckduckgo.com/l/?uddg=<encoded> link into its target.
func unwrapDDG(href string) string {
	base, _ := url.Parse("https://duckduckgo.com/")
	u, err := url.Parse(strings.TrimSpace(href))
	if err != nil {
		return ""
	}
	u = base.ResolveReference(u)
	if strings.HasSuffix(u.Hostname(), "duckduckgo.com") {
		if u.Path == "/l/" || u.Path == "/l" {
			if t := u.Query().Get("uddg"); t != "" {
				s, _ := netutil.SafeURL(t)
				return s
			}
		}
		return ""
	}
	s, _ := netutil.SafeURL(u.String())
	return s
}

// ---- Bing web RSS ----

func bingBackend() backend {
	return backend{"bing", func(ctx context.Context, q string, n int) ([]Result, error) {
		u := bingWebBase + "/search?q=" + url.QueryEscape(q) + "&format=rss"
		var lastErr error
		for attempt := 0; attempt < 2; attempt++ {
			if attempt > 0 {
				netutil.Pause(ctx, retryPause)
				if ctx.Err() != nil {
					break
				}
			}
			resp, err := netutil.Fetch(ctx, netutil.Request{URL: u})
			if err != nil {
				return nil, err
			}
			if !resp.OK() {
				return nil, fmt.Errorf("HTTP %d", resp.Status)
			}
			res, err := parseBingWeb(resp.Body, n)
			if err == nil {
				return res, nil
			}
			lastErr = err
		}
		return nil, fmt.Errorf("%v (tried twice)", lastErr)
	}}
}

func parseBingWeb(body string, n int) ([]Result, error) {
	if !strings.Contains(body[:min(len(body), 400)], "<rss") {
		return nil, fmt.Errorf("response was not an RSS feed")
	}
	var f struct {
		Items []struct {
			Title string `xml:"title"`
			Link  string `xml:"link"`
			Desc  string `xml:"description"`
		} `xml:"channel>item"`
	}
	if err := netutil.DecodeXML(body, &f); err != nil {
		return nil, fmt.Errorf("unreadable feed: %v", err)
	}
	var res []Result
	for _, it := range f.Items {
		res = append(res, Result{Title: it.Title, Snippet: it.Desc, URL: unwrapBingClick(it.Link)})
	}
	out := finish(res, n)
	if len(f.Items) > 0 && len(out) == 0 {
		return nil, fmt.Errorf("%d items in the feed but none had a usable link; the feed format may have changed", len(f.Items))
	}
	return out, nil
}

// unwrapBingClick decodes bing.com/ck/a?u=a1<base64url> tracking links.
func unwrapBingClick(link string) string {
	link = strings.TrimSpace(link)
	u, err := url.Parse(link)
	if err != nil {
		return ""
	}
	if strings.HasSuffix(u.Hostname(), "bing.com") && strings.HasPrefix(u.Path, "/ck/") {
		v := u.Query().Get("u")
		if strings.HasPrefix(v, "a1") {
			if b, err := base64.RawURLEncoding.DecodeString(strings.TrimRight(v[2:], "=")); err == nil {
				s, _ := netutil.SafeURL(string(b))
				return s
			}
		}
		return ""
	}
	return link
}
