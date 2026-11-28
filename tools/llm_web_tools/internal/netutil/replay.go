package netutil

import (
	"context"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"strings"
	"time"
)

// ReplayEnv names the environment variable that sends every request to a
// replay server instead of its own host, e.g. http://127.0.0.1:8099. The
// server gets GET /fetch?url=<original>&method=<GET|POST>[&body=<form body>]
// and its answer is treated as the answer of the original URL.
const ReplayEnv = "LLM_WEB_TOOLS_REPLAY"

func replayEnabled() bool { return strings.TrimSpace(os.Getenv(ReplayEnv)) != "" }

func replayBase() (*url.URL, error) {
	raw := strings.TrimSpace(os.Getenv(ReplayEnv))
	u, err := url.Parse(raw)
	if err != nil || u.Scheme != "http" || u.Host == "" {
		return nil, fmt.Errorf("%s must look like http://127.0.0.1:PORT", ReplayEnv)
	}
	return u, nil
}

func replayClient(allowPrivate bool) (*http.Client, error) {
	base, err := replayBase()
	if err != nil {
		return nil, err
	}
	d := &net.Dialer{Timeout: Timeout}
	inner := &http.Transport{
		Proxy: nil,
		DialContext: func(ctx context.Context, network, addr string) (net.Conn, error) {
			if DialHook != nil {
				DialHook(network, addr)
			}
			return d.DialContext(ctx, network, addr)
		},
		DisableKeepAlives:      true,
		MaxResponseHeaderBytes: 64 << 10,
	}
	return &http.Client{
		Transport:     &replayTransport{base: base, inner: inner},
		CheckRedirect: redirectCheck(allowPrivate),
	}, nil
}

// replayTransport turns a request for an original URL into a GET to the
// replay server and hands back that answer as the original's.
type replayTransport struct {
	base  *url.URL
	inner *http.Transport
}

func (t *replayTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	q := url.Values{"url": {req.URL.String()}, "method": {req.Method}}
	if req.Body != nil && req.Body != http.NoBody {
		b, err := io.ReadAll(io.LimitReader(req.Body, 1<<20))
		req.Body.Close()
		if err != nil {
			return nil, err
		}
		q.Set("body", string(b))
	}
	target := url.URL{Scheme: t.base.Scheme, Host: t.base.Host, Path: "/fetch", RawQuery: q.Encode()}
	rr, err := http.NewRequestWithContext(req.Context(), http.MethodGet, target.String(), nil)
	if err != nil {
		return nil, err
	}
	resp, err := t.inner.RoundTrip(rr)
	if err != nil {
		return nil, err
	}
	resp.Request = req
	return resp, nil
}

// Now is the time used for ages and age filters: LLM_WEB_TOOLS_NOW (RFC 3339)
// when it is set and valid, else the clock.
func Now() time.Time {
	if t, err := NowFromEnv(); err == nil && !t.IsZero() {
		return t
	}
	return time.Now()
}

// NowEnv names the variable that fixes the clock for ages and filters.
const NowEnv = "LLM_WEB_TOOLS_NOW"

// NowFromEnv parses LLM_WEB_TOOLS_NOW. The zero time and a nil error mean it
// is not set.
func NowFromEnv() (time.Time, error) {
	v := strings.TrimSpace(os.Getenv(NowEnv))
	if v == "" {
		return time.Time{}, nil
	}
	t, err := time.Parse(time.RFC3339, v)
	if err != nil {
		return time.Time{}, fmt.Errorf("%s must be an RFC 3339 time such as 2026-11-26T12:00:00Z", NowEnv)
	}
	return t, nil
}
