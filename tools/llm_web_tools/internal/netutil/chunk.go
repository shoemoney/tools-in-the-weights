package netutil

import (
	"fmt"
	"regexp"
	"strings"
	"unicode"
)

// Chunk is one window onto a longer text, cut so that the next window starts
// exactly where this one ends.
type Chunk struct {
	Text      string // the window, with no marker
	Total     int    // characters in the whole text
	Next      int    // offset that continues with no gap and no overlap; -1 when nothing remains
	Remaining int    // characters after the window
}

// CutChunk returns the window of s that starts offset characters in and holds
// at most max characters. A window that does not reach the end of s is cut at
// a paragraph boundary when one falls in the second half of the budget, else
// at a word boundary, and does not end in white space. offset must be below
// the length of s.
func CutChunk(s string, offset, max int) Chunk {
	rs := []rune(s)
	total := len(rs)
	if offset < 0 {
		offset = 0
	}
	if offset >= total {
		return Chunk{Total: total, Next: -1}
	}
	if total-offset <= max {
		return Chunk{Text: string(rs[offset:]), Total: total, Next: -1}
	}
	w := rs[offset : offset+max]
	cut := max
	if !unicode.IsSpace(rs[offset+max]) {
		best := -1
		for i := max - 1; i >= max/2; i-- {
			if w[i] == '\n' && i > 0 && w[i-1] == '\n' {
				best = i - 1
				break
			}
		}
		if best < 0 {
			for i := max - 1; i >= max/2; i-- {
				if unicode.IsSpace(w[i]) {
					best = i
					break
				}
			}
		}
		if best >= 0 {
			cut = best
		}
	}
	end := cut
	for end > 0 && unicode.IsSpace(w[end-1]) {
		end--
	}
	if end == 0 {
		end = max
	}
	next := offset + end
	return Chunk{Text: string(rs[offset:next]), Total: total, Next: next, Remaining: total - next}
}

// ContinueMarker is the last line of a window that does not reach the end of
// the text.
func ContinueMarker(remaining, next int) string {
	return fmt.Sprintf("[...truncated: %d more chars. Continue with --offset %d]", remaining, next)
}

// SplitBlocks splits text into the units a grep matches: paragraphs separated
// by a blank line (a fenced code block stays in one piece), or, when lines is
// true, the non-empty lines.
func SplitBlocks(text string, lines bool) []string {
	if lines {
		var out []string
		for _, l := range strings.Split(text, "\n") {
			if strings.TrimSpace(l) != "" {
				out = append(out, l)
			}
		}
		return out
	}
	var out, cur []string
	fence := false
	flush := func() {
		if len(cur) > 0 {
			out = append(out, strings.Join(cur, "\n"))
			cur = nil
		}
	}
	for _, l := range strings.Split(text, "\n") {
		if strings.HasPrefix(strings.TrimSpace(l), "```") {
			fence = !fence
		}
		if l == "" && !fence {
			flush()
			continue
		}
		cur = append(cur, l)
	}
	flush()
	return out
}

// GrepPattern compiles a user pattern. It is Go RE2 syntax, so matching time
// is linear in the text.
func GrepPattern(p string, caseSensitive bool) (*regexp.Regexp, error) {
	if !caseSensitive {
		p = "(?i)" + p
	}
	return regexp.Compile(p)
}

// GrepBlocks keeps the blocks that match re, each with ctx neighbouring blocks
// on both sides. Groups that touch or overlap are merged; the others are
// separated by a line "--". It returns the text and the number of blocks that
// matched.
func GrepBlocks(blocks []string, re *regexp.Regexp, ctx int, joiner string) (string, int) {
	hit := make([]bool, len(blocks))
	matches := 0
	for i, b := range blocks {
		if re.MatchString(b) {
			hit[i] = true
			matches++
		}
	}
	if matches == 0 {
		return "", 0
	}
	var groups []string
	start, end := -1, -1
	emit := func() {
		if start >= 0 {
			groups = append(groups, strings.Join(blocks[start:end+1], joiner))
		}
	}
	for i := range blocks {
		if !hit[i] {
			continue
		}
		lo, hi := max(0, i-ctx), min(len(blocks)-1, i+ctx)
		if start >= 0 && lo <= end+1 {
			end = max(end, hi)
			continue
		}
		emit()
		start, end = lo, hi
	}
	emit()
	return strings.Join(groups, joiner+"--"+joiner), matches
}
