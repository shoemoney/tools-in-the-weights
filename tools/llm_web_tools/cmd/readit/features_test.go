package main

import (
	"encoding/json"
	"fmt"
	"net/http"
	"strconv"
	"strings"
	"testing"

	"llm_web_tools/internal/clitest"
	"llm_web_tools/internal/netutil"
)

// pieceOf returns the page text of one printed window: everything after the
// header's blank line, minus the trailing newline and the cut marker.
func pieceOf(t *testing.T, out string) (text string, next int) {
	t.Helper()
	i := strings.Index(out, "\n\n")
	if i < 0 {
		t.Fatalf("no header in %q", out)
	}
	text = strings.TrimSuffix(out[i+2:], "\n")
	next = -1
	if m := truncMarker.FindStringSubmatch(text + "\n"); m != nil {
		next, _ = strconv.Atoi(m[2])
		text = truncMarker.ReplaceAllString(text+"\n", "")
	}
	return text, next
}

func TestContinueThreeHopsRebuildsTheText(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/", page(t, "article.html", "text/html"))
	srv := serve(t, mux)
	_, fullOut, _ := runCLI("", false, "--max-chars", "100000", srv.URL)
	full, next := pieceOf(t, fullOut)
	if next != -1 || strings.Contains(fullOut, "[...truncated") {
		t.Fatalf("the full read must not be cut:\n%s", fullOut)
	}
	total := len([]rune(full))

	var rebuilt strings.Builder
	offset, hops := 0, 0
	for {
		args := []string{"--max-chars", "180", srv.URL}
		if offset > 0 {
			args = append(args, "--offset", strconv.Itoa(offset))
		}
		code, out, errOut := runCLI("", false, args...)
		if code != 0 || errOut != "" {
			t.Fatalf("offset %d: code=%d err=%q", offset, code, errOut)
		}
		text, nxt := pieceOf(t, out)
		if len([]rune(text)) > 180 {
			t.Errorf("piece longer than the budget: %d", len([]rune(text)))
		}
		rebuilt.WriteString(text)
		if nxt < 0 {
			break
		}
		wantRemaining := total - nxt
		m := truncMarker.FindStringSubmatch(out)
		if n, _ := strconv.Atoi(m[1]); n != wantRemaining {
			t.Errorf("marker says %d more chars, %d remain", n, wantRemaining)
		}
		if !strings.HasSuffix(out, "\n"+netutil.ContinueMarker(wantRemaining, nxt)+"\n") {
			t.Errorf("marker is not the last line:\n%s", out)
		}
		if nxt <= offset {
			t.Fatalf("offset did not advance: %d -> %d", offset, nxt)
		}
		offset = nxt
		hops++
	}
	if hops < 3 {
		t.Fatalf("only %d hops; the test needs three", hops)
	}
	if rebuilt.String() != full {
		t.Errorf("pieces do not rebuild the text\n--- rebuilt\n%s\n--- full\n%s", rebuilt.String(), full)
	}

	_, js, _ := runCLI("", false, "--max-chars", "180", "--json", srv.URL)
	var m struct {
		TotalChars int  `json:"total_chars"`
		NextOffset *int `json:"next_offset"`
		Truncated  bool
	}
	if err := json.Unmarshal([]byte(js), &m); err != nil || m.TotalChars != total || m.NextOffset == nil || !m.Truncated {
		t.Errorf("json: %v %q", err, js)
	}
	_, js, _ = runCLI("", false, "--json", srv.URL)
	if !strings.Contains(js, `"next_offset":null`) || !strings.Contains(js, `"truncated":false`) {
		t.Errorf("a complete read has next_offset null: %q", js)
	}
}

func TestOffsetPastTheEnd(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/", page(t, "article.html", "text/html"))
	srv := serve(t, mux)
	_, fullOut, _ := runCLI("", false, srv.URL)
	full, _ := pieceOf(t, fullOut)
	total := len([]rune(full))
	for _, off := range []int{total, total + 500} {
		code, out, errOut := runCLI("", false, "--offset", strconv.Itoa(off), "--json", srv.URL)
		if code != 1 || out != "" || !strings.Contains(errOut, fmt.Sprintf("--offset %d is at or past the end of the page text (%d chars)", off, total)) {
			t.Errorf("offset %d: code=%d out=%q err=%q", off, code, out, errOut)
		}
	}
	code, _, errOut := runCLI("", false, "--offset", strconv.Itoa(total-1), srv.URL)
	if code != 0 || errOut != "" {
		t.Errorf("the last character is readable: code=%d err=%q", code, errOut)
	}
	code, _, errOut = runCLI("", false, "--offset", "-4", srv.URL)
	if code != 2 || !strings.Contains(errOut, "Try: readit --offset 0 ") {
		t.Errorf("negative offset: code=%d err=%q", code, errOut)
	}
}

