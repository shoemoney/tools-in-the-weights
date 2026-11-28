package main

import (
	"bytes"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"regexp"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"llm_web_tools/internal/netutil"
)

var truncMarker = regexp.MustCompile(`\n\[\.\.\.truncated: (\d+) more chars\. Continue with --offset (\d+)\]\n$`)

func fixture(t testing.TB, name string) []byte {
	t.Helper()
	b, err := os.ReadFile("testdata/" + name)
	if err != nil {
		t.Fatal(err)
	}
	return b
}

func serve(t *testing.T, mux *http.ServeMux) *httptest.Server {
	t.Helper()
	srv := httptest.NewServer(mux)
	t.Cleanup(srv.Close)
	t.Setenv(netutil.AllowPrivateEnv, "1")
	return srv
}

func page(t *testing.T, name, contentType string) http.HandlerFunc {
	body := fixture(t, name)
	return func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", contentType)
		w.Write(body)
	}
}

func runCLI(stdin string, piped bool, args ...string) (code int, stdout, stderr string) {
	var o, e bytes.Buffer
	code = run(args, strings.NewReader(stdin), piped, &o, &e)
	return code, o.String(), e.String()
}

func TestDefaultOutput(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/news/lantern", page(t, "article.html", "text/html; charset=utf-8"))
	srv := serve(t, mux)
	code, out, errOut := runCLI("", false, srv.URL+"/news/lantern")
	if code != 0 || errOut != "" {
		t.Fatalf("code=%d stderr=%q", code, errOut)
	}
	if !strings.HasPrefix(out, "# Harbor Lantern Festival Returns to Brindlemoor\nSource: "+srv.URL+"/news/lantern\n\nThe annual lantern festival") {
		t.Errorf("header or first paragraph wrong:\n%.300s", out)
	}
	for _, want := range []string{"## What to expect", "- Lantern parade at dusk", "> We missed the lights", "```sh\ncurl -s"} {
		if !strings.Contains(out, want) {
			t.Errorf("missing %q", want)
		}
	}
	if strings.Contains(out, "Brindlemoor Gazette") || strings.Contains(out, "](") {
		t.Errorf("nav/footer or links leaked:\n%s", out)
	}
}

func TestLinksFlag(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/a/b", page(t, "article.html", "text/html"))
	srv := serve(t, mux)
	_, out, _ := runCLI("", false, "--links", srv.URL+"/a/b")
	if !strings.Contains(out, "[full programme]("+srv.URL+"/programme)") {
		t.Errorf("link not kept and resolved:\n%s", out)
	}
}

func TestJSONShapeAndFinalURL(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/short", func(w http.ResponseWriter, r *http.Request) { http.Redirect(w, r, "/long/page", 301) })
	mux.HandleFunc("/long/page", page(t, "article.html", "text/html"))
	srv := serve(t, mux)
	code, out, errOut := runCLI("", false, srv.URL+"/short", "--json")
	if code != 0 || errOut != "" {
		t.Fatalf("code=%d stderr=%q", code, errOut)
	}
	var m map[string]any
	if err := json.Unmarshal([]byte(out), &m); err != nil {
		t.Fatalf("%v: %q", err, out)
	}
	if len(m) != 8 {
		t.Errorf("fields: %v", m)
	}
	if m["url"] != srv.URL+"/short" || m["final_url"] != srv.URL+"/long/page" || m["truncated"] != false {
		t.Errorf("urls or flag wrong: %v", m)
	}
	content := m["content"].(string)
	if m["title"] != "Harbor Lantern Festival Returns to Brindlemoor" || int(m["char_count"].(float64)) != len([]rune(content)) {
		t.Errorf("title or char_count wrong: %v", m)
	}
	if strings.Count(out, "\n") != 1 {
		t.Errorf("json must be one line: %q", out)
	}
}

