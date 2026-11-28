// Package clitest holds helpers for testing the three tools: a replay server
// that records what it is asked, and a splitter for the Try lines the tools
// print.
package clitest

import (
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"sync"
	"testing"

	"llm_web_tools/internal/netutil"
)

// Call is one request the replay server received for an original URL.
type Call struct {
	URL, Method, Body string
}

// Reply is what the replay server answers for an original URL.
type Reply struct {
	Status int // default 200
	Header map[string]string
	Body   string
}

// Replay is a replay server. Creating it points LLM_WEB_TOOLS_REPLAY at it
// and fails the test if any socket is opened to another address.
type Replay struct {
	URL   string
	mu    sync.Mutex
	calls []Call
	dials []string
}

// NewReplay starts a replay server that answers each call with route.
func NewReplay(t *testing.T, route func(Call) Reply) *Replay {
	t.Helper()
	r := &Replay{}
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, req *http.Request) {
		if req.URL.Path != "/fetch" {
			t.Errorf("replay server asked for %s, not /fetch", req.URL.Path)
		}
		q := req.URL.Query()
		c := Call{URL: q.Get("url"), Method: q.Get("method"), Body: q.Get("body")}
		r.mu.Lock()
		r.calls = append(r.calls, c)
		r.mu.Unlock()
		rep := route(c)
		for k, v := range rep.Header {
			w.Header().Set(k, v)
		}
		if rep.Status == 0 {
			rep.Status = 200
		}
		w.WriteHeader(rep.Status)
		w.Write([]byte(rep.Body))
	}))
	t.Cleanup(srv.Close)
	r.URL = srv.URL
	host := strings.TrimPrefix(srv.URL, "http://")
	prev := netutil.DialHook
	netutil.DialHook = func(network, addr string) {
		r.mu.Lock()
		r.dials = append(r.dials, addr)
		r.mu.Unlock()
		if addr != host {
			t.Errorf("replay mode opened a socket to %s, not %s", addr, host)
		}
	}
	t.Cleanup(func() { netutil.DialHook = prev })
	t.Setenv(netutil.ReplayEnv, srv.URL)
	t.Setenv(netutil.AllowPrivateEnv, "")
	return r
}

// Calls returns the requests received so far.
func (r *Replay) Calls() []Call {
	r.mu.Lock()
	defer r.mu.Unlock()
	return append([]Call(nil), r.calls...)
}

// Dials returns the addresses of the sockets opened so far.
func (r *Replay) Dials() []string {
	r.mu.Lock()
	defer r.mu.Unlock()
	return append([]string(nil), r.dials...)
}

// Form decodes a recorded POST body.
func Form(body string) url.Values {
	v, _ := url.ParseQuery(body)
	return v
}

// SplitCommand splits a command line the way Quote writes it: words separated
// by spaces, with single-quoted words.
func SplitCommand(s string) []string {
	var out []string
	var cur strings.Builder
	in, has := false, false
	for i := 0; i < len(s); i++ {
		c := s[i]
		switch {
		case in && c == '\'' && strings.HasPrefix(s[i:], `'\''`):
			cur.WriteByte('\'')
			i += 3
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
