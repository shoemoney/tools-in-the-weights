package netutil

import (
	"bytes"
	"strings"
	"testing"
)

func testTool() (*Tool, *struct {
	n    int
	json bool
	md   bool
	s    string
}) {
	v := &struct {
		n    int
		json bool
		md   bool
		s    string
	}{n: 5}
	return &Tool{
		Name:    "demo",
		Usage:   "demo [-n N] [--json | --markdown] <query...>",
		Example: "demo -n 5 rust async",
		Flags: []*Flag{
			{Name: "n", Kind: Int, I: &v.n, Min: 1, Max: 50, Default: "5"},
			{Name: "json", Kind: Bool, B: &v.json},
			{Name: "markdown", Kind: Bool, B: &v.md},
			{Name: "searxng", Kind: String, S: &v.s, Default: "http://localhost:8888"},
		},
		Exclusive: []string{"json", "markdown"},
	}, v
}

func TestFlagsAnywhere(t *testing.T) {
	for _, args := range [][]string{
		{"-n", "3", "rust", "async", "--json"},
		{"rust", "async", "--json", "--n", "3"},
		{"rust", "--n=3", "async", "-json"},
		{"--json", "rust", "-n", "3", "async"},
	} {
		tool, v := testTool()
		pos, help, err := tool.Parse(args)
		if err != nil || help {
			t.Fatalf("%v: err=%v help=%v", args, err, help)
		}
		if strings.Join(pos, " ") != "rust async" || v.n != 3 || !v.json {
			t.Errorf("%v: pos=%v n=%d json=%v", args, pos, v.n, v.json)
		}
	}
}

func TestDoubleDashAndDash(t *testing.T) {
	tool, v := testTool()
	pos, _, err := tool.Parse([]string{"-n", "2", "--", "--json", "-x"})
	if err != nil || len(pos) != 2 || pos[0] != "--json" || v.json {
		t.Errorf("pos=%v err=%v json=%v", pos, err, v.json)
	}
	tool, _ = testTool()
	pos, _, _ = tool.Parse([]string{"-"})
	if len(pos) != 1 || pos[0] != "-" {
		t.Errorf("dash should be positional: %v", pos)
	}
}

func TestHelp(t *testing.T) {
	for _, a := range []string{"-h", "--help", "-help"} {
		tool, _ := testTool()
		if _, help, err := tool.Parse([]string{"x", a}); !help || err != nil {
			t.Errorf("%s: help=%v err=%v", a, help, err)
		}
	}
}

// ShellSplit splits a command line the way a POSIX shell would for the simple
// quoting Quote produces.
func shellSplit(line string) []string {
	var out []string
	var cur strings.Builder
	in, has := false, false
	for i := 0; i < len(line); i++ {
		c := line[i]
		switch {
		case in && c == '\'':
			in = false
		case in:
			cur.WriteByte(c)
		case c == '\'':
			in, has = true, true
		case c == '\\' && i+1 < len(line):
			i++
			cur.WriteByte(line[i])
		case c == ' ':
			if has || cur.Len() > 0 {
				out = append(out, cur.String())
				cur.Reset()
				has = false
			}
		default:
			cur.WriteByte(c)
		}
	}
	if has || cur.Len() > 0 {
		out = append(out, cur.String())
	}
	return out
}

func tryFor(t *testing.T, args []string) (msg, try string) {
	t.Helper()
	tool, _ := testTool()
	_, _, err := tool.Parse(args)
	if err == nil {
		t.Fatalf("%v: expected an error", args)
	}
	var buf bytes.Buffer
	tool.Report(&buf, err)
	lines := strings.Split(strings.TrimSpace(buf.String()), "\n")
	if len(lines) != 2 || !strings.HasPrefix(lines[0], "Error: ") || !strings.HasPrefix(lines[1], "Try: ") {
		t.Fatalf("%v: report shape wrong: %q", args, buf.String())
	}
	return lines[0], strings.TrimPrefix(lines[1], "Try: ")
}

func TestUsageErrorsAndCorrectedCommands(t *testing.T) {
	cases := []struct {
		args []string
		msg  string
		try  string
	}{
		{[]string{"rust", "--limit", "3"}, "unknown flag --limit (did you mean -n?)", "demo -n 3 rust"},
		{[]string{"--count", "3", "--json", "space"}, "unknown flag --count", "demo -n 3 --json space"},
		{[]string{"rust", "--bogus"}, "unknown flag --bogus", "demo rust"},
		{[]string{"rust", "--bogus", "7", "--json"}, "unknown flag --bogus", "demo --json rust"},
		{[]string{"-n", "abc", "rust"}, `invalid value "abc" for -n`, "demo -n 5 rust"},
		{[]string{"-n", "0", "--json", "rust"}, `invalid value "0" for -n`, "demo -n 5 --json rust"},
		{[]string{"-n", "99", "rust"}, `invalid value "99"`, "demo -n 5 rust"},
		{[]string{"rust", "-n"}, "flag -n needs a value", "demo -n 5 rust"},
		{[]string{"rust", "--json", "--markdown"}, "--json, --markdown cannot be combined", "demo --json rust"},
		{[]string{"--serch", "x"}, "unknown flag --serch", "demo x"},
		{[]string{"--searxng", "ftp://x", "-n", "2", "rust"}, "", ""},
	}
	for _, c := range cases[:len(cases)-1] {
		msg, try := tryFor(t, c.args)
		if !strings.Contains(msg, c.msg) {
			t.Errorf("%v: msg %q lacks %q", c.args, msg, c.msg)
		}
		if try != c.try {
			t.Errorf("%v: try %q, want %q", c.args, try, c.try)
		}
		// every corrected command must itself parse cleanly
		tool, _ := testTool()
		if _, _, err := tool.Parse(shellSplit(try)[1:]); err != nil {
			t.Errorf("%v: try %q does not parse: %s", c.args, try, err.Msg)
		}
	}
}

func TestMaxPosAndDrop(t *testing.T) {
	tool, _ := testTool()
	tool.MaxPos, tool.Expect = 1, "one word"
	_, _, err := tool.Parse([]string{"a", "b", "--json"})
	if err == nil || err.Msg != "expected one word, got 2" {
		t.Fatalf("%v", err)
	}
	if got := tool.Corrected(nil, 0, nil); got != "demo --json a" {
		t.Errorf("got %q", got)
	}
	tool, _ = testTool()
	tool.Parse([]string{"--searxng", "ftp://x", "-n", "2", "rust"})
	if got := tool.Corrected([]string{"searxng"}, 0, nil); got != "demo -n 2 rust" {
		t.Errorf("drop: %q", got)
	}
}

func TestReportFormat(t *testing.T) {
	tool, _ := testTool()
	tool.ExamplePos = []string{"rust", "async"}
	tool.Parse([]string{"--json"})
	var buf bytes.Buffer
	code := tool.Report(&buf, &UsageError{Msg: "missing query"})
	want := "Error: missing query. Usage: demo [-n N] [--json | --markdown] <query...>\nTry: demo --json rust async\n"
	if code != ExitUsage || buf.String() != want {
		t.Errorf("code=%d out=%q", code, buf.String())
	}
}

func TestQuote(t *testing.T) {
	if Quote("rust") != "rust" || Quote("electric trucks") != "'electric trucks'" || Quote("it's") != `'it'\''s'` {
		t.Error("quoting wrong")
	}
}