func TestTruncationMarker(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/", page(t, "article.html", "text/html"))
	srv := serve(t, mux)
	_, out, _ := runCLI("", false, "--max-chars", "200", srv.URL)
	if !truncMarker.MatchString(out) {
		t.Errorf("marker missing:\n%s", out)
	}
	body := out[strings.Index(out, "\n\n")+2:]
	body = truncMarker.ReplaceAllString(body, "")
	if n := len([]rune(body)); n > 200 || n < 100 {
		t.Errorf("body length %d", n)
	}
	if !strings.HasSuffix(body, "to") && strings.HasSuffix(body, " ") {
		t.Errorf("trailing space before marker: %q", body[len(body)-10:])
	}
	_, js, _ := runCLI("", false, "--max-chars=200", "--json", srv.URL)
	var m struct {
		Content   string
		Truncated bool
	}
	json.Unmarshal([]byte(js), &m)
	if !m.Truncated || !truncMarker.MatchString(m.Content+"\n") {
		t.Errorf("json: %q", js)
	}
	_, full, _ := runCLI("", false, srv.URL)
	if strings.Contains(full, "[...truncated") {
		t.Error("default budget of 8000 should not cut this page")
	}
}

func TestDefaultBudgetIs8000(t *testing.T) {
	long := "<html><head><title>Long</title></head><body><article>" + strings.Repeat("<p>"+strings.Repeat("word ", 30)+"</p>", 100) + "</article></body></html>"
	mux := http.NewServeMux()
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html")
		io.WriteString(w, long)
	})
	srv := serve(t, mux)
	_, out, _ := runCLI("", false, srv.URL)
	if !truncMarker.MatchString(out) {
		t.Errorf("default marker: %q", out[len(out)-60:])
	}
}

func TestStdinSingleURL(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/p", page(t, "article.html", "text/html"))
	srv := serve(t, mux)
	for name, in := range map[string]struct {
		stdin string
		args  []string
	}{
		"piped, no args":   {srv.URL + "/p\n", nil},
		"dash":             {srv.URL + "/p\n", []string{"-"}},
		"flags only":       {srv.URL + "/p\n", []string{"--max-chars", "300"}},
		"markdown listing": {"1. [Title](" + srv.URL + "/p) — Source\n", nil},
		"surrounding text": {"see <" + srv.URL + "/p>, then stop.\n", nil},
	} {
		code, out, errOut := runCLI(in.stdin, true, in.args...)
		if code != 0 || !strings.Contains(out, "Source: "+srv.URL+"/p\n") || errOut != "" {
			t.Errorf("%s: code=%d stderr=%q out=%.80q", name, code, errOut, out)
		}
	}
}

func TestStdinSeveralURLsReadsFirst(t *testing.T) {
	var hits atomic.Int32
	mux := http.NewServeMux()
	mux.HandleFunc("/first", func(w http.ResponseWriter, r *http.Request) {
		hits.Add(1)
		page(t, "article.html", "text/html")(w, r)
	})
	mux.HandleFunc("/second", func(w http.ResponseWriter, r *http.Request) { hits.Add(100) })
	srv := serve(t, mux)
	in := srv.URL + "/first\n" + srv.URL + "/second\n" + srv.URL + "/third\n"
	code, out, errOut := runCLI(in, true)
	if code != 0 || hits.Load() != 1 || !strings.Contains(out, "/first") {
		t.Errorf("code=%d hits=%d", code, hits.Load())
	}
	if strings.Count(errOut, "\n") != 1 || !strings.Contains(errOut, "2 more URL(s) on stdin ignored") {
		t.Errorf("stderr should be one line with the count: %q", errOut)
	}
}

func TestPositionalBeatsStdin(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/mine", page(t, "article.html", "text/html"))
	srv := serve(t, mux)
	code, out, errOut := runCLI("http://other.example/ignored\n", true, srv.URL+"/mine")
	if code != 0 || !strings.Contains(out, "/mine") || errOut != "" {
		t.Errorf("code=%d err=%q", code, errOut)
	}
}

func TestMissingURL(t *testing.T) {
	for name, c := range map[string]struct {
		stdin string
		piped bool
		args  []string
	}{
		"nothing":    {"", false, nil},
		"empty pipe": {"", true, nil},
		"blank dash": {"  \n", false, []string{"-"}},
		"flags only": {"", false, []string{"--json"}},
	} {
		code, out, errOut := runCLI(c.stdin, c.piped, c.args...)
		if code != 2 || out != "" || !strings.HasPrefix(errOut, "Error: ") || !strings.Contains(errOut, "Usage: readit") || !strings.Contains(errOut, "\nTry: readit ") {
			t.Errorf("%s: code=%d out=%q err=%q", name, code, out, errOut)
		}
	}
}

