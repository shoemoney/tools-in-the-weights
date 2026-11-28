package netutil

import (
	"net/url"
	"strings"
	"testing"
)

func TestCutChunkWalksTheWholeText(t *testing.T) {
	text := strings.Repeat("alpha beta gamma delta\n\nepsilon zeta eta theta iota kappa\n\n", 12) + "é end"
	for _, max := range []int{50, 51, 77, 120, 333} {
		var sb strings.Builder
		off := 0
		for {
			c := CutChunk(text, off, max)
			if c.Total != len([]rune(text)) || len([]rune(c.Text)) > max {
				t.Fatalf("max %d off %d: %+v", max, off, c)
			}
			sb.WriteString(c.Text)
			if c.Next < 0 {
				if c.Remaining != 0 {
					t.Fatalf("remaining %d at the end", c.Remaining)
				}
				break
			}
			if c.Next <= off || c.Remaining != c.Total-c.Next || c.Text != strings.TrimRight(c.Text, " \n") {
				t.Fatalf("max %d off %d: bad window %+v", max, off, c)
			}
			off = c.Next
		}
		if sb.String() != text {
			t.Errorf("max %d: pieces do not rebuild the text", max)
		}
	}
	if c := CutChunk("abc", 3, 50); c.Text != "" || c.Next != -1 {
		t.Errorf("past the end: %+v", c)
	}
}

func TestContinueMarkerText(t *testing.T) {
	if got := ContinueMarker(120, 880); got != "[...truncated: 120 more chars. Continue with --offset 880]" {
		t.Error(got)
	}
}

func TestSplitAndGrepBlocks(t *testing.T) {
	md := "one\n\n```\ncode a\n\ncode b\n```\n\ntwo apple\n\nthree\n\nfour\n\nfive apple\n\nsix"
	blocks := SplitBlocks(md, false)
	if len(blocks) != 7 || blocks[1] != "```\ncode a\n\ncode b\n```" {
		t.Fatalf("blocks: %q", blocks)
	}
	re, _ := GrepPattern("APPLE", false)
	out, n := GrepBlocks(blocks, re, 0, "\n\n")
	if n != 2 || out != "two apple\n\n--\n\nfive apple" {
		t.Errorf("n=%d out=%q", n, out)
	}
	out, _ = GrepBlocks(blocks, re, 1, "\n\n")
	if out != "```\ncode a\n\ncode b\n```\n\ntwo apple\n\nthree\n\nfour\n\nfive apple\n\nsix" {
		t.Errorf("groups that touch must merge: %q", out)
	}
	cs, _ := GrepPattern("APPLE", true)
	if out, n := GrepBlocks(blocks, cs, 1, "\n\n"); n != 0 || out != "" {
		t.Errorf("case-sensitive: %q %d", out, n)
	}
	if got := SplitBlocks("a\n\nb\nc\n", true); len(got) != 3 {
		t.Errorf("lines: %q", got)
	}
}

func TestMetaRefreshTarget(t *testing.T) {
	base, _ := url.Parse("https://site.example/a/b")
	for _, c := range []struct{ src, want string }{
		{`<meta http-equiv="refresh" content="0; url=/next">`, "https://site.example/next"},
		{`<meta http-equiv="Refresh" content="5;URL='https://other.example/x?y=1'">`, "https://other.example/x?y=1"},
		{`<meta content="0;url=rel/page" http-equiv="refresh">`, "https://site.example/a/rel/page"},
		{`<meta http-equiv="refresh" content="30">`, ""},
		{`<meta http-equiv="refresh" content="0; url=javascript:alert(1)">`, ""},
		{`<body><meta http-equiv="refresh" content="0; url=/late">`, ""},
		{`<meta name="viewport" content="width=device-width">`, ""},
	} {
		got, ok := MetaRefreshTarget("<html><head>"+c.src, base)
		if got != c.want || ok != (c.want != "") {
			t.Errorf("%s: got %q %v want %q", c.src, got, ok, c.want)
		}
	}
}
