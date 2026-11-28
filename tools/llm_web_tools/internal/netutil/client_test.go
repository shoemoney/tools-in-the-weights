package netutil

import (
	"bytes"
	"compress/gzip"
	"context"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

// exemptLoopback lets test servers on 127.0.0.1 through the guard while every
// other check stays on.
func exemptLoopback(t *testing.T) {
	t.Helper()
	guardExempt = func(a netip.AddrPort) bool { return a.Addr() == netip.MustParseAddr("127.0.0.1") }
	t.Cleanup(func() { guardExempt = nil })
}

func setTimeout(t *testing.T, d time.Duration) {
	t.Helper()
	old := Timeout
	Timeout = d
	t.Cleanup(func() { Timeout = old })
}

func TestFetchBasicAndFinalURL(t *testing.T) {
	exemptLoopback(t)
	mux := http.NewServeMux()
	mux.HandleFunc("/start", func(w http.ResponseWriter, r *http.Request) { http.Redirect(w, r, "/end", 302) })
	mux.HandleFunc("/end", func(w http.ResponseWriter, r *http.Request) {
		if !strings.Contains(r.UserAgent(), "Mozilla") {
			t.Errorf("user agent %q", r.UserAgent())
		}
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		fmt.Fprint(w, "<p>hello</p>")
	})
	srv := httptest.NewServer(mux)
	defer srv.Close()
	resp, err := Fetch(context.Background(), Request{URL: srv.URL + "/start"})
	if err != nil {
		t.Fatal(err)
	}
	if resp.FinalURL != srv.URL+"/end" || resp.Body != "<p>hello</p>" || resp.ContentType != "text/html" {
		t.Errorf("unexpected response: %+v", resp)
	}
}

func portOf(t *testing.T, srv *httptest.Server) uint16 {
	t.Helper()
	return netip.MustParseAddrPort(strings.TrimPrefix(srv.URL, "http://")).Port()
}

// exemptOnly lets exactly the given loopback ports through the guard.
func exemptOnly(t *testing.T, ports ...uint16) {
	t.Helper()
	guardExempt = func(a netip.AddrPort) bool {
		for _, p := range ports {
			if a.Addr() == netip.MustParseAddr("127.0.0.1") && a.Port() == p {
				return true
			}
		}
		return false
	}
	t.Cleanup(func() { guardExempt = nil })
}

// resolveTo makes the given host names resolve to 127.0.0.1, standing in for
// DNS that answers a public-looking name with a private address.
func resolveTo(t *testing.T, names ...string) {
	t.Helper()
	resolveOverride = func(host string) (string, bool) {
		for _, n := range names {
			if host == n {
				return "127.0.0.1", true
			}
		}
		return "", false
	}
	t.Cleanup(func() { resolveOverride = nil })
}

func mustBlocked(t *testing.T, err error, hits *atomic.Int32) {
	t.Helper()
	var be *BlockedError
	if !errors.As(err, &be) {
		t.Fatalf("want a BlockedError, got %v", err)
	}
	if !strings.Contains(be.Error(), "blocked as a private address") || !strings.Contains(be.Error(), "loopback") {
		t.Errorf("error does not say what was blocked: %v", be)
	}
	if hits.Load() != 0 {
		t.Errorf("the target server received %d request(s)", hits.Load())
	}
}

func TestLoopbackLiteralRefusedWithoutExemption(t *testing.T) {
	var hits atomic.Int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { hits.Add(1) }))
	defer srv.Close()
	_, err := Fetch(context.Background(), Request{URL: srv.URL})
	mustBlocked(t, err, &hits)
}

// A public-looking name whose DNS answer is 127.0.0.1 passes every check made
// on the URL; only the check on the address actually dialled can stop it.
func TestNameResolvingToLoopbackBlockedAtConnect(t *testing.T) {
	var hits atomic.Int32
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { hits.Add(1) }))
	defer srv.Close()
	resolveTo(t, "rebind.example")
	u := "http://rebind.example:" + fmt.Sprint(portOf(t, srv)) + "/"
	if _, err := ValidateURL(u, false); err != nil {
		t.Fatalf("the name itself must pass the early check: %v", err)
	}
	_, err := Fetch(context.Background(), Request{URL: u})
	mustBlocked(t, err, &hits)
}