func TestUsageErrors(t *testing.T) {
	cases := []struct {
		args []string
		msg  string
		try  string
	}{
		{[]string{"https://a.example", "https://b.example"}, "expected one URL, got 2", "Try: readit https://a.example\n"},
		{[]string{"https://a.example", "--wat"}, "unknown flag --wat", "Try: readit https://a.example"},
		{[]string{"https://a.example", "--max-chars", "ten"}, `invalid value "ten"`, "Try: readit --max-chars 8000 https://a.example"},
		{[]string{"https://a.example", "--max-length", "300"}, "unknown flag --max-length", "Try: readit --max-chars 300 https://a.example"},
		{[]string{"ftp://a.example/f"}, `scheme "ftp" is not allowed`, "Try: readit"},
		{[]string{"https://user:pw@a.example/"}, "credentials", "Try: readit"},
	}
	for _, c := range cases {
		code, out, errOut := runCLI("", false, c.args...)
		if code != 2 || out != "" || !strings.Contains(errOut, c.msg) || !strings.Contains(errOut, c.try) {
			t.Errorf("%v: code=%d out=%q err=%q", c.args, code, out, errOut)
		}
	}
}

func TestJSOnlyPageFails(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/", page(t, "jsonly.html", "text/html"))
	srv := serve(t, mux)
	for _, mode := range [][]string{nil, {"--json"}} {
		code, out, errOut := runCLI("", false, append([]string{srv.URL}, mode...)...)
		if code != 1 || out != "" || !strings.Contains(errOut, "no readable text") || !strings.Contains(errOut, "web_search") {
			t.Errorf("%v: code=%d out=%q err=%q", mode, code, out, errOut)
		}
	}
}

func TestHTTPErrorsAndTypes(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/missing", func(w http.ResponseWriter, r *http.Request) { http.NotFound(w, r) })
	mux.HandleFunc("/denied", func(w http.ResponseWriter, r *http.Request) { http.Error(w, "no", 403) })
	mux.HandleFunc("/pdf", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/pdf")
		w.Write([]byte("%PDF-1.4"))
	})
	mux.HandleFunc("/sjis", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html; charset=shift_jis")
		w.Write([]byte("<p>x</p>"))
	})
	mux.HandleFunc("/text", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/plain; charset=utf-8")
		io.WriteString(w, "Plain notes about the Quillon river ferries and their timetable.\r\n")
	})
	srv := serve(t, mux)
	cases := map[string]string{
		"/missing": "HTTP 404",
		"/denied":  "HTTP 403",
		"/pdf":     `unsupported content type "application/pdf"`,
		"/sjis":    `unsupported charset "shift_jis"`,
	}
	for path, want := range cases {
		code, out, errOut := runCLI("", false, srv.URL+path)
		if code != 1 || out != "" || !strings.HasPrefix(errOut, "Error: ") || !strings.Contains(errOut, want) {
			t.Errorf("%s: code=%d out=%q err=%q", path, code, out, errOut)
		}
	}
	code, out, _ := runCLI("", false, srv.URL+"/text")
	if code != 0 || !strings.Contains(out, "Plain notes about the Quillon") || !strings.HasPrefix(out, "# ") {
		t.Errorf("text page: code=%d out=%q", code, out)
	}
}

func TestLatin1Page(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/", page(t, "latin1.html", "text/html"))
	srv := serve(t, mux)
	code, out, _ := runCLI("", false, srv.URL)
	if code != 0 || !strings.HasPrefix(out, "# Café Notes\n") || !strings.Contains(out, "crème brûlée with a “quoted” menu and prices from € 4") {
		t.Errorf("code=%d out=%q", code, out)
	}
}

func TestPrivateAddressRefused(t *testing.T) {
	var hit atomic.Int32
	mux := http.NewServeMux()
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) { hit.Add(1); io.WriteString(w, "secret") })
	srv := serve(t, mux)
	t.Setenv(netutil.AllowPrivateEnv, "") // turn the guard back on
	for _, target := range []string{srv.URL, "http://localhost:1/", "http://169.254.169.254/latest/", "http://2130706433/", "http://[::ffff:127.0.0.1]/"} {
		code, out, errOut := runCLI("", false, target)
		if code != 1 || out != "" || !strings.Contains(errOut, "blocked") || !strings.Contains(errOut, "private address") {
			t.Errorf("%s: code=%d out=%q err=%q", target, code, out, errOut)
		}
	}
	if hit.Load() != 0 {
		t.Error("a request reached the private server")
	}
}

