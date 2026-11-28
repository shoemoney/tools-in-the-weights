// Package netutil holds the pieces the three tools share: a guarded HTTP
// client, text hygiene, the command-line grammar and an HTML to Markdown
// converter.
package netutil

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"io"
	"mime"
	"net"
	"net/http"
	"net/url"
	"regexp"
	"strings"
	"time"
	"unicode/utf8"
)

// UserAgent is sent on every request.
const UserAgent = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"

// MaxRedirects is the number of redirects a request may follow.
const MaxRedirects = 5

// Timeout is the single deadline for a request, including reading the body.
// MaxBody is the most bytes read from one response. Both are variables so
// tests can shrink them.
var (
	Timeout         = 10 * time.Second
	MaxBody   int64 = 5 << 20
	errRedirs       = errors.New("too many redirects")
)

// MaxHTMLBody caps HTML pages, which cost far more memory to parse than their
// size suggests. RunDeadline is the one deadline for a whole tool run.
var (
	MaxHTMLBody int64 = 2 << 20
	RunDeadline       = 20 * time.Second
)

// resolveOverride lets in-package tests map a name to an address, standing in
// for DNS. It is nil in production.
var resolveOverride func(host string) (string, bool)

type ctxKey int

const sameHostKey ctxKey = 1

// SameHostRedirects returns a context under which redirects may only stay on
// the given host.
func SameHostRedirects(ctx context.Context, host string) context.Context {
	return context.WithValue(ctx, sameHostKey, strings.ToLower(host))
}

// Pause sleeps for d or until ctx ends, whichever is first.
func Pause(ctx context.Context, d time.Duration) {
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-ctx.Done():
	case <-t.C:
	}
}

// Request describes one HTTP call.
type Request struct {
	Method string      // default GET, or POST when Form is set
	URL    string      // must pass ValidateURL
	Header http.Header // optional extra headers
	Form   url.Values  // form-encoded body
	// AllowPrivate exempts this request from the address guard. Only a
	// SearXNG address the user put in the environment uses it.
	AllowPrivate bool
}

// Response is a fully read, size-capped, UTF-8 decoded response.
type Response struct {
	Status      int
	FinalURL    string
	ContentType string // media type only, lower case
	Body        string
	Truncated   bool  // the body was cut at Limit bytes
	Limit       int64 // the byte cap that applied
	Header      http.Header
}

// OK reports a 2xx status.
func (r *Response) OK() bool { return r.Status >= 200 && r.Status < 300 }

var clients = [2]*http.Client{newClient(false), newClient(true)}

// DialHook, when set, is told the address of every socket the package is
// about to open. Tests use it to prove which hosts are contacted.
var DialHook func(network, addr string)

func newClient(allowPrivate bool) *http.Client {
	d := &net.Dialer{Timeout: Timeout, Control: controlFunc(allowPrivate)}
	tr := &http.Transport{
		Proxy: nil,
		DialContext: func(ctx context.Context, network, addr string) (net.Conn, error) {
			if resolveOverride != nil {
				if host, port, err := net.SplitHostPort(addr); err == nil {
					if ip, ok := resolveOverride(host); ok {
						addr = net.JoinHostPort(ip, port)
					}
				}
			}
			if DialHook != nil {
				DialHook(network, addr)
			}
			return d.DialContext(ctx, network, addr)
		},
		ForceAttemptHTTP2:      true,
		TLSHandshakeTimeout:    10 * time.Second,
		DisableKeepAlives:      true,
		MaxResponseHeaderBytes: 64 << 10,
	}
	return &http.Client{Transport: tr, CheckRedirect: redirectCheck(allowPrivate)}
}

// redirectCheck limits the hops, keeps a same-host request on its host and
// runs every hop through the address guard.
func redirectCheck(allowPrivate bool) func(req *http.Request, via []*http.Request) error {
	return func(req *http.Request, via []*http.Request) error {
		if len(via) > MaxRedirects {
			return errRedirs
		}
		if h, ok := req.Context().Value(sameHostKey).(string); ok && strings.ToLower(req.URL.Host) != h {
			return fmt.Errorf("redirect to a different host (%s) refused", req.URL.Hostname())
		}
		_, err := ValidateURL(req.URL.String(), allowPrivate)
		return err
	}
}

// httpClient is the one place that picks the client for a request. With
// LLM_WEB_TOOLS_REPLAY set, every request goes to the replay server and no
// other host is contacted.
func httpClient(allowPrivate bool) (*http.Client, error) {
	if replayEnabled() {
		return replayClient(allowPrivate)
	}
	if allowPrivate {
		return clients[1], nil
	}
	return clients[0], nil
}