func TestRedirectToPrivateAddressRefused(t *testing.T) {
	var hits atomic.Int32
	target := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { hits.Add(1) }))
	defer target.Close()
	tport := fmt.Sprint(portOf(t, target))
	resolveTo(t, "inner.example")
	for _, dest := range []string{
		"http://127.0.0.1:" + tport + "/admin", // literal, caught on the redirect
		"http://inner.example:" + tport + "/",  // name, caught at connect time
		"http://[::ffff:127.0.0.1]:" + tport + "/",
		"http://2130706433:" + tport + "/",
	} {
		first := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { http.Redirect(w, r, dest, 302) }))
		exemptOnly(t, portOf(t, first)) // the first hop is allowed; the redirect target is not
		_, err := Fetch(context.Background(), Request{URL: first.URL})
		first.Close()
		if err == nil {
			t.Errorf("redirect to %s was followed", dest)
			continue
		}
		var be *BlockedError
		if !errors.As(err, &be) {
			t.Errorf("redirect to %s: want BlockedError, got %v", dest, err)
		}
	}
	if hits.Load() != 0 {
		t.Errorf("redirect target received %d request(s)", hits.Load())
	}
}

func TestRedirectCheckRejectsEachKindOfTarget(t *testing.T) {
	check := clients[0].CheckRedirect
	via := []*http.Request{{}}
	for _, raw := range []string{"http://10.0.0.5/", "http://169.254.169.254/", "http://[::1]/", "http://localhost/", "http://0x7f000001/"} {
		req, _ := http.NewRequest("GET", raw, nil)
		var be *BlockedError
		if err := check(req, via); !errors.As(err, &be) {
			t.Errorf("%s: want BlockedError, got %v", raw, err)
		}
	}
	for _, raw := range []string{"file:///etc/passwd", "ftp://example.com/x", "http://user:pw@example.com/"} {
		req, _ := http.NewRequest("GET", raw, nil)
		if err := check(req, via); err == nil {
			t.Errorf("%s: redirect allowed", raw)
		}
	}
	req, _ := http.NewRequest("GET", "https://example.com/", nil)
	if err := check(req, via); err != nil {
		t.Errorf("a public redirect was refused: %v", err)
	}
}

func TestSameHostRedirectsOnly(t *testing.T) {
	exemptLoopback(t)
	other := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/plain")
		fmt.Fprint(w, "elsewhere")
	}))
	defer other.Close()
	mux := http.NewServeMux()
	mux.HandleFunc("/same", func(w http.ResponseWriter, r *http.Request) { http.Redirect(w, r, "/ok", 302) })
	mux.HandleFunc("/ok", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/plain")
		fmt.Fprint(w, "fine")
	})
	mux.HandleFunc("/away", func(w http.ResponseWriter, r *http.Request) { http.Redirect(w, r, other.URL, 302) })
	srv := httptest.NewServer(mux)
	defer srv.Close()
	host := strings.TrimPrefix(srv.URL, "http://")
	ctx := SameHostRedirects(context.Background(), host)
	if resp, err := Fetch(ctx, Request{URL: srv.URL + "/same"}); err != nil || resp.Body != "fine" {
		t.Errorf("same-host redirect: %v %v", resp, err)
	}
	if _, err := Fetch(ctx, Request{URL: srv.URL + "/away"}); err == nil || !strings.Contains(err.Error(), "different host") {
		t.Errorf("cross-host redirect should be refused, got %v", err)
	}
}

func TestTooManyRedirects(t *testing.T) {
	exemptLoopback(t)
	hops := 0
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		hops++
		http.Redirect(w, r, fmt.Sprintf("/%d", hops), 302)
	}))
	defer srv.Close()
	_, err := Fetch(context.Background(), Request{URL: srv.URL})
	if err == nil || !strings.Contains(err.Error(), "5 redirects") {
		t.Fatalf("got %v", err)
	}
	if hops != MaxRedirects+1 {
		t.Errorf("server saw %d requests, want %d", hops, MaxRedirects+1)
	}
}

