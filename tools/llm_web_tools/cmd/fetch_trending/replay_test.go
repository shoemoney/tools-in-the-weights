package main

import (
	"net/url"
	"strings"
	"testing"

	"llm_web_tools/internal/clitest"
	"llm_web_tools/internal/netutil"
)

func TestReplayEndToEnd(t *testing.T) {
	bing := fixture(t, "bing_news.xml")
	rep := clitest.NewReplay(t, func(c clitest.Call) clitest.Reply {
		u, _ := url.Parse(c.URL)
		switch u.Host {
		case "www.reddit.com":
			return clitest.Reply{Status: 403, Body: "blocked"}
		case "www.bing.com":
			return clitest.Reply{Header: map[string]string{"Content-Type": "text/xml; charset=utf-8"}, Body: bing}
		}
		return clitest.Reply{Status: 404}
	})
	t.Setenv(netutil.NowEnv, "2026-11-27T12:00:00Z")
	oldNow := now
	now = netutil.Now
	t.Cleanup(func() { now = oldNow })

	code, out, errOut := runCLI("-n", "2", "space")
	if code != 0 {
		t.Fatalf("code=%d err=%q", code, errOut)
	}
	if !strings.Contains(out, "1. Ferry service resumes on the Quillon river (Quillon Ledger, 1d) - https://quillon-ledger.example/2026/ferry-resumes?id=7") || strings.Contains(out, "127.0.0.1") {
		t.Errorf("output:\n%s", out)
	}
	calls := rep.Calls()
	if len(calls) < 2 || !strings.HasPrefix(calls[0].URL, "https://www.reddit.com/r/space/hot.json") || !strings.HasPrefix(calls[1].URL, "https://www.bing.com/news/search?q=space") {
		t.Errorf("calls: %+v", calls)
	}
	for _, c := range calls {
		if c.Method != "GET" {
			t.Errorf("method %q", c.Method)
		}
	}
	if len(rep.Dials()) == 0 {
		t.Error("the dial hook saw nothing")
	}
}

func TestReplayEveryTopicFailing(t *testing.T) {
	clitest.NewReplay(t, func(c clitest.Call) clitest.Reply { return clitest.Reply{Status: 500, Body: "down"} })
	for _, mode := range []string{"--json", "--markdown", "--urls-only", ""} {
		args := []string{"-n", "1", "space", "trucks"}
		if mode != "" {
			args = append(args, mode)
		}
		code, out, errOut := runCLI(args...)
		if code != 1 || out != "" || !strings.Contains(errOut, "Error fetching 'space'") {
			t.Errorf("%q: code=%d out=%q err=%q", mode, code, out, errOut)
		}
	}
}
