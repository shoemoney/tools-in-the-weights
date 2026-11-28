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
		{"--max-chars", "49", "https://a.example/p"}, {"https://a.example/p", "--max-chars", "x"}, {"--max-chars"},
		{"--offset", "-1", "https://a.example/p"}, {"--offset", "lots", "https://a.example/p"},
		{"--grep", "x", "-C", "21", "https://a.example/p"}, {"--grep"},
		{"--grep", "a(b", "https://a.example/p"}, {"--grep", "", "https://a.example/p"},
		{"a", "b"}, {"https://a.example/p", "https://b.example/q"},
		{"ftp://files.example/f"}, {"https://user:pw@a.example/"},
		{"--limit", "300", "https://a.example/p"}, {"--wat", "https://a.example/p"}, {"--start", "10", "https://a.example/p"},
		{"-c", "2", "--grep", "x", "https://a.example/p", "--extra"},
	} {
		code, out, errOut := runCLI("", false, args...)
		lines := strings.Split(strings.TrimRight(errOut, "\n"), "\n")
		if code != 2 || out != "" || len(lines) != 2 ||
			!strings.HasPrefix(lines[0], "Error: ") || !strings.Contains(lines[0], ". Usage: readit ") ||
			!strings.HasPrefix(lines[1], "Try: readit") {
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
	u := "https://a.example/p"
	for _, a := range [][]string{{"--max-chars", "50", u}, {u, "--max-chars", "50"}, {"--offset", "0", u}, {u, "-C", "20", "--grep", "x"}, {"-C", "0", "--grep", "x", u}} {
		if !parses(a) {
			t.Errorf("%q must be accepted", a)
		}
	}
	for _, a := range [][]string{{"--max-chars", "49", u}, {"--offset", "-1", u}, {"-C", "21", u}, {"-C", "-1", u}} {
		if parses(a) {
			t.Errorf("%q must be refused", a)
		}
	}
}

func TestFlagsBeforeOrAfterTheURL(t *testing.T) {
	art := fixture(t, "article.html")
	clitest.NewReplay(t, func(c clitest.Call) clitest.Reply {
		return clitest.Reply{Header: map[string]string{"Content-Type": "text/html"}, Body: string(art)}
	})
	u := "https://news.example/a"
	c1, a, _ := runCLI("", false, "--max-chars", "300", "--offset", "10", "--grep", "lantern", u)
	c2, b, _ := runCLI("", false, u, "--grep", "lantern", "--offset", "10", "--max-chars", "300")
	c3, c, _ := runCLI("", false, "--grep=lantern", u, "--max-chars=300", "--offset=10")
	if c1 != 0 || c2 != 0 || c3 != 0 || a != b || a != c || a == "" {
		t.Errorf("%d %d %d\n%s\n%s\n%s", c1, c2, c3, a, b, c)
	}
}

func TestJSONFailurePrintsNothingOnStdout(t *testing.T) {
	clitest.NewReplay(t, func(c clitest.Call) clitest.Reply { return clitest.Reply{Status: 503, Body: "down"} })
	for _, args := range [][]string{
		{"--json", "https://a.example/p"},
		{"--json", "--grep", "x", "https://a.example/p"},
		{"--json", "http://127.0.0.1/"},
		{"--json", "--offset", "5", "https://a.example/p"},
	} {
		code, out, errOut := runCLI("", false, args...)
		if code != 1 || out != "" || !strings.HasPrefix(errOut, "Error: ") {
			t.Errorf("%q: code=%d out=%q err=%q", args, code, out, errOut)
		}
	}
}