// ---- Google News wrapper links ----

type gnewsFake struct {
	srv       *httptest.Server
	pageHits  atomic.Int32
	postHits  atomic.Int32
	lastFReq  atomic.Value
	respond   func(w http.ResponseWriter)
	pageBody  []byte
	articleOK bool
}

func newGnewsFake(t *testing.T, dest string) *gnewsFake {
	g := &gnewsFake{pageBody: fixture(t, "gnews_page.html")}
	g.respond = func(w http.ResponseWriter) {
		inner := fmt.Sprintf(`["garturlres",%q,1]`, dest)
		outer, _ := json.Marshal([][]any{{"wrb.fr", "Fbv4je", inner, nil, nil, nil, "generic"}, {"di", 15}})
		w.Header().Set("Content-Type", "application/json; charset=utf-8")
		fmt.Fprintf(w, ")]}'\n\n%s", outer)
	}
	mux := http.NewServeMux()
	mux.HandleFunc("/rss/articles/", func(w http.ResponseWriter, r *http.Request) {
		g.pageHits.Add(1)
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		w.Write(g.pageBody)
	})
	mux.HandleFunc("/_/DotsSplashUi/data/batchexecute", func(w http.ResponseWriter, r *http.Request) {
		g.postHits.Add(1)
		r.ParseForm()
		g.lastFReq.Store(r.PostForm.Get("f.req"))
		g.respond(w)
	})
	g.srv = serve(t, mux)
	googleBase = g.srv.URL
	t.Cleanup(func() { googleBase = "https://news.google.com" })
	return g
}

func TestGoogleWrapperResolved(t *testing.T) {
	art := http.NewServeMux()
	art.HandleFunc("/2026/lanterns", page(t, "article.html", "text/html"))
	artSrv := httptest.NewServer(art)
	defer artSrv.Close()
	g := newGnewsFake(t, artSrv.URL+"/2026/lanterns")

	code, out, errOut := runCLI("", false, g.srv.URL+"/rss/articles/OPAQUEID123?oc=5")
	if code != 0 || errOut != "" {
		t.Fatalf("code=%d err=%q", code, errOut)
	}
	if !strings.Contains(out, "Source: "+artSrv.URL+"/2026/lanterns\n") || !strings.Contains(out, "The annual lantern festival") {
		t.Errorf("article not read:\n%.300s", out)
	}
	freq, _ := g.lastFReq.Load().(string)
	for _, want := range []string{"Fbv4je", "garturlreq", "OPAQUEID123", "1795726918", "AdwtSYPgVHWFm7XvxyNQhRNGyDVU"} {
		if !strings.Contains(freq, want) {
			t.Errorf("f.req lacks %q: %s", want, freq)
		}
	}
	_, js, _ := runCLI("", false, "--json", g.srv.URL+"/articles/OPAQUEID123")
	var m map[string]any
	json.Unmarshal([]byte(js), &m)
	if m["url"] != g.srv.URL+"/articles/OPAQUEID123" || m["final_url"] != artSrv.URL+"/2026/lanterns" {
		t.Errorf("json urls: %v", m)
	}
}

func TestGoogleOldStyleIDNeedsNoRequest(t *testing.T) {
	art := http.NewServeMux()
	art.HandleFunc("/old", page(t, "article.html", "text/html"))
	artSrv := httptest.NewServer(art)
	defer artSrv.Close()
	g := newGnewsFake(t, "http://unused.example/")
	dest := artSrv.URL + "/old"
	b := append([]byte{0x08, 0x13, 0x22, byte(len(dest))}, dest...)
	b = append(b, 0xd2, 0x01, 0x00)
	id := base64.RawURLEncoding.EncodeToString(b)
	code, out, _ := runCLI("", false, g.srv.URL+"/rss/articles/"+id)
	if code != 0 || !strings.Contains(out, "Source: "+dest) {
		t.Errorf("code=%d out=%.100q", code, out)
	}
	if g.pageHits.Load() != 0 || g.postHits.Load() != 0 {
		t.Errorf("offline decode still made requests: %d/%d", g.pageHits.Load(), g.postHits.Load())
	}
}

