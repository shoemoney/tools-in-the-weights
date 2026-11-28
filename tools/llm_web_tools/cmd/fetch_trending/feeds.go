package main

import (
	"context"
	"encoding/json"
	"fmt"
	"net/url"
	"strings"
	"time"

	"llm_web_tools/internal/netutil"
)

// Base URLs are variables so tests can point them at local servers.
var (
	redditBase     = "https://www.reddit.com"
	googleNewsBase = "https://news.google.com"
	bingNewsBase   = "https://www.bing.com"
)

// maxAge is how old a news item may be before it is dropped when --hours is
// not given.
const maxAge = 7 * 24 * time.Hour

var (
	now        = netutil.Now
	retryPause = 400 * time.Millisecond
)

// ageFilter decides which items are recent enough. Without --hours the
// default window applies to news and undated items stay; with --hours the
// window is that many hours and undated items are dropped.
type ageFilter struct {
	max    time.Duration
	strict bool
}

func (f ageFilter) keep(published string) bool {
	if f.max == 0 {
		return true
	}
	t, err := time.Parse(time.RFC3339, published)
	if err != nil {
		return !f.strict
	}
	return !t.Before(now().Add(-f.max))
}

func (f ageFilter) window() string {
	if f.strict {
		if f.max == time.Hour {
			return "the last hour"
		}
		return fmt.Sprintf("the last %d hours", int(f.max/time.Hour))
	}
	return "the last 7 days"
}

// formatAge writes how long ago an item was published: 45m, 3h or 2d. It is
// empty when the item has no date.
func formatAge(published string) string {
	t, err := time.Parse(time.RFC3339, published)
	if err != nil {
		return ""
	}
	d := now().Sub(t)
	switch {
	case d < time.Hour:
		return fmt.Sprintf("%dm", max(0, int(d/time.Minute)))
	case d < 24*time.Hour:
		return fmt.Sprintf("%dh", int(d/time.Hour))
	}
	return fmt.Sprintf("%dd", int(d/(24*time.Hour)))
}

// errNothing marks a topic whose sources answered but had nothing recent.
type errNothing struct{ msg string }

func (e *errNothing) Error() string { return e.msg }

// Item is one entry in the merged list.
type Item struct {
	Index     int    `json:"index"`
	Topic     string `json:"topic"`
	Title     string `json:"title"`
	Source    string `json:"source"`
	URL       string `json:"url"`
	Published string `json:"published,omitempty"`
	Error     bool   `json:"error,omitempty"`
}

type preset struct {
	subreddit string // Reddit source; empty for none
	newsQuery string // query used for the news search path and as the Reddit fallback
	googleTop string // Google News topic section id, when the preset has one
}

var presets = map[string]preset{
	"tech":   {newsQuery: "latest technology", googleTop: "TECHNOLOGY"},
	"space":  {subreddit: "space", newsQuery: "space"},
	"trucks": {subreddit: "Trucks", newsQuery: "pickup trucks"},
	"games":  {subreddit: "gaming", newsQuery: "video games"},
}

// fetchTopic resolves one topic into at most n items.
func fetchTopic(ctx context.Context, topic string, n int, f ageFilter) ([]Item, error) {
	p, isPreset := presets[strings.ToLower(topic)]
	var reasons []string
	if isPreset && p.subreddit != "" {
		rf := ageFilter{}
		if f.strict {
			rf = f
		}
		items, err := fetchReddit(ctx, p.subreddit, n, rf)
		if err == nil && len(items) > 0 {
			return tag(items, topic), nil
		}
		if err == nil {
			err = fmt.Errorf("no usable posts")
		}
		reasons = append(reasons, "reddit: "+err.Error())
	}
	query := topic
	if isPreset {
		query = p.newsQuery
	}
	items, empty, err := fetchNews(ctx, query, p.googleTop, n, f)
	if err == nil && len(items) > 0 {
		return tag(items, topic), nil
	}
	if err == nil {
		err = fmt.Errorf("no items returned")
	}
	reasons = append(reasons, err.Error())
	msg := strings.Join(reasons, "; ")
	if empty {
		return nil, &errNothing{msg}
	}
	return nil, fmt.Errorf("%s", msg)
}

func tag(items []Item, topic string) []Item {
	for i := range items {
		items[i].Topic = topic
	}
	return items
}