func TestExactlyFiveRedirectsAllowed(t *testing.T) {
	exemptLoopback(t)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var n int
		fmt.Sscanf(r.URL.Path, "/%d", &n)
		if n >= 5 {
			w.Header().Set("Content-Type", "text/plain")
			fmt.Fprint(w, "arrived")
			return
		}
		http.Redirect(w, r, fmt.Sprintf("/%d", n+1), 302)
	}))
	defer srv.Close()
	resp, err := Fetch(context.Background(), Request{URL: srv.URL + "/0"})
	if err != nil || resp.Body != "arrived" {
		t.Fatalf("resp=%+v err=%v", resp, err)
	}
}

func TestDripFeedHitsTotalDeadline(t *testing.T) {
	exemptLoopback(t)
	setTimeout(t, 400*time.Millisecond)
	done := make(chan struct{})
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/plain")
		w.WriteHeader(200)
		fl := w.(http.Flusher)
		for i := 0; i < 200; i++ {
			select {
			case <-done:
				return
			case <-r.Context().Done():
				return
			case <-time.After(60 * time.Millisecond):
			}
			if _, err := w.Write([]byte("x")); err != nil {
				return
			}
			fl.Flush()
		}
	}))
	defer srv.Close()
	defer close(done)
	start := time.Now()
	_, err := Fetch(context.Background(), Request{URL: srv.URL})
	took := time.Since(start)
	if err == nil || !strings.Contains(err.Error(), "timed out") {
		t.Fatalf("want timeout, got %v", err)
	}
	if took > 2*time.Second {
		t.Errorf("drip feed held the call open for %s", took)
	}
}

// The server streams without end and counts what it managed to send; a client
// that stops reading at the cap stops the server within the socket buffers.
func TestBodyCapStopsReading(t *testing.T) {
	exemptLoopback(t)
	var sent atomic.Int64
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/plain")
		chunk := bytes.Repeat([]byte("a"), 64<<10)
		for r.Context().Err() == nil {
			n, err := w.Write(chunk)
			sent.Add(int64(n))
			if err != nil {
				return
			}
		}
	}))
	defer srv.Close()
	resp, err := Fetch(context.Background(), Request{URL: srv.URL})
	if err != nil {
		t.Fatal(err)
	}
	if int64(len(resp.Body)) != MaxBody || !resp.Truncated || resp.Limit != MaxBody {
		t.Errorf("len=%d truncated=%v limit=%d", len(resp.Body), resp.Truncated, resp.Limit)
	}
	time.Sleep(100 * time.Millisecond)
	if got := sent.Load(); got > MaxBody+16<<20 {
		t.Errorf("server sent %d bytes: the client kept reading past the cap", got)
	}
}

func TestHTMLCap(t *testing.T) {
	exemptLoopback(t)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html")
		w.Write(bytes.Repeat([]byte("<p>x</p>"), 500000))
	}))
	defer srv.Close()
	resp, err := Fetch(context.Background(), Request{URL: srv.URL})
	if err != nil || !resp.Truncated || int64(len(resp.Body)) != MaxHTMLBody || resp.Limit != MaxHTMLBody {
		t.Errorf("len=%d truncated=%v err=%v", len(resp.Body), resp.Truncated, err)
	}
}

func TestGzipDecoded(t *testing.T) {
	exemptLoopback(t)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if !strings.Contains(r.Header.Get("Accept-Encoding"), "gzip") {
			t.Error("gzip not offered")
		}
		w.Header().Set("Content-Type", "text/plain")
		w.Header().Set("Content-Encoding", "gzip")
		zw := gzip.NewWriter(w)
		zw.Write([]byte("compressed hello"))
		zw.Close()
	}))
	defer srv.Close()
	resp, err := Fetch(context.Background(), Request{URL: srv.URL})
	if err != nil || resp.Body != "compressed hello" {
		t.Fatalf("resp=%+v err=%v", resp, err)
	}
}

