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
		{"-n", "0", "space"}, {"space", "-n", "51"}, {"-n", "many"}, {"-n"},
		{"--hours", "0"}, {"--hours", "169", "space"}, {"--hours", "soon"},
		{"--max-chars", "49", "space"},
		{"--json", "--markdown"}, {"--urls-only", "--json", "space"},
		{"--limit", "3", "space"}, {"--wat"}, {"--since", "5", "space"},
		{"a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m"},
	} {
		code, out, errOut := runCLI(args...)
		lines := strings.Split(strings.TrimRight(errOut, "\n"), "\n")
		if code != 2 || out != "" || len(lines) != 2 ||
			!strings.HasPrefix(lines[0], "Error: ") || !strings.Contains(lines[0], ". Usage: fetch_trending ") ||
			!strings.HasPrefix(lines[1], "Try: fetch_trending") {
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
	for _, n := range []string{"0", "51", "-1"} {
		if parses([]string{"-n", n, "x"}) {
			t.Errorf("-n %s must be refused", n)
		}
	}
	for _, h := range []string{"1", "168"} {
		if !parses([]string{"--hours", h}) {
			t.Errorf("--hours %s must be accepted", h)
		}
	}
	if parses([]string{"--hours", "0"}) || parses([]string{"--hours", "169"}) {
		t.Error("--hours runs from 1 to 168")
	}
	if !parses([]string{"--max-chars", "50"}) || parses([]string{"--max-chars", "49"}) {
		t.Error("--max-chars minimum is 50")
	}
}

func TestFlagsBeforeOrAfterTheWords(t *testing.T) {
	newFake(t)
	c1, a, _ := runCLI("-n", "2", "--markdown", "quillon")
	c2, b, _ := runCLI("quillon", "--markdown", "-n", "2")
	if c1 != 0 || c2 != 0 || a != b || a == "" {
		t.Errorf("%d %d\n%s\n%s", c1, c2, a, b)
	}
}