// Fetch performs the request under one deadline, validating the URL first,
// following at most MaxRedirects redirects (each re-validated), reading at
// most MaxBody bytes and decoding the body to UTF-8.
func Fetch(ctx context.Context, r Request) (*Response, error) {
	if _, err := ValidateURL(r.URL, r.AllowPrivate); err != nil {
		return nil, err
	}
	parent := ctx
	ctx, cancel := context.WithTimeout(ctx, Timeout)
	defer cancel()

	method := r.Method
	var body io.Reader
	if r.Form != nil {
		if method == "" {
			method = http.MethodPost
		}
		body = strings.NewReader(r.Form.Encode())
	}
	if method == "" {
		method = http.MethodGet
	}
	req, err := http.NewRequestWithContext(ctx, method, r.URL, body)
	if err != nil {
		return nil, fmt.Errorf("invalid URL %q", r.URL)
	}
	req.Header.Set("User-Agent", UserAgent)
	req.Header.Set("Accept", "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.5")
	req.Header.Set("Accept-Language", "en-US,en;q=0.9")
	if r.Form != nil {
		req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	}
	for k, v := range r.Header {
		req.Header[k] = v
	}

	client, err := httpClient(r.AllowPrivate)
	if err != nil {
		return nil, err
	}
	resp, err := client.Do(req)
	if err != nil {
		return nil, netError(parent, ctx, err)
	}
	defer resp.Body.Close()

	ct := resp.Header.Get("Content-Type")
	mt, params, _ := mime.ParseMediaType(ct)
	limit := MaxBody
	if strings.Contains(mt, "html") || mt == "" {
		limit = min(limit, MaxHTMLBody)
	}
	raw, err := io.ReadAll(io.LimitReader(resp.Body, limit+1))
	if err != nil {
		return nil, netError(parent, ctx, err)
	}
	out := &Response{Status: resp.StatusCode, FinalURL: resp.Request.URL.String(), Header: resp.Header, Limit: limit}
	if int64(len(raw)) > limit {
		raw = raw[:limit]
		out.Truncated = true
	}
	if mt == "" && len(raw) > 0 {
		mt = strings.ToLower(strings.TrimSpace(strings.SplitN(http.DetectContentType(raw), ";", 2)[0]))
	}
	out.ContentType = strings.ToLower(mt)
	if !IsTextType(out.ContentType) {
		if out.OK() {
			return nil, fmt.Errorf("unsupported content type %q: only HTML, text, JSON and XML can be read", out.ContentType)
		}
		return out, nil
	}
	text, err := DecodeBody(raw, params["charset"], out.ContentType)
	if err != nil {
		return nil, err
	}
	out.Body = text
	return out, nil
}

func netError(parent, ctx context.Context, err error) error {
	var be *BlockedError
	if errors.As(err, &be) {
		return be
	}
	if errors.Is(err, errRedirs) {
		return fmt.Errorf("stopped after %d redirects", MaxRedirects)
	}
	if errors.Is(parent.Err(), context.DeadlineExceeded) {
		return fmt.Errorf("timed out: the whole run is limited to %s", RunDeadline)
	}
	if errors.Is(ctx.Err(), context.DeadlineExceeded) || errors.Is(err, context.DeadlineExceeded) {
		return fmt.Errorf("timed out after %s", Timeout)
	}
	var ue *url.Error
	if errors.As(err, &ue) {
		err = ue.Err
	}
	return err
}

// IsTextType reports whether a media type is something the tools can read.
func IsTextType(mt string) bool {
	switch {
	case strings.HasPrefix(mt, "text/"):
		return true
	case mt == "application/json", mt == "application/xml", mt == "application/xhtml+xml",
		mt == "application/rss+xml", mt == "application/atom+xml", mt == "application/javascript":
		return true
	case strings.HasSuffix(mt, "+xml"), strings.HasSuffix(mt, "+json"):
		return true
	}
	return false
}

var (
	metaCharset = regexp.MustCompile(`(?i)<meta[^>]+charset\s*=\s*["']?\s*([A-Za-z0-9_.:\-]+)`)
	xmlDecl     = regexp.MustCompile(`(?i)^\s*<\?xml[^>]*encoding\s*=\s*["']([^"']+)["']`)
)

// DecodeBody turns raw bytes into UTF-8. It understands UTF-8 and the
// Latin-1 and Windows-1252 family, using the declared charset (header, XML
// declaration or HTML meta tag). Undeclared bytes that are not valid UTF-8 are
// read as Windows-1252. Any other declared charset is an error.
func DecodeBody(raw []byte, declared, mediaType string) (string, error) {
	raw = bytes.TrimPrefix(raw, []byte{0xEF, 0xBB, 0xBF})
	label := strings.ToLower(strings.TrimSpace(declared))
	if label == "" {
		head := raw
		if len(head) > 2048 {
			head = head[:2048]
		}
		if m := xmlDecl.FindSubmatch(head); m != nil {
			label = strings.ToLower(string(m[1]))
		} else if strings.Contains(mediaType, "html") {
			if m := metaCharset.FindSubmatch(head); m != nil {
				label = strings.ToLower(string(m[1]))
			}
		}
	}
	switch label {
	case "", "utf-8", "utf8", "us-ascii", "ascii":
		if utf8.Valid(raw) {
			return string(raw), nil
		}
		if label == "" {
			return decode1252(raw), nil
		}
		return strings.ToValidUTF8(string(raw), "�"), nil
	case "iso-8859-1", "iso8859-1", "iso_8859-1", "latin1", "latin-1", "l1", "windows-1252", "cp1252", "x-cp1252":
		return decode1252(raw), nil
	}
	return "", fmt.Errorf("unsupported charset %q: only UTF-8, ISO-8859-1 and Windows-1252 are decoded", label)
}

var cp1252 = [32]rune{
	0x20AC, 0x81, 0x201A, 0x0192, 0x201E, 0x2026, 0x2020, 0x2021, 0x02C6, 0x2030, 0x0160, 0x2039, 0x0152, 0x8D, 0x017D, 0x8F,
	0x90, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2013, 0x2014, 0x02DC, 0x2122, 0x0161, 0x203A, 0x0153, 0x9D, 0x017E, 0x0178,
}

func decode1252(b []byte) string {
	var sb strings.Builder
	sb.Grow(len(b) + len(b)/8)
	for _, c := range b {
		switch {
		case c >= 0x80 && c < 0xA0:
			sb.WriteRune(cp1252[c-0x80])
		default:
			sb.WriteRune(rune(c))
		}
	}
	return sb.String()
}