func TestGoogleWrapperFailuresAreErrorsNotInterstitials(t *testing.T) {
	const wantMsg = `Error: could not resolve Google News link. Open it in a browser, or search for the article's headline with web_search`
	cases := map[string]func(g *gnewsFake){
		"consent page without attributes": func(g *gnewsFake) { g.pageBody = fixture(t, "gnews_interstitial.html") },
		"endpoint answers 500":            func(g *gnewsFake) { g.respond = func(w http.ResponseWriter) { http.Error(w, "x", 500) } },
		"response without a url": func(g *gnewsFake) {
			g.respond = func(w http.ResponseWriter) { io.WriteString(w, ")]}'\n\n[[\"er\",null,null]]") }
		},
		"destination is google again": func(g *gnewsFake) {
			g.respond = func(w http.ResponseWriter) {
				io.WriteString(w, ")]}'\n\n"+`[["wrb.fr","Fbv4je","[\"garturlres\",\"`+g.srv.URL+`/consent\",1]",null]]`)
			}
		},
	}
	for name, mutate := range cases {
		g := newGnewsFake(t, "http://unused.example/")
		mutate(g)
		code, out, errOut := runCLI("", false, g.srv.URL+"/rss/articles/OPAQUEID123")
		if code != 1 || out != "" || strings.TrimSpace(errOut) != wantMsg {
			t.Errorf("%s: code=%d out=%q err=%q", name, code, out, errOut)
		}
	}
}

func TestParseBatchExecuteVariants(t *testing.T) {
	good := map[string]string{
		"json":    ")]}'\n\n" + `[["wrb.fr","Fbv4je","[\"garturlres\",\"https://a.example/x?y=1\\u0026z=2\",1]",null]]`,
		"chunked": ")]}'\n\n123\n" + `[["wrb.fr","Fbv4je","[\"garturlres\",\"https://a.example/x\",1]",null,null,null,"generic"],["di",12]]` + "\n25\n[[\"e\",4,null,null,0]]",
	}
	for name, body := range good {
		if got := parseBatchExecute(body); !strings.HasPrefix(got, "https://a.example/x") {
			t.Errorf("%s: %q", name, got)
		}
	}
	if got := parseBatchExecute(")]}'\n\n[[\"wrb.fr\",\"Fbv4je\",\"[\\\"garturlres\\\",\\\"javascript:alert(1)\\\",1]\",null]]"); got != "" {
		t.Errorf("unsafe url accepted: %q", got)
	}
}

func TestExtractURLs(t *testing.T) {
	got := extractURLs("a https://x.example/a), b <https://y.example/b(c)> c https://z.example/d.")
	want := []string{"https://x.example/a", "https://y.example/b(c)", "https://z.example/d"}
	if strings.Join(got, " ") != strings.Join(want, " ") {
		t.Errorf("got %v", got)
	}
}

func TestSlowSiteTimesOut(t *testing.T) {
	old := netutil.Timeout
	netutil.Timeout = 300 * time.Millisecond
	defer func() { netutil.Timeout = old }()
	mux := http.NewServeMux()
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html")
		w.WriteHeader(200)
		for i := 0; i < 100; i++ {
			if _, err := w.Write([]byte("<p>x")); err != nil {
				return
			}
			w.(http.Flusher).Flush()
			time.Sleep(50 * time.Millisecond)
		}
	})
	srv := serve(t, mux)
	start := time.Now()
	code, _, errOut := runCLI("", false, srv.URL)
	if code != 1 || !strings.Contains(errOut, "timed out") || time.Since(start) > 2*time.Second {
		t.Errorf("code=%d err=%q took %s", code, errOut, time.Since(start))
	}
}

func TestHelp(t *testing.T) {
	code, out, errOut := runCLI("", false, "--help")
	if code != 0 || errOut != "" || !strings.Contains(out, "Usage:") || !strings.Contains(out, "Examples:") {
		t.Errorf("code=%d out=%q", code, out)
	}
}