// fetchNews asks two news sources. A topic with a Google topic feed (tech)
// tries that first; otherwise Bing News goes first because its links carry the
// direct article URL. Each source's items are filtered to the last week.
func fetchNews(ctx context.Context, query, googleTopic string, n int, f ageFilter) (items []Item, empty bool, err error) {
	type source struct {
		name string
		get  func() ([]Item, error)
	}
	bing := source{"bing news", func() ([]Item, error) { return fetchBingNews(ctx, query) }}
	google := source{"google news", func() ([]Item, error) { return fetchGoogleNews(ctx, query, googleTopic) }}
	order := []source{bing, google}
	if googleTopic != "" {
		order = []source{google, bing}
	}
	var errs []string
	for _, s := range order {
		items, err := s.get()
		if err == nil {
			empty = true
			if len(items) == 0 {
				err = fmt.Errorf("no items returned")
			} else if items = selectItems(items, n, f); len(items) > 0 {
				return items, false, nil
			} else {
				err = fmt.Errorf("no items from %s", f.window())
			}
		}
		errs = append(errs, s.name+": "+err.Error())
	}
	return nil, empty, fmt.Errorf("%s", strings.Join(errs, "; "))
}

// selectItems drops stale items and puts msn.com links last, since msn.com
// serves a script shell that readit cannot read; they only fill up to n.
func selectItems(items []Item, n int, f ageFilter) []Item {
	var fresh, msn []Item
	for _, it := range items {
		if !f.keep(it.Published) {
			continue
		}
		if isMSN(it.URL) {
			msn = append(msn, it)
		} else {
			fresh = append(fresh, it)
		}
	}
	out := append(fresh, msn...)
	if len(out) > n {
		out = out[:n]
	}
	return out
}

func isMSN(raw string) bool {
	h := netutil.HostOf(raw)
	return h == "msn.com" || strings.HasSuffix(h, ".msn.com")
}

func getFeed(ctx context.Context, u string) (string, error) {
	resp, err := netutil.Fetch(ctx, netutil.Request{URL: u})
	if err != nil {
		return "", err
	}
	if !resp.OK() {
		return "", fmt.Errorf("HTTP %d", resp.Status)
	}
	if resp.Truncated {
		return "", fmt.Errorf("feed larger than %d bytes", resp.Limit)
	}
	return resp.Body, nil
}

// getFeedTwice asks again once, after a pause, when the first answer was a
// page that is not a feed. Bing sometimes answers a feed request with its HTML
// page. Network errors and error statuses are not retried.
func getFeedTwice[T any](ctx context.Context, u string, parse func(string) (T, error)) (T, error) {
	var zero T
	var lastErr error
	for attempt := 0; attempt < 2; attempt++ {
		if attempt > 0 {
			netutil.Pause(ctx, retryPause)
			if ctx.Err() != nil {
				break
			}
		}
		body, err := getFeed(ctx, u)
		if err != nil {
			return zero, err
		}
		v, err := parse(body)
		if err == nil {
			return v, nil
		}
		lastErr = err
	}
	return zero, fmt.Errorf("%v (tried twice)", lastErr)
}

func parseDate(s string) string {
	s = strings.TrimSpace(s)
	for _, layout := range []string{time.RFC1123, time.RFC1123Z, "Mon, 2 Jan 2006 15:04:05 MST", time.RFC3339} {
		if t, err := time.Parse(layout, s); err == nil {
			return t.UTC().Format(time.RFC3339)
		}
	}
	return ""
}

// ---- Reddit ----

type redditListing struct {
	Data struct {
		Children []struct {
			Data struct {
				Title      string  `json:"title"`
				URL        string  `json:"url"`
				Permalink  string  `json:"permalink"`
				Subreddit  string  `json:"subreddit"`
				Stickied   bool    `json:"stickied"`
				Over18     bool    `json:"over_18"`
				CreatedUTC float64 `json:"created_utc"`
			} `json:"data"`
		} `json:"children"`
	} `json:"data"`
}

func fetchReddit(ctx context.Context, sub string, n int, f ageFilter) ([]Item, error) {
	limit := min(n*3+10, 100)
	u := fmt.Sprintf("%s/r/%s/hot.json?limit=%d&raw_json=1", redditBase, url.PathEscape(sub), limit)
	resp, err := netutil.Fetch(ctx, netutil.Request{URL: u})
	if err != nil {
		return nil, err
	}
	if !resp.OK() {
		return nil, fmt.Errorf("HTTP %d", resp.Status)
	}
	return parseReddit(resp.Body, sub, n, f)
}

func parseReddit(body, sub string, n int, f ageFilter) ([]Item, error) {
	if !strings.HasPrefix(strings.TrimSpace(body), "{") {
		return nil, fmt.Errorf("response was not JSON")
	}
	var l redditListing
	if err := json.Unmarshal([]byte(body), &l); err != nil {
		return nil, fmt.Errorf("response was not JSON")
	}
	var items []Item
	for _, c := range l.Data.Children {
		d := c.Data
		if d.Stickied || d.Over18 {
			continue
		}
		title := netutil.Text(d.Title)
		if title == "" {
			continue
		}
		link := strings.TrimSpace(d.URL)
		if link == "" {
			link = "https://reddit.com" + d.Permalink
		}
		link, ok := netutil.SafeURL(link)
		if !ok {
			if link, ok = netutil.SafeURL("https://reddit.com" + d.Permalink); !ok {
				continue
			}
		}
		s := d.Subreddit
		if s == "" {
			s = sub
		}
		it := Item{Title: title, Source: "r/" + netutil.Text(s), URL: link}
		if d.CreatedUTC > 0 {
			it.Published = time.Unix(int64(d.CreatedUTC), 0).UTC().Format(time.RFC3339)
		}
		if !f.keep(it.Published) {
			continue
		}
		items = append(items, it)
		if len(items) == n {
			break
		}
	}
	return items, nil
}