func TestGrep(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/", page(t, "article.html", "text/html"))
	srv := serve(t, mux)

	code, out, errOut := runCLI("", false, "--grep", "lantern parade", srv.URL)
	if code != 0 || errOut != "" {
		t.Fatalf("code=%d err=%q", code, errOut)
	}
	want := "# Harbor Lantern Festival Returns to Brindlemoor\nSource: " + srv.URL + "\nmatches: 1\n\n"
	if !strings.HasPrefix(out, want) {
		t.Fatalf("header wrong:\n%s", out)
	}
	if !strings.Contains(out, "Visitors can expect") || !strings.Contains(out, "- Lantern parade at dusk") || !strings.Contains(out, "1. Arrive early") || strings.Contains(out, "## What to expect") {
		t.Errorf("match with one paragraph of context each side missing:\n%s", out)
	}
	if strings.Contains(out, "We missed the lights") || strings.Contains(out, "annual lantern festival") {
		t.Errorf("paragraphs beyond the context leaked:\n%s", out)
	}

	// -C 0: only the matching paragraphs, groups split by a line "--".
	_, out, _ = runCLI("", false, "--grep", "FORTY|friday", "-C", "0", srv.URL)
	if !strings.Contains(out, "matches: 2\n") || !strings.Contains(out, "\n\n--\n\n") || strings.Contains(out, "## What to expect") {
		t.Errorf("-C 0 or separator wrong:\n%s", out)
	}
	// Overlapping context merges into one group, with no separator.
	_, out, _ = runCLI("", false, "--grep", "forty|lantern parade", srv.URL)
	if strings.Contains(out, "\n--\n") || strings.Contains(out, "\n\n--\n\n") {
		t.Errorf("touching groups must merge:\n%s", out)
	}

	// Case.
	code, out, _ = runCLI("", false, "--grep", "FORTY", "--case", srv.URL)
	if code != 3 || out != "no results\n" {
		t.Errorf("--case: code=%d out=%q", code, out)
	}
	code, out, _ = runCLI("", false, "--grep", "FORTY", srv.URL)
	if code != 0 || !strings.Contains(out, "matches: 1\n") {
		t.Errorf("default is case-insensitive: code=%d %q", code, out)
	}

	// No match: exit 3, stdout "no results", also with --json (an empty object).
	code, out, errOut = runCLI("", false, "--grep", "zzzzqq", srv.URL)
	if code != 3 || out != "no results\n" || errOut != "" {
		t.Errorf("no match: code=%d out=%q err=%q", code, out, errOut)
	}
	code, out, _ = runCLI("", false, "--grep", "zzzzqq", "--json", srv.URL)
	if code != 3 || !strings.Contains(out, `"content":""`) || !strings.Contains(out, `"next_offset":null`) {
		t.Errorf("json no match: code=%d out=%q", code, out)
	}

	// Offset and budget count the grep output.
	code, out, _ = runCLI("", false, "--grep", "lantern", "-C", "5", "--max-chars", "120", srv.URL)
	if code != 0 || !truncMarker.MatchString(out) {
		t.Fatalf("grep output must be cut by --max-chars:\n%s", out)
	}
	m := truncMarker.FindStringSubmatch(out)
	code, out2, errOut := runCLI("", false, "--grep", "lantern", "-C", "5", "--max-chars", "120", "--offset", m[2], srv.URL)
	if code != 0 || errOut != "" || !strings.Contains(out2, "matches: ") {
		t.Errorf("continuing a grep: code=%d err=%q\n%s", code, errOut, out2)
	}
	code, _, errOut = runCLI("", false, "--grep", "lantern", "--offset", "99999", srv.URL)
	if code != 1 || !strings.Contains(errOut, "past the end of the grep output") {
		t.Errorf("offset past grep output: code=%d err=%q", code, errOut)
	}
}

func TestGrepPlainTextUsesLines(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/log", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/plain")
		fmt.Fprint(w, "alpha one\nbeta two\n\ngamma three\ndelta four\nepsilon five\nzeta six\n")
	})
	srv := serve(t, mux)
	_, out, _ := runCLI("", false, "--grep", "delta", "-C", "1", srv.URL+"/log")
	if !strings.HasSuffix(out, "matches: 1\n\ngamma three\ndelta four\nepsilon five\n") {
		t.Errorf("plain text groups are lines:\n%s", out)
	}
}

