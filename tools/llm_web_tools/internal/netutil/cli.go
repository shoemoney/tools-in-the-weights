package netutil

import (
	"fmt"
	"io"
	"strconv"
	"strings"
)

// Exit codes shared by the three tools.
const (
	ExitOK      = 0 // success
	ExitFailed  = 1 // the request failed: network, blocked, nothing readable
	ExitUsage   = 2 // the call was malformed
	ExitNoMatch = 3 // a search worked and found nothing
)

// Kind is the type of a flag's value.
type Kind int

// Flag value kinds.
const (
	Bool Kind = iota
	Int
	String
)

// Flag is one option. Name has no dashes; -name and --name both work.
type Flag struct {
	Name     string
	Kind     Kind
	B        *bool
	I        *int
	S        *string
	Min, Max int    // bounds for Int
	Default  string // used when a corrected command needs a value
	Set      bool
}

// Tool describes a command's grammar so all three tools parse alike: flags may
// sit before or after the positionals, and every mistake is reported the same
// way.
type Tool struct {
	Name       string
	Usage      string   // one line, e.g. "web_search [-n N] [--urls-only|--json] <query...>"
	Example    string   // a complete working command
	ExamplePos []string // positional words used in a corrected command when none were given
	MaxPos     int      // most positionals the command takes; 0 means any number
	Expect     string   // how to describe MaxPos in an error, e.g. "one URL"
	Flags      []*Flag
	Exclusive  []string          // bool flags that cannot be combined
	Help       string            // full text for -h
	PosOK      func(string) bool // when set, a corrected command keeps a positional only if this accepts it

	args []string
}

// UsageError is a malformed call (exit 2).
type UsageError struct {
	Msg   string
	Try   string   // an explicit corrected command; empty means build one from the call
	Drop  []string // flag names left out of the corrected command
	Limit int      // keep at most this many positionals in the corrected command
	Pos   []string // use these positionals in the corrected command
}

// Report prints the error, usage and a corrected command to w.
func (t *Tool) Report(w io.Writer, e *UsageError) int {
	fmt.Fprintf(w, "Error: %s. Usage: %s\n", e.Msg, t.Usage)
	try := e.Try
	if try == "" {
		try = t.Corrected(e.Drop, e.Limit, e.Pos)
	}
	fmt.Fprintf(w, "Try: %s\n", try)
	return ExitUsage
}

var aliases = map[string][]string{
	"limit": {"n", "max-chars"}, "count": {"n"}, "num": {"n"}, "results": {"n"}, "top": {"n"}, "number": {"n"}, "max-results": {"n"},
	"max": {"max-chars", "n"}, "maxchars": {"max-chars"}, "max_chars": {"max-chars"}, "max-length": {"max-chars"}, "max-len": {"max-chars"},
	"chars": {"max-chars"}, "limit-chars": {"max-chars"},
	"url-only": {"urls-only"}, "urls": {"urls-only"}, "only-urls": {"urls-only"}, "urls_only": {"urls-only"},
	"md": {"markdown"}, "searx": {"searxng"}, "searxng-url": {"searxng"}, "link": {"links"}, "keep-links": {"links"},
	"js": {"json"},
	"c":  {"C"}, "context": {"C"}, "after": {"C"}, "before": {"C"}, "neighbours": {"C"}, "neighbors": {"C"},
	"pattern": {"grep"}, "regex": {"grep"}, "find": {"grep"}, "match": {"grep"}, "filter": {"grep"},
	"ignore-case": {"case"}, "case-sensitive": {"case"}, "i": {"case"},
	"start": {"offset"}, "skip": {"offset"}, "from": {"offset"}, "cursor": {"offset"},
	"hour": {"hours"}, "since": {"hours"}, "max-age": {"hours"}, "within": {"hours"}, "age": {"hours"}, "recent": {"hours"},
}

func (t *Tool) find(name string) *Flag {
	for _, f := range t.Flags {
		if f.Name == name {
			return f
		}
	}
	return nil
}

// Flag returns the flag with that name, or nil.
func (t *Tool) Flag(name string) *Flag { return t.find(name) }

