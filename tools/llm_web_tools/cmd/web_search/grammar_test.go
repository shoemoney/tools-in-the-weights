package main

import (
	"strings"
	"testing"

	"llm_web_tools/internal/clitest"
)

// parses reports whether the tool accepts args as a well-formed call.
func parses(args []string) bool {
	var o options
	_, _, uerr := newTool(&o).Parse(args)
	return uerr == nil
}

func TestMalformedCallsShareOneShape(t *testing.T) {
	clitest.NewReplay(t, func(clitest.Call) clitest.Reply { return clitest.Reply{Status: 500} })
	for _, args := range [][]string{
		{},
		{"-n", "0", "rust"}, {"rust", "-n", "51"}, {"-n", "many", "rust"}, {"-n"},
		{"--max-chars", "49", "rust"}, {"rust", "--max-chars", "x"},
		{"--urls-only", "--json", "rust"},
		{"--limit", "3", "rust"}, {"--wat", "rust"}, {"--max-length", "300", "rust"},
		{"--searxng", "ftp://x.example", "rust"},
	} {
		code, out, errOut := runCLI(args...)
		lines := strings.Split(strings.TrimRight(errOut, "\n"), "\n")
		if code != 2 || out != "" || len(lines) != 2 ||
			!strings.HasPrefix(lines[0], "Error: ") || !strings.Contains(lines[0], ". Usage: web_search ") ||
			!strings.HasPrefix(lines[1], "Try: web_search") {
			t.Errorf("%q: code=%d out=%q err=%q", args, code, out, errOut)
			continue
		}
		try := clitest.SplitCommand(strings.TrimPrefix(lines[1], "Try: "))
		if !parses(try[1:]) {
			t.Errorf("%q: the Try line does not parse: %s", args, lines[1])
		}
	}
}

func TestNumericBounds(t *testing.T) {
	for _, n := range []string{"1", "50"} {
		if !parses([]string{"-n", n, "x"}) || !parses([]string{"x", "-n", n}) {
			t.Errorf("-n %s must be accepted, before or after the words", n)
		}
	}
	for _, n := range []string{"0", "51", "-1", "1.5"} {
		if parses([]string{"-n", n, "x"}) {
			t.Errorf("-n %s must be refused", n)
		}
	}
	if !parses([]string{"--max-chars", "50", "x"}) || parses([]string{"--max-chars", "49", "x"}) {
		t.Error("--max-chars minimum is 50")
	}
}

func TestFlagsBeforeOrAfterTheWords(t *testing.T) {
	ddg := fixture(t, "ddg.html")
	clitest.NewReplay(t, func(c clitest.Call) clitest.Reply {
		return clitest.Reply{Header: map[string]string{"Content-Type": "text/html"}, Body: ddg}
	})
	t.Setenv("SEARXNG_URL", "")
	c1, a, _ := runCLI("-n", "2", "--json", "pickup", "trucks")
	c2, b, _ := runCLI("pickup", "trucks", "--json", "-n", "2")
	c3, c, _ := runCLI("pickup", "--n=2", "trucks", "--json")
	if c1 != 0 || c2 != 0 || c3 != 0 || a != b || a != c || a == "" {
		t.Errorf("%d %d %d\n%s\n%s\n%s", c1, c2, c3, a, b, c)
	}
}
