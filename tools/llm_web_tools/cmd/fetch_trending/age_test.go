package main

import (
	"strings"
	"testing"
	"time"

	"llm_web_tools/internal/netutil"
)

func TestFormatAge(t *testing.T) {
	base := time.Date(2026, 11, 26, 12, 0, 0, 0, time.UTC)
	old := now
	now = func() time.Time { return base }
	defer func() { now = old }()
	for _, c := range []struct {
		ago  time.Duration
		want string
	}{
		{0, "0m"}, {30 * time.Second, "0m"}, {45 * time.Minute, "45m"}, {59*time.Minute + 59*time.Second, "59m"},
		{time.Hour, "1h"}, {3*time.Hour + 40*time.Minute, "3h"}, {23*time.Hour + 59*time.Minute, "23h"},
		{24 * time.Hour, "1d"}, {49 * time.Hour, "2d"}, {-5 * time.Minute, "0m"},
	} {
		if got := formatAge(base.Add(-c.ago).Format(time.RFC3339)); got != c.want {
			t.Errorf("%v ago: got %q want %q", c.ago, got, c.want)
		}
	}
	if formatAge("") != "" || formatAge("yesterday") != "" {
		t.Error("an item without a usable date has no age")
	}
}

func TestAgeInEveryMode(t *testing.T) {
	newFake(t)
	_, out, _ := runCLI("-n", "4", "quillon")
	for _, want := range []string{
		"1. Ferry service resumes on the Quillon river (Quillon Ledger, 1d) - https://quillon-ledger.example/2026/ferry-resumes?id=7",
		"Lantern festival announced (Brindlemoor Gazette) - https://gazette.example/lanterns",
	} {
		if !strings.Contains(out, want) {
			t.Errorf("missing %q in\n%s", want, out)
		}
	}
	_, md, _ := runCLI("-n", "4", "--markdown", "quillon")
	if !strings.Contains(md, "1. [Ferry service resumes on the Quillon river](https://quillon-ledger.example/2026/ferry-resumes?id=7) — Quillon Ledger, 1d\n") ||
		!strings.Contains(md, "— Brindlemoor Gazette\n") {
		t.Errorf("markdown:\n%s", md)
	}
	_, js, _ := runCLI("-n", "4", "--json", "quillon")
	if strings.Contains(js, `"age"`) || !strings.Contains(js, `"published":"2026-11-26T03:00:00Z"`) {
		t.Errorf("json must keep published and add nothing: %s", js)
	}
	_, urls, _ := runCLI("-n", "4", "--urls-only", "quillon")
	if strings.Contains(urls, " ") || !strings.HasPrefix(urls, "https://quillon-ledger.example/") {
		t.Errorf("urls-only changed:\n%s", urls)
	}
}

func TestHoursFilterAndNowEnv(t *testing.T) {
	newFake(t)
	now = netutil.Now
	t.Setenv(netutil.NowEnv, "2026-11-26T05:00:00Z")
	code, out, _ := runCLI("-n", "5", "--hours", "3", "quillon")
	if code != 0 {
		t.Fatalf("code %d", code)
	}
	if !strings.Contains(out, "Ferry service resumes on the Quillon river (Quillon Ledger, 2h)") ||
		!strings.Contains(out, "Syndicated copy on a portal (Quillon Ledger on MSN, 3h)") {
		t.Errorf("recent items missing:\n%s", out)
	}
	for _, gone := range []string{"Lantern festival", "Months-old", "No source tag"} {
		if strings.Contains(out, gone) {
			t.Errorf("%q should be dropped (undated or old) when --hours is given:\n%s", gone, out)
		}
	}
	code, out, errOut := runCLI("--hours", "1", "quillon")
	if code != 3 || out != "no results\n" || !strings.Contains(errOut, "no items from the last hour") {
		t.Errorf("code=%d out=%q err=%q", code, out, errOut)
	}
	code, out, _ = runCLI("--hours", "1", "--json", "quillon")
	if code != 3 || out != "[]\n" {
		t.Errorf("json nothing found: code=%d out=%q", code, out)
	}
	// Without --hours the 7 day window and undated items stay.
	_, out, _ = runCLI("-n", "5", "quillon")
	if !strings.Contains(out, "Lantern festival") || strings.Contains(out, "Months-old") {
		t.Errorf("default window changed:\n%s", out)
	}
}

func TestBadNowEnv(t *testing.T) {
	t.Setenv(netutil.NowEnv, "last tuesday")
	code, out, errOut := runCLI("-n", "2", "space")
	if code != 2 || out != "" || !strings.Contains(errOut, "LLM_WEB_TOOLS_NOW must be an RFC 3339 time") ||
		!strings.Contains(errOut, "\nTry: env -u LLM_WEB_TOOLS_NOW fetch_trending -n 2 space\n") {
		t.Errorf("code=%d out=%q err=%q", code, out, errOut)
	}
}
