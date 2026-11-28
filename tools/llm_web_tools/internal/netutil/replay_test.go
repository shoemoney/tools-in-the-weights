package netutil_test

import (
	"context"
	"net/url"
	"strings"
	"testing"

	"llm_web_tools/internal/clitest"
	"llm_web_tools/internal/netutil"
)

func TestReplayServesTheOriginalURL(t *testing.T) {
	rep := clitest.NewReplay(t, func(c clitest.Call) clitest.Reply {
		switch c.URL {
		case "https://one.example/start?a=1&b=two words":
			return clitest.Reply{Status: 302, Header: map[string]string{"Location": "/mid"}}
		case "https://one.example/mid":
			return clitest.Reply{Status: 301, Header: map[string]string{"Location": "https://two.example/final"}}
		case "https://two.example/final":
			return clitest.Reply{Header: map[string]string{"Content-Type": "text/plain; charset=utf-8"}, Body: "hello from the end"}
		case "https://post.example/form":
			return clitest.Reply{Header: map[string]string{"Content-Type": "application/json"}, Body: `{"ok":true}`}
		}
		return clitest.Reply{Status: 404, Header: map[string]string{"Content-Type": "text/plain"}, Body: "no such page"}
	})

	resp, err := netutil.Fetch(context.Background(), netutil.Request{URL: "https://one.example/start?a=1&b=two words"})
	if err != nil {
		t.Fatal(err)
	}
	if resp.Status != 200 || resp.Body != "hello from the end" || resp.FinalURL != "https://two.example/final" {
		t.Errorf("redirect chain: %+v", resp)
	}
	calls := rep.Calls()
	if len(calls) != 3 || calls[0].Method != "GET" || calls[1].URL != "https://one.example/mid" || calls[2].URL != "https://two.example/final" {
		t.Errorf("each hop must go through /fetch again: %+v", calls)
	}
	if !strings.Contains(calls[0].URL, "two words") {
		t.Errorf("the original URL must arrive decoded: %q", calls[0].URL)
	}

	resp, err = netutil.Fetch(context.Background(), netutil.Request{URL: "https://post.example/form", Form: url.Values{"q": {"a b&c"}, "b": {""}}})
	if err != nil || resp.Body != `{"ok":true}` || resp.FinalURL != "https://post.example/form" {
		t.Fatalf("post: %+v %v", resp, err)
	}
	last := rep.Calls()[3]
	if last.Method != "POST" || clitest.Form(last.Body).Get("q") != "a b&c" {
		t.Errorf("post call: %+v", last)
	}

	resp, err = netutil.Fetch(context.Background(), netutil.Request{URL: "https://gone.example/x"})
	if err != nil || resp.Status != 404 || resp.Body != "no such page" {
		t.Errorf("status and body pass through: %+v %v", resp, err)
	}

	for _, d := range rep.Dials() {
		if d != strings.TrimPrefix(rep.URL, "http://") {
			t.Errorf("socket to %s", d)
		}
	}
	if len(rep.Dials()) == 0 {
		t.Error("the dial hook saw nothing, so it proves nothing")
	}
}

func TestReplayStillGuardsTheOriginalURL(t *testing.T) {
	rep := clitest.NewReplay(t, func(c clitest.Call) clitest.Reply {
		if c.URL == "https://bounce.example/" {
			return clitest.Reply{Status: 302, Header: map[string]string{"Location": "http://10.0.0.5/secret"}}
		}
		return clitest.Reply{Body: "x", Header: map[string]string{"Content-Type": "text/plain"}}
	})
	for _, bad := range []string{
		"http://127.0.0.1:9/", "http://localhost/", "http://[::1]/", "http://192.168.1.2/", "http://2130706433/",
		"ftp://files.example/", "https://user:pw@host.example/", "http://metadata.localhost/",
	} {
		if _, err := netutil.Fetch(context.Background(), netutil.Request{URL: bad}); err == nil {
			t.Errorf("%s must be refused in replay mode", bad)
		}
	}
	if _, err := netutil.Fetch(context.Background(), netutil.Request{URL: "https://bounce.example/"}); err == nil || !strings.Contains(err.Error(), "blocked") {
		t.Errorf("a redirect to a private address must be refused: %v", err)
	}
	for _, c := range rep.Calls() {
		if strings.Contains(c.URL, "10.0.0.5") || !strings.HasPrefix(c.URL, "https://bounce.example") {
			t.Errorf("the replay server was asked for %q", c.URL)
		}
	}
}

func TestReplayVariableMustBeAnHTTPAddress(t *testing.T) {
	t.Setenv(netutil.ReplayEnv, "not a url")
	if _, err := netutil.Fetch(context.Background(), netutil.Request{URL: "https://a.example/"}); err == nil || !strings.Contains(err.Error(), netutil.ReplayEnv) {
		t.Errorf("err = %v", err)
	}
}