func TestBadGrepPattern(t *testing.T) {
	code, out, errOut := runCLI("", false, "--grep", "a(b", "https://a.example/")
	if code != 2 || out != "" || !strings.HasPrefix(errOut, "Error: invalid --grep pattern: ") ||
		!strings.Contains(errOut, `Try: readit --grep 'a\(b' https://a.example/`) {
		t.Errorf("code=%d out=%q err=%q", code, out, errOut)
	}
	code, _, errOut = runCLI("", false, "--grep", "", "https://a.example/")
	if code != 2 || !strings.Contains(errOut, "--grep needs a pattern") {
		t.Errorf("empty pattern: code=%d err=%q", code, errOut)
	}
	// A pattern that would run away in a backtracking engine returns at once.
	mux := http.NewServeMux()
	mux.HandleFunc("/", page(t, "article.html", "text/html"))
	srv := serve(t, mux)
	code, _, _ = runCLI("", false, "--grep", "(a+)+$", srv.URL)
	if code != 0 && code != 3 {
		t.Errorf("code %d", code)
	}
}

func TestListingPageKeepsEveryStory(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/", page(t, "listing.html", "text/html"))
	srv := serve(t, mux)
	code, out, _ := runCLI("", false, srv.URL)
	if code != 0 {
		t.Fatalf("code %d", code)
	}
	for _, want := range []string{"Harbor pilots vote", "Quillon bridge repairs", "School orchestra", "Bakers report", "Library extends", "Tide table error", "Winter market moves", "Council debates"} {
		if !strings.Contains(out, want) {
			t.Errorf("story %q missing from the front page:\n%s", want, out)
		}
	}
	if strings.Contains(out, "Copyright") || strings.Contains(out, "Sport") {
		t.Errorf("furniture leaked:\n%s", out)
	}
}

func TestSingleArticleStillNarrows(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/", page(t, "article.html", "text/html"))
	srv := serve(t, mux)
	_, out, _ := runCLI("", false, srv.URL)
	if strings.Contains(out, "Reader comments") || strings.Contains(out, "weekly digest") {
		t.Errorf("an article page must stay narrowed to the article:\n%s", out)
	}
}

func TestMetaRefreshStubIsFollowedOnce(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/start", page(t, "refresh_stub.html", "text/html"))
	mux.HandleFunc("/real/page", page(t, "article.html", "text/html"))
	srv := serve(t, mux)
	code, out, errOut := runCLI("", false, srv.URL+"/start")
	if code != 0 || errOut != "" {
		t.Fatalf("code=%d err=%q", code, errOut)
	}
	if !strings.Contains(out, "Source: "+srv.URL+"/real/page\n") || !strings.Contains(out, "annual lantern festival") {
		t.Errorf("the refresh target was not read:\n%s", out)
	}
}

func TestRedirectStubsAreNoReadableText(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/js", page(t, "js_stub.html", "text/html"))
	mux.HandleFunc("/loop", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html")
		fmt.Fprint(w, `<html><head><meta http-equiv="refresh" content="0;url=/loop2"></head><body>Please click here if you are not redirected.</body></html>`)
	})
	mux.HandleFunc("/loop2", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html")
		fmt.Fprint(w, `<html><head><meta http-equiv="refresh" content="0;url=/loop"></head><body>Please click here if you are not redirected.</body></html>`)
	})
	srv := serve(t, mux)
	for _, p := range []string{"/js", "/loop"} {
		code, out, errOut := runCLI("", false, "--json", srv.URL+p)
		if code != 1 || out != "" || !strings.Contains(errOut, "no readable text on this page") {
			t.Errorf("%s: code=%d out=%q err=%q", p, code, out, errOut)
		}
	}
}

func TestMetaRefreshToAPrivateAddressIsBlocked(t *testing.T) {
	rep := clitest.NewReplay(t, func(c clitest.Call) clitest.Reply {
		return clitest.Reply{Header: map[string]string{"Content-Type": "text/html"},
			Body: `<html><head><meta http-equiv="refresh" content="0; url=http://192.168.1.20/admin"></head><body>Click here to be redirected.</body></html>`}
	})
	code, out, errOut := runCLI("", false, "https://stub.example/go")
	if code != 1 || out != "" || !strings.Contains(errOut, "blocked") {
		t.Errorf("code=%d out=%q err=%q", code, out, errOut)
	}
	for _, c := range rep.Calls() {
		if strings.Contains(c.URL, "192.168") {
			t.Errorf("the blocked target was requested: %v", c)
		}
	}
}