func (t *Tool) suggest(name string) *Flag {
	for _, c := range aliases[strings.ToLower(name)] {
		if f := t.find(c); f != nil {
			return f
		}
	}
	best, bd := (*Flag)(nil), 3
	for _, f := range t.Flags {
		if len(f.Name) < 3 || len(name) < 3 {
			continue
		}
		if d := lev(strings.ToLower(name), f.Name); d < bd {
			best, bd = f, d
		}
	}
	return best
}

func lev(a, b string) int {
	prev := make([]int, len(b)+1)
	for j := range prev {
		prev[j] = j
	}
	for i := 1; i <= len(a); i++ {
		cur := make([]int, len(b)+1)
		cur[0] = i
		for j := 1; j <= len(b); j++ {
			cost := 1
			if a[i-1] == b[j-1] {
				cost = 0
			}
			cur[j] = min(prev[j]+1, cur[j-1]+1, prev[j-1]+cost)
		}
		prev = cur
	}
	return prev[len(b)]
}

// Quote quotes a word for a shell command line when it needs it.
func Quote(s string) string {
	if s != "" && strings.IndexFunc(s, func(r rune) bool {
		return !(r >= 'a' && r <= 'z' || r >= 'A' && r <= 'Z' || r >= '0' && r <= '9' || strings.ContainsRune("_./:@%+=,-?&", r))
	}) < 0 {
		return s
	}
	return "'" + strings.ReplaceAll(s, "'", `'\''`) + "'"
}

// Display is how the flag is typed: -n, --json.
func (f *Flag) Display() string {
	if len(f.Name) == 1 {
		return "-" + f.Name
	}
	return "--" + f.Name
}

func isFlagArg(a string) bool {
	return a != "-" && strings.HasPrefix(a, "-") && !isNegativeNumber(a)
}

func isNumeric(s string) bool {
	_, err := strconv.ParseFloat(s, 64)
	return err == nil
}

// Corrected builds a command that runs: the caller's own words and valid
// flags, bad values replaced by the flag's default, unknown flags mapped to
// the nearest real one or dropped, and names in drop left out.
func (t *Tool) Corrected(drop []string, limit int, usePos []string) string {
	args := t.args
	dropped := map[string]bool{}
	for _, d := range drop {
		dropped[d] = true
	}
	var flags, pos []string
	seen := map[string]bool{}
	exclusiveOn := false
	for i := 0; i < len(args); i++ {
		a := args[i]
		if a == "--" {
			pos = append(pos, args[i+1:]...)
			break
		}
		if !isFlagArg(a) {
			pos = append(pos, a)
			continue
		}
		name := strings.TrimPrefix(strings.TrimPrefix(a, "-"), "-")
		val, hasVal := "", false
		if k := strings.IndexByte(name, '='); k >= 0 {
			name, val, hasVal = name[:k], name[k+1:], true
		}
		if name == "h" || name == "help" {
			continue
		}
		f := t.find(name)
		if f == nil {
			f = t.suggest(name)
			if f == nil {
				if !hasVal && i+1 < len(args) && isNumeric(args[i+1]) {
					i++
				}
				continue
			}
		}
		next := func(numeric bool) {
			if hasVal || i+1 >= len(args) || isFlagArg(args[i+1]) {
				return
			}
			if numeric && !isNumeric(args[i+1]) {
				return
			}
			i++
			val, hasVal = args[i], true
		}
		switch f.Kind {
		case Bool:
			on := true
			if hasVal {
				if b, err := strconv.ParseBool(val); err == nil {
					on = b
				}
			}
			isEx := false
			for _, n := range t.Exclusive {
				if n == f.Name {
					isEx = true
				}
			}
			if !on || dropped[f.Name] || seen[f.Name] || (isEx && exclusiveOn) {
				continue
			}
			if isEx {
				exclusiveOn = true
			}
			seen[f.Name] = true
			flags = append(flags, f.Display())
		case Int:
			next(false)
			if dropped[f.Name] || seen[f.Name] {
				continue
			}
			n, err := strconv.Atoi(val)
			if !hasVal || err != nil || n < f.Min || n > f.Max {
				if f.Default == "" {
					continue // no default to suggest: leave the flag out
				}
				val = f.Default
			}
			seen[f.Name] = true
			flags = append(flags, f.Display()+" "+val)
		default:
			next(false)
			if dropped[f.Name] || seen[f.Name] || val == "" {
				continue
			}
			seen[f.Name] = true
			flags = append(flags, f.Display()+" "+Quote(val))
		}
	}
	max := t.MaxPos
	if limit > 0 {
		max = limit
	}
	if max > 0 && len(pos) > max {
		pos = pos[:max]
		if t.PosOK != nil && !t.PosOK(pos[0]) {
			pos = nil
		}
	}
	if usePos != nil {
		pos = usePos
	}
	if len(pos) == 0 {
		pos = t.ExamplePos
	}
	parts := append([]string{t.Name}, flags...)
	for _, p := range pos {
		parts = append(parts, Quote(p))
	}
	return strings.Join(parts, " ")
}