func TestByteCapMarksTruncation(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html")
		io.WriteString(w, "<html><head><title>Big</title></head><body><article>")
		for i := 0; i < 20000; i++ {
			fmt.Fprintf(w, "<p class=\"pad pad pad pad pad pad pad pad pad pad pad pad pad pad pad pad pad pad pad pad pad pad pad pad pad\">Paragraph number %d.</p>", i)
		}
		io.WriteString(w, "<p>FINAL PARAGRAPH</p></article></body></html>")
	})
	srv := serve(t, mux)
	_, js, _ := runCLI("", false, "--json", "--max-chars", "1000000", srv.URL)
	var m struct {
		Content   string
		Truncated bool
	}
	if err := json.Unmarshal([]byte(js), &m); err != nil {
		t.Fatalf("%v: %.200q", err, js)
	}
	if !m.Truncated || !strings.HasSuffix(m.Content, "\n[...truncated: the page is larger than 2 MB]") || strings.Contains(m.Content, "FINAL PARAGRAPH") {
		t.Errorf("truncated=%v tail=%q", m.Truncated, m.Content[len(m.Content)-80:])
	}
	_, out, _ := runCLI("", false, "--max-chars", "1000000", srv.URL)
	if !strings.Contains(out, "[...truncated: the page is larger than 2 MB]") {
		t.Error("default output lacks the marker")
	}
}

func TestPathologicalPageFailsFast(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html")
		io.WriteString(w, "<html><body>"+strings.Repeat("<b>", 650000))
	})
	srv := serve(t, mux)
	start := time.Now()
	code, out, errOut := runCLI("", false, srv.URL)
	if code != 1 || out != "" || !strings.Contains(errOut, "too large or too deeply nested") || time.Since(start) > 3*time.Second {
		t.Errorf("code=%d err=%q took %s", code, errOut, time.Since(start))
	}
}

func TestTerminalControlsStripped(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/html", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html")
		io.WriteString(w, "<html><head><title>T\x1b[2Jitle</title></head><body><article><p>Visible \x1b[31mred\x1b[0m text\x08\x08 with an \x1b]52;c;ZXZpbA==\x07 osc sequence in it.</p></article></body></html>")
	})
	mux.HandleFunc("/text", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/plain")
		io.WriteString(w, "Plain \x1b[31mred\x1b[0m text\x08\x08 with an \x1b]52;c;ZXZpbA==\x07 osc sequence in it.\u0085\u009b")
	})
	srv := serve(t, mux)
	for _, p := range []string{"/html", "/text"} {
		for _, mode := range [][]string{nil, {"--json"}} {
			code, out, _ := runCLI("", false, append([]string{srv.URL + p}, mode...)...)
			if code != 0 || strings.ContainsAny(out, "\x1b\x07\x08\u0085\u009b") {
				t.Errorf("%s %v: code=%d controls survived: %q", p, mode, code, out)
			}
			if mode != nil && strings.Contains(out, `\u001b`) {
				t.Errorf("%s json carries escaped controls: %q", p, out)
			}
		}
	}
}

func TestSilentStdinGivesUp(t *testing.T) {
	old := stdinWait
	stdinWait = 200 * time.Millisecond
	defer func() { stdinWait = old }()
	pr, pw := io.Pipe()
	defer pw.Close()
	var o, e bytes.Buffer
	start := time.Now()
	code := run(nil, pr, true, &o, &e)
	if code != 2 || time.Since(start) > 2*time.Second || !strings.Contains(e.String(), "no URL arrived on stdin within") || !strings.Contains(e.String(), "Try: readit https://example.com/") {
		t.Errorf("code=%d took %s err=%q", code, time.Since(start), e.String())
	}
}

func TestSlowUpstreamStillWorksWithinTheWindow(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/p", page(t, "article.html", "text/html"))
	srv := serve(t, mux)
	pr, pw := io.Pipe()
	go func() {
		time.Sleep(100 * time.Millisecond)
		io.WriteString(pw, srv.URL+"/p\n")
		pw.Close()
	}()
	var o, e bytes.Buffer
	if code := run(nil, pr, true, &o, &e); code != 0 || !strings.Contains(o.String(), "Source: "+srv.URL+"/p") {
		t.Errorf("code=%d err=%q", code, e.String())
	}
}