// ---- RSS ----

type bingFeed struct {
	Items []struct {
		Title   string `xml:"title"`
		Link    string `xml:"link"`
		PubDate string `xml:"pubDate"`
		Source  string `xml:"Source"`
	} `xml:"channel>item"`
}

// fetchBingNews asks for the newest items first (qft=sortbydate).
func fetchBingNews(ctx context.Context, query string) ([]Item, error) {
	u := fmt.Sprintf("%s/news/search?q=%s&format=rss&qft=%s", bingNewsBase, url.QueryEscape(query), url.QueryEscape(`sortbydate="1"`))
	return getFeedTwice(ctx, u, parseBingNews)
}

func parseBingNews(body string) ([]Item, error) {
	if !strings.Contains(body[:min(len(body), 400)], "<rss") {
		return nil, fmt.Errorf("response was not an RSS feed")
	}
	var f bingFeed
	if err := netutil.DecodeXML(body, &f); err != nil {
		return nil, fmt.Errorf("unreadable feed: %v", err)
	}
	var items []Item
	seen := map[string]bool{}
	for _, it := range f.Items {
		direct, ok := unwrapBing(it.Link)
		if !ok || seen[direct] {
			continue
		}
		title := netutil.Text(it.Title)
		if title == "" {
			continue
		}
		seen[direct] = true
		src := netutil.Text(it.Source)
		if src == "" {
			src = netutil.HostOf(direct)
		}
		items = append(items, Item{Title: title, Source: src, URL: direct, Published: parseDate(it.PubDate)})
	}
	if len(f.Items) > 0 && len(items) == 0 {
		return nil, fmt.Errorf("%d items in the feed but none had a usable link; the feed format may have changed", len(f.Items))
	}
	return items, nil
}

// unwrapBing returns the destination of a Bing News click-tracking link.
func unwrapBing(link string) (string, bool) {
	u, err := url.Parse(strings.TrimSpace(link))
	if err != nil {
		return "", false
	}
	if dest := u.Query().Get("url"); dest != "" {
		return netutil.SafeURL(dest)
	}
	if strings.HasSuffix(u.Hostname(), "bing.com") {
		return "", false
	}
	return netutil.SafeURL(u.String())
}

type googleFeed struct {
	Items []struct {
		Title   string `xml:"title"`
		Link    string `xml:"link"`
		PubDate string `xml:"pubDate"`
		Source  struct {
			Name string `xml:",chardata"`
		} `xml:"source"`
	} `xml:"channel>item"`
}

func fetchGoogleNews(ctx context.Context, query, topic string) ([]Item, error) {
	const tail = "hl=en-US&gl=US&ceid=US:en"
	u := fmt.Sprintf("%s/rss/search?q=%s&%s", googleNewsBase, url.QueryEscape(query), tail)
	if topic != "" {
		u = fmt.Sprintf("%s/rss/headlines/section/topic/%s?%s", googleNewsBase, topic, tail)
	}
	body, err := getFeed(ctx, u)
	if err != nil {
		return nil, err
	}
	return parseGoogleNews(body)
}

func parseGoogleNews(body string) ([]Item, error) {
	var f googleFeed
	if err := netutil.DecodeXML(body, &f); err != nil {
		return nil, fmt.Errorf("unreadable feed: %v", err)
	}
	var items []Item
	for _, it := range f.Items {
		link, ok := netutil.SafeURL(it.Link)
		if !ok {
			continue
		}
		if lu, err := url.Parse(link); err == nil {
			if id, ok := netutil.GoogleArticleID(lu); ok {
				if direct, ok := netutil.DecodeGoogleNewsID(id); ok {
					link = direct
				}
			}
		}
		src := netutil.OneLine(it.Source.Name)
		title := netutil.OneLine(it.Title)
		if src != "" && strings.HasSuffix(title, " - "+src) {
			title = strings.TrimSuffix(title, " - "+src)
		} else if i := strings.LastIndex(title, " - "); i > 0 {
			title = title[:i]
		}
		title = netutil.Text(title)
		src = netutil.Text(src)
		if src == "" {
			src = netutil.HostOf(link)
		}
		if title == "" {
			continue
		}
		items = append(items, Item{Title: title, Source: src, URL: link, Published: parseDate(it.PubDate)})
	}
	if len(f.Items) > 0 && len(items) == 0 {
		return nil, fmt.Errorf("%d items in the feed but none had a usable link; the feed format may have changed", len(f.Items))
	}
	return items, nil
}