func TestTooManyURLsTryIsRunnable(t *testing.T) {
	for _, tc := range []struct {
		args []string
		try  string
	}{
		{[]string{"a", "b"}, "Try: readit https://example.com/\n"},
		{[]string{"a", "b", "--max-chars", "300"}, "Try: readit --max-chars 300 https://example.com/\n"},
		{[]string{"example.org", "b"}, "Try: readit example.org\n"},
		{[]string{"https://a.example", "https://b.example", "--grep", "x"}, "Try: readit --grep x https://a.example\n"},
	} {
		code, _, errOut := runCLI("", false, tc.args...)
		if code != 2 || !strings.HasSuffix(errOut, tc.try) {
			t.Errorf("%v: code=%d err=%q", tc.args, code, errOut)
		}
	}
}

func TestReplayEndToEnd(t *testing.T) {
	art := fixture(t, "article.html")
	rep := clitest.NewReplay(t, func(c clitest.Call) clitest.Reply {
		switch c.URL {
		case "https://news.example/old":
			return clitest.Reply{Status: 301, Header: map[string]string{"Location": "https://news.example/new"}}
		case "https://news.example/new":
			return clitest.Reply{Header: map[string]string{"Content-Type": "text/html; charset=utf-8"}, Body: string(art)}
		}
		return clitest.Reply{Status: 404, Header: map[string]string{"Content-Type": "text/plain"}, Body: "missing"}
	})
	code, out, errOut := runCLI("", false, "--json", "--max-chars", "300", "https://news.example/old")
	if code != 0 || errOut != "" {
		t.Fatalf("code=%d err=%q", code, errOut)
	}
	var j map[string]any
	json.Unmarshal([]byte(out), &j)
	if j["url"] != "https://news.example/old" || j["final_url"] != "https://news.example/new" || strings.Contains(out, "127.0.0.1") {
		t.Errorf("printed URLs must be the original ones: %s", out)
	}
	if len(rep.Calls()) != 2 {
		t.Errorf("calls: %+v", rep.Calls())
	}
	code, _, errOut = runCLI("", false, "https://news.example/nothing")
	if code != 1 || !strings.Contains(errOut, "https://news.example/nothing answered HTTP 404") || strings.Contains(errOut, "127.0.0.1") {
		t.Errorf("code=%d err=%q", code, errOut)
	}
}

func TestReplayBlockedLiteralAddresses(t *testing.T) {
	rep := clitest.NewReplay(t, func(c clitest.Call) clitest.Reply {
		return clitest.Reply{Body: "should never be asked", Header: map[string]string{"Content-Type": "text/plain"}}
	})
	for _, u := range []string{"http://127.0.0.1:8080/", "http://localhost/admin", "http://10.1.2.3/", "http://[::1]/", "http://0x7f000001/"} {
		code, out, errOut := runCLI("", false, "--json", u)
		if code != 1 || out != "" || !strings.Contains(errOut, "blocked") {
			t.Errorf("%s: code=%d out=%q err=%q", u, code, out, errOut)
		}
	}
	if n := len(rep.Calls()); n != 0 {
		t.Errorf("%d requests reached the replay server", n)
	}
}

func TestListingWithStoriesInSeparateWrappers(t *testing.T) {
	var sb strings.Builder
	sb.WriteString(`<html><head><title>Front</title></head><body><nav><a href="/">Home</a></nav><main>`)
	heads := []string{"Pier reopens", "Mill closes", "Choir tours", "Bus fares rise", "Kite fair returns"}
	for i, h := range heads {
		fmt.Fprintf(&sb, `<div class="slot slot%d"><div class="wrap"><article><h2>%s</h2><p>%s is the story of the day in Brindlemoor, and this paragraph gives its details at some length.</p></article></div></div>`, i, h, h)
	}
	sb.WriteString(`</main><footer>Footer text</footer></body></html>`)
	mux := http.NewServeMux()
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html")
		fmt.Fprint(w, sb.String())
	})
	srv := serve(t, mux)
	_, out, _ := runCLI("", false, srv.URL)
	for _, h := range heads {
		if !strings.Contains(out, "## "+h) {
			t.Errorf("%q missing:\n%s", h, out)
		}
	}
}
