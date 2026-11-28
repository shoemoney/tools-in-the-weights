package main

import (
	"net/url"
	"strings"
	"testing"

	"llm_web_tools/internal/clitest"
)

func TestReplayDuckDuckGoPost(t *testing.T) {
	ddg := fixture(t, "ddg.html")
	rep := clitest.NewReplay(t, func(c clitest.Call) clitest.Reply {
		if c.URL == "https://html.duckduckgo.com/html/" && c.Method == "POST" {
			return clitest.Reply{Header: map[string]string{"Content-Type": "text/html; charset=utf-8"}, Body: ddg}
		}
		return clitest.Reply{Status: 500}
	})
	t.Setenv("SEARXNG_URL", "")
	code, out, errOut := runCLI("-n", "2", "ferry times & tides")
	if code != 0 || errOut != "" {
		t.Fatalf("code=%d err=%q", code, errOut)
	}
	if !strings.HasPrefix(out, "1. Quillon River Ferries & Timetables - https://quillon-ledger.example/ferries?year=2026&lang=en") || strings.Contains(out, "127.0.0.1") {
		t.Errorf("output:\n%s", out)
	}
	calls := rep.Calls()
	if len(calls) != 1 || calls[0].Method != "POST" || clitest.Form(calls[0].Body).Get("q") != "ferry times & tides" {
		t.Errorf("calls: %+v", calls)
	}
}

func TestReplayFallsBackToBingGet(t *testing.T) {
	bing := fixture(t, "bing_web.xml")
	rep := clitest.NewReplay(t, func(c clitest.Call) clitest.Reply {
		u, _ := url.Parse(c.URL)
		if u.Host == "www.bing.com" && c.Method == "GET" {
			return clitest.Reply{Header: map[string]string{"Content-Type": "text/xml"}, Body: bing}
		}
		return clitest.Reply{Status: 202}
	})
	t.Setenv("SEARXNG_URL", "")
	code, out, errOut := runCLI("--json", "quillon ferry")
	if code != 0 || !strings.Contains(out, "https://ferries.example/quillon/timetable") || !strings.Contains(errOut, "results from bing") {
		t.Fatalf("code=%d out=%q err=%q", code, out, errOut)
	}
	calls := rep.Calls()
	if len(calls) != 2 || calls[0].Method != "POST" || calls[1].Method != "GET" {
		t.Errorf("calls: %+v", calls)
	}
}

func TestReplaySearxngOnAPrivateAddressStillAnswers(t *testing.T) {
	rep := clitest.NewReplay(t, func(c clitest.Call) clitest.Reply {
		if strings.HasPrefix(c.URL, "http://192.168.1.50:8080/search?") {
			return clitest.Reply{Header: map[string]string{"Content-Type": "application/json"}, Body: fixture(t, "searxng.json")}
		}
		return clitest.Reply{Status: 500}
	})
	t.Setenv("SEARXNG_URL", "http://192.168.1.50:8080")
	code, out, _ := runCLI("quillon")
	if code != 0 || strings.Contains(out, "127.0.0.1") || len(rep.Calls()) != 1 {
		t.Errorf("code=%d out=%q calls=%+v", code, out, rep.Calls())
	}
}

func TestReplayAllBackendsFailJSONStdoutEmpty(t *testing.T) {
	clitest.NewReplay(t, func(c clitest.Call) clitest.Reply { return clitest.Reply{Status: 500} })
	t.Setenv("SEARXNG_URL", "")
	code, out, errOut := runCLI("--json", "anything")
	if code != 1 || out != "" || !strings.Contains(errOut, "search failed on every backend") {
		t.Errorf("code=%d out=%q err=%q", code, out, errOut)
	}
}