func TestSchemeTypoDoesNotBecomeAHost(t *testing.T) {
	code, _, errOut := runCLI("", false, "http:/127.0.0.1/")
	if code != 2 || strings.Contains(errOut, "https://http") {
		t.Errorf("code=%d err=%q", code, errOut)
	}
	if !strings.Contains(errOut, "Try: readit https://127.0.0.1") {
		t.Errorf("try: %q", errOut)
	}
}

func TestWholeRunDeadline(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) { time.Sleep(1500 * time.Millisecond) })
	srv := serve(t, mux)
	old := netutil.RunDeadline
	netutil.RunDeadline = 300 * time.Millisecond
	defer func() { netutil.RunDeadline = old }()
	start := time.Now()
	code, _, errOut := runCLI("", false, srv.URL)
	if code != 1 || time.Since(start) > 1200*time.Millisecond || !strings.Contains(errOut, "timed out") {
		t.Errorf("code=%d took %s err=%q", code, time.Since(start), errOut)
	}
}

func shellSplit(line string) []string {
	var out []string
	var cur strings.Builder
	in, has := false, false
	for i := 0; i < len(line); i++ {
		c := line[i]
		switch {
		case in && c == '\'':
			in = false
		case in:
			cur.WriteByte(c)
		case c == '\'':
			in, has = true, true
		case c == ' ':
			if has || cur.Len() > 0 {
				out = append(out, cur.String())
				cur.Reset()
				has = false
			}
		default:
			cur.WriteByte(c)
		}
	}
	if has || cur.Len() > 0 {
		out = append(out, cur.String())
	}
	return out
}

func TestEveryTryLineRunsAndKeepsTheCallersArguments(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/p", page(t, "article.html", "text/html"))
	srv := serve(t, mux)
	u := srv.URL + "/p"
	cases := []struct {
		args []string
		keep []string
	}{
		{[]string{"--limit", "300", u}, []string{"--max-chars 300", u}},
		{[]string{"-n", "3", u}, []string{u}},
		{[]string{u, "http://b.example/other"}, []string{u}},
		{[]string{"--max-chars", "x", "--json", u}, []string{"--max-chars 8000", "--json", u}},
		{[]string{"--json", "--wat", u}, []string{"--json", u}},
		{[]string{"--json"}, []string{"--json", "https://example.com/"}},
		{[]string{"--links", "ftp://" + strings.TrimPrefix(srv.URL, "http://") + "/p"}, []string{"--links", "https://"}},
	}
	for _, c := range cases {
		code, _, errOut := runCLI("", false, c.args...)
		if code != 2 {
			t.Fatalf("%v: expected a usage error, got %d (%q)", c.args, code, errOut)
		}
		lines := strings.Split(strings.TrimSpace(errOut), "\n")
		try := strings.TrimPrefix(lines[len(lines)-1], "Try: ")
		for _, k := range c.keep {
			if !strings.Contains(try, k) {
				t.Errorf("%v: try %q lost %q", c.args, try, k)
			}
		}
		if strings.Contains(try, "<") {
			t.Errorf("%v: placeholder in %q", c.args, try)
		}
		parts := shellSplit(try)
		if len(parts) < 2 || parts[0] != "readit" {
			t.Errorf("%v: try %q", c.args, try)
			continue
		}
		args := parts[1:]
		for i, a := range args {
			// the sample URLs point at the public internet; run those against the test server instead
			if strings.HasPrefix(a, "https://example.com") || strings.HasPrefix(a, "https://127.0.0.1") || strings.HasPrefix(a, "https://"+strings.TrimPrefix(srv.URL, "http://")) {
				args[i] = u
			}
		}
		if code, out, errOut2 := runCLI("", false, args...); code != 0 || out == "" {
			t.Errorf("%v: try %q ran with code %d: %q %q", c.args, try, code, out, errOut2)
		}
	}
}

func TestFailureHintsArePasteable(t *testing.T) {
	mux := http.NewServeMux()
	mux.HandleFunc("/space-plants/hot-sauce.html", func(w http.ResponseWriter, r *http.Request) { http.NotFound(w, r) })
	srv := serve(t, mux)
	_, _, errOut := runCLI("", false, srv.URL+"/space-plants/hot-sauce.html")
	if strings.Contains(errOut, "<") || !strings.Contains(errOut, "web_search 'space plants hot sauce'") {
		t.Errorf("hint: %q", errOut)
	}
}