// Parse splits args into positionals and flags, accepting flags anywhere.
// help is true for -h, --help or -help.
func (t *Tool) Parse(args []string) (pos []string, help bool, uerr *UsageError) {
	t.args = args
	for _, f := range t.Flags {
		f.Set = false
	}
	for i := 0; i < len(args); i++ {
		a := args[i]
		if a == "--" {
			pos = append(pos, args[i+1:]...)
			break
		}
		if !isFlagArg(a) {
			pos = append(pos, a)
			continue
		}
		name := strings.TrimPrefix(strings.TrimPrefix(a, "-"), "-")
		val, hasVal := "", false
		if k := strings.IndexByte(name, '='); k >= 0 {
			name, val, hasVal = name[:k], name[k+1:], true
		}
		if name == "h" || name == "help" {
			return nil, true, nil
		}
		f := t.find(name)
		if f == nil {
			msg := fmt.Sprintf("unknown flag %s", a)
			if k := strings.IndexByte(a, '='); k > 0 {
				msg = fmt.Sprintf("unknown flag %s", a[:k])
			}
			if sug := t.suggest(name); sug != nil {
				msg += fmt.Sprintf(" (did you mean %s?)", sug.Display())
			}
			return nil, false, &UsageError{Msg: msg}
		}
		switch f.Kind {
		case Bool:
			v := true
			if hasVal {
				b, err := strconv.ParseBool(val)
				if err != nil {
					return nil, false, &UsageError{Msg: fmt.Sprintf("invalid value %q for %s (use true or false)", val, f.Display())}
				}
				v = b
			}
			*f.B = v
		default:
			if !hasVal {
				if i+1 >= len(args) {
					return nil, false, &UsageError{Msg: fmt.Sprintf("flag %s needs a value", f.Display())}
				}
				i++
				val = args[i]
			}
			if f.Kind == Int {
				n, err := strconv.Atoi(val)
				if err != nil || n < f.Min || n > f.Max {
					return nil, false, &UsageError{
						Msg: fmt.Sprintf("invalid value %q for %s (expected a whole number from %d to %d)", val, f.Display(), f.Min, f.Max),
					}
				}
				*f.I = n
			} else {
				*f.S = val
			}
		}
		f.Set = true
	}
	var on []*Flag
	for _, n := range t.Exclusive {
		if f := t.find(n); f != nil && f.Set && *f.B {
			on = append(on, f)
		}
	}
	if len(on) > 1 {
		names := make([]string, len(on))
		for i, f := range on {
			names[i] = f.Display()
		}
		return nil, false, &UsageError{Msg: strings.Join(names, ", ") + " cannot be combined"}
	}
	if t.MaxPos > 0 && len(pos) > t.MaxPos {
		return nil, false, &UsageError{Msg: fmt.Sprintf("expected %s, got %d", t.Expect, len(pos))}
	}
	return pos, false, nil
}

func isNegativeNumber(s string) bool {
	if len(s) < 2 || s[0] != '-' {
		return false
	}
	_, err := strconv.ParseFloat(s, 64)
	return err == nil
}