func TestContentTypeRefused(t *testing.T) {
	exemptLoopback(t)
	for _, ct := range []string{"image/png", "application/pdf", "application/octet-stream", "video/mp4"} {
		srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Content-Type", ct)
			w.Write([]byte{0x89, 'P', 'N', 'G'})
		}))
		_, err := Fetch(context.Background(), Request{URL: srv.URL})
		srv.Close()
		if err == nil || !strings.Contains(err.Error(), ct) {
			t.Errorf("%s: err = %v", ct, err)
		}
	}
}

func TestCharsets(t *testing.T) {
	exemptLoopback(t)
	serve := func(ct string, body []byte) (*Response, error) {
		srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Content-Type", ct)
			w.Write(body)
		}))
		defer srv.Close()
		return Fetch(context.Background(), Request{URL: srv.URL})
	}
	latin := []byte("caf\xe9 \x93quoted\x94 \x80")
	resp, err := serve("text/html; charset=iso-8859-1", latin)
	// As on the web, the iso-8859-1 label means windows-1252.
	if err != nil || resp.Body != "café “quoted” €" {
		t.Errorf("latin1: %q %v", resp.Body, err)
	}
	resp, err = serve("text/html; charset=windows-1252", latin)
	if err != nil || resp.Body != "café “quoted” €" {
		t.Errorf("cp1252: %q %v", resp.Body, err)
	}
	resp, err = serve("text/html", []byte("<meta charset=\"windows-1252\"><p>na\xefve"))
	if err != nil || !strings.Contains(resp.Body, "naïve") {
		t.Errorf("meta charset: %q %v", resp.Body, err)
	}
	resp, err = serve("text/html; charset=utf-8", []byte("<p>日本語</p>"))
	if err != nil || resp.Body != "<p>日本語</p>" {
		t.Errorf("utf8: %q %v", resp.Body, err)
	}
	_, err = serve("text/html; charset=shift_jis", []byte("abc"))
	if err == nil || !strings.Contains(err.Error(), "shift_jis") {
		t.Errorf("shift_jis: want an error naming the charset, got %v", err)
	}
	_, err = serve("text/html; charset=utf-16", []byte("a\x00b\x00"))
	if err == nil || !strings.Contains(err.Error(), "utf-16") {
		t.Errorf("utf-16: got %v", err)
	}
}

func TestNon2xxStillReturned(t *testing.T) {
	exemptLoopback(t)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/html")
		w.WriteHeader(404)
		fmt.Fprint(w, "<h1>gone</h1>")
	}))
	defer srv.Close()
	resp, err := Fetch(context.Background(), Request{URL: srv.URL})
	if err != nil || resp.Status != 404 || resp.OK() {
		t.Fatalf("resp=%+v err=%v", resp, err)
	}
}

func TestPostForm(t *testing.T) {
	exemptLoopback(t)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		r.ParseForm()
		w.Header().Set("Content-Type", "text/plain")
		fmt.Fprintf(w, "%s %s", r.Method, r.PostForm.Get("q"))
	}))
	defer srv.Close()
	resp, err := Fetch(context.Background(), Request{URL: srv.URL, Form: map[string][]string{"q": {"a b"}}})
	if err != nil || resp.Body != "POST a b" {
		t.Fatalf("resp=%+v err=%v", resp, err)
	}
}

func TestRunDeadlineBeatsRequestTimeout(t *testing.T) {
	exemptLoopback(t)
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		select {
		case <-r.Context().Done():
		case <-time.After(3 * time.Second):
		}
	}))
	defer srv.Close()
	ctx, cancel := context.WithTimeout(context.Background(), 200*time.Millisecond)
	defer cancel()
	start := time.Now()
	_, err := Fetch(ctx, Request{URL: srv.URL})
	if err == nil || !strings.Contains(err.Error(), "whole run") || time.Since(start) > 2*time.Second {
		t.Errorf("err=%v after %s", err, time.Since(start))
	}
}

func TestPauseStopsWithContext(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	start := time.Now()
	Pause(ctx, 5*time.Second)
	if time.Since(start) > time.Second {
		t.Error("Pause ignored the cancelled context")
	}
}
