package netutil

import (
	"errors"
	"net/url"
	"os"
	"strings"
	"testing"
	"time"
)

func readFixture(t *testing.T, name string) string {
	t.Helper()
	b, err := os.ReadFile("testdata/" + name)
	if err != nil {
		t.Fatal(err)
	}
	return string(b)
}

func TestArticleToMarkdown(t *testing.T) {
	base, _ := url.Parse("https://gazette.example/news/lantern")
	title, md, err := HTMLToMarkdown(readFixture(t, "article.html"), ReadOptions{Base: base})
	if err != nil {
		t.Fatal(err)
	}
	if title != "Harbor Lantern Festival Returns to Brindlemoor" {
		t.Errorf("title = %q", title)
	}
	for _, want := range []string{
		"# Harbor Lantern Festival Returns\n\nThe annual lantern festival",
		"## What to expect",
		"Visitors can expect forty floating lanterns, a night market, and a full programme of music. Tickets cost 5 coins & are sold at the harbour office.",
		"- Lantern parade at dusk\n- Night market by the quay\n  - Food stalls\n  - Craft tables\n- Fireworks over the bay",
		"1. Arrive early\n2. Bring a coat",
		"> We missed the lights more than we expected.\n>\n> It feels like the town is back.",
		"```sh\ncurl -s https://updates.festival.example/feed\necho \"done\"   # keeps  spacing\n```",
		"Use `festival --list` to print the schedule.",
		"Night | Start\nFriday | 19:00",
	} {
		if !strings.Contains(md, want) {
			t.Errorf("missing %q in:\n%s", want, md)
		}
	}
	for _, bad := range []string{
		"SITE BANNER", "Gazette", "News", "cookies", "Subscribe", "SVG TEXT", "JavaScript",
		"Reader comments", "Copyright", "Sign up", "tracking", "[full programme]", "color:red",
	} {
		if strings.Contains(md, bad) {
			t.Errorf("boilerplate %q leaked into:\n%s", bad, md)
		}
	}
	if strings.Contains(md, "\n\n\n") {
		t.Errorf("blank lines not normalised:\n%q", md)
	}
}

func TestLinksKept(t *testing.T) {
	base, _ := url.Parse("https://gazette.example/news/lantern")
	_, md, err := HTMLToMarkdown(readFixture(t, "article.html"), ReadOptions{Links: true, Base: base})
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(md, "a [full programme](https://gazette.example/programme) of music") {
		t.Errorf("link not resolved and kept:\n%s", md)
	}
}

func TestDensityRootWhenNoArticle(t *testing.T) {
	title, md, err := HTMLToMarkdown(readFixture(t, "nomain.html"), ReadOptions{})
	if err != nil {
		t.Fatal(err)
	}
	if title != "Plain Layout" {
		t.Errorf("title = %q", title)
	}
	if !strings.HasPrefix(md, "Ferrymen on the Quillon river") || !strings.Contains(md, "nineteen days.") {
		t.Errorf("content wrong: %q", md)
	}
	if strings.Contains(md, "Home") || strings.Contains(md, "four") {
		t.Errorf("link blocks leaked: %q", md)
	}
}

func TestMainPreferredOverBody(t *testing.T) {
	src := `<html><body><p>` + strings.Repeat("outside text ", 20) + `</p><main><p>` + strings.Repeat("inside main ", 20) + `</p></main></body></html>`
	_, md, _ := HTMLToMarkdown(src, ReadOptions{})
	if !strings.Contains(md, "inside main") || strings.Contains(md, "outside text") {
		t.Errorf("main not chosen: %q", md)
	}
}

func TestJSOnlyPageIsEmpty(t *testing.T) {
	_, md, _ := HTMLToMarkdown(`<html><head><title>App</title></head><body><div id="root"></div><script src="/app.js"></script><noscript>Enable JavaScript</noscript></body></html>`, ReadOptions{})
	if strings.TrimSpace(md) != "" {
		t.Errorf("expected empty body, got %q", md)
	}
}

func TestControlCharactersStripped(t *testing.T) {
	_, md, _ := HTMLToMarkdown("<html><body><article><p>Hello \x1b[31mred\x1b[0m world\x07 and \x1b]52;c;ZXZpbA==\x07more text to pass the minimum length.</p><pre>code\x1b[2Jline</pre></article></body></html>", ReadOptions{})
	if strings.ContainsAny(md, "\x1b\x07") {
		t.Errorf("control characters survived: %q", md)
	}
}

func TestNestedCodeStaysReadable(t *testing.T) {
	src := "<html><body><article><p>" + strings.Repeat("<code>", 200) + "deep text here to make it long enough" + strings.Repeat("</code>", 200) + " and the tail of the paragraph continues.</p></article></body></html>"
	start := time.Now()
	_, md, err := HTMLToMarkdown(src, ReadOptions{})
	if err != nil {
		t.Fatal(err)
	}
	if strings.Count(md, "`") != 2 || !strings.Contains(md, "`deep text here") {
		t.Errorf("backticks garbled: %q", md)
	}
	if time.Since(start) > time.Second {
		t.Errorf("took %s", time.Since(start))
	}
}

func TestPathologicalPagesFailFast(t *testing.T) {
	cases := map[string]string{
		"tag soup":      "<html><body>" + strings.Repeat("<b>", 700000),
		"deep nesting":  "<html><body>" + strings.Repeat("<div>", 5000) + "text",
		"nested inline": "<html><body><p>" + strings.Repeat("<code>", 100000) + "x",
	}
	for name, src := range cases {
		start := time.Now()
		_, _, err := HTMLToMarkdown(src, ReadOptions{})
		if !errors.Is(err, ErrTooComplex) {
			t.Errorf("%s: err = %v", name, err)
		}
		if d := time.Since(start); d > 3*time.Second {
			t.Errorf("%s: took %s", name, d)
		}
	}
}
