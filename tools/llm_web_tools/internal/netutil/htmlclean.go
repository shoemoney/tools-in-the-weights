package netutil

import (
	"errors"
	"net/url"
	"regexp"
	"strconv"
	"strings"
	"unicode"

	"golang.org/x/net/html"
	"golang.org/x/net/html/atom"
)

// ReadOptions controls HTML to Markdown conversion.
type ReadOptions struct {
	Links bool     // keep inline links as [text](url)
	Base  *url.URL // used to resolve relative links
}

// dropTags are removed with everything inside them.
var dropTags = map[string]bool{
	"script": true, "style": true, "noscript": true, "svg": true, "nav": true,
	"header": true, "footer": true, "aside": true, "form": true, "iframe": true,
	// Controls and templates carry no reading text.
	"template": true, "dialog": true, "button": true, "select": true,
	"textarea": true, "input": true, "option": true, "canvas": true, "object": true, "embed": true,
}

// noiseTokens are class or id values that mark page furniture. They are matched
// as whole tokens, never as substrings.
var noiseTokens = map[string]bool{
	"cookie": true, "cookies": true, "cookie-banner": true, "cookie-consent": true, "consent": true,
	"sidebar": true, "breadcrumb": true, "breadcrumbs": true, "share": true, "share-buttons": true,
	"social": true, "social-links": true, "newsletter": true, "advert": true, "advertisement": true,
	"ads": true, "comments": true, "comment-list": true, "related-posts": true, "popup": true, "modal": true,
}

var inlineTags = map[string]bool{
	"a": true, "span": true, "strong": true, "b": true, "em": true, "i": true, "u": true, "small": true,
	"sub": true, "sup": true, "mark": true, "abbr": true, "cite": true, "code": true, "kbd": true,
	"samp": true, "var": true, "time": true, "label": true, "br": true, "img": true, "q": true, "s": true,
	"del": true, "ins": true, "font": true, "bdi": true, "bdo": true, "data": true, "wbr": true, "dfn": true,
}

func attr(n *html.Node, key string) string {
	for _, a := range n.Attr {
		if a.Key == key {
			return a.Val
		}
	}
	return ""
}

func hasAttr(n *html.Node, key string) bool {
	for _, a := range n.Attr {
		if a.Key == key {
			return true
		}
	}
	return false
}

func isNoise(n *html.Node) bool {
	switch n.DataAtom {
	case atom.Html, atom.Body, atom.Article, atom.Main:
		return false
	}
	for _, k := range []string{"class", "id"} {
		for _, tok := range strings.Fields(strings.ToLower(attr(n, k))) {
			if noiseTokens[tok] {
				return true
			}
		}
	}
	return false
}

// Limits that make a pathological page fail fast instead of using time and
// memory out of proportion to its size.
const (
	maxMarkup = 250000 // '<' characters in the source
	maxDepth  = 300    // element nesting
	maxVisits = 600000 // nodes visited while converting
)

// ErrTooComplex is returned for pages that exceed the limits above.
var ErrTooComplex = errors.New("the page is too large or too deeply nested to convert (more than a few hundred thousand tags)")

func prune(n *html.Node, depth int) bool {
	if depth > maxDepth {
		return false
	}
	for c := n.FirstChild; c != nil; {
		next := c.NextSibling
		if c.Type == html.ElementNode && (dropTags[c.Data] || hasAttr(c, "hidden") || isNoise(c)) {
			n.RemoveChild(c)
		} else if c.Type == html.CommentNode {
			n.RemoveChild(c)
		} else if !prune(c, depth+1) {
			return false
		}
		c = next
	}
	return true
}

func findFirst(n *html.Node, match func(*html.Node) bool) *html.Node {
	if n.Type == html.ElementNode && match(n) {
		return n
	}
	for c := n.FirstChild; c != nil; c = c.NextSibling {
		if r := findFirst(c, match); r != nil {
			return r
		}
	}
	return nil
}

func nodeText(n *html.Node) string {
	var sb strings.Builder
	var walk func(*html.Node)
	walk = func(x *html.Node) {
		if x.Type == html.TextNode {
			sb.WriteString(x.Data)
			sb.WriteByte(' ')
		}
		for c := x.FirstChild; c != nil; c = c.NextSibling {
			walk(c)
		}
	}
	walk(n)
	return OneLine(sb.String())
}

type stat struct{ text, link, elems int }

func computeStats(n *html.Node, m map[*html.Node]stat, inLink bool) stat {
	var s stat
	switch n.Type {
	case html.TextNode:
		for _, r := range n.Data {
			if !unicode.IsSpace(r) {
				s.text++
			}
		}
		if inLink {
			s.link = s.text
		}
		return s
	case html.ElementNode:
		s.elems = 1
		if n.DataAtom == atom.A {
			inLink = true
		}
	}
	for c := n.FirstChild; c != nil; c = c.NextSibling {
		cs := computeStats(c, m, inLink)
		s.text += cs.text
		s.link += cs.link
		s.elems += cs.elems
	}
	if n.Type == html.ElementNode {
		m[n] = s
	}
	return s
}

// widen returns the common parent of a listing. When the chosen container
// holds under 40% of the page's visible text and other containers of the same
// tag with real text sit elsewhere on the page (a news front page), the
// lowest element that holds all of them is used instead of the one story.
func widen(n, body *html.Node, stats map[*html.Node]stat) *html.Node {
	if n == nil || n == body || n.Parent == nil {
		return n
	}
	if float64(stats[n].text) >= 0.4*float64(stats[body].text) {
		return n
	}
	const minSibling = 40
	var same []*html.Node
	var walk func(*html.Node)
	walk = func(x *html.Node) {
		if x.Type == html.ElementNode && x.DataAtom == n.DataAtom && (x == n || stats[x].text >= minSibling) {
			same = append(same, x)
			return
		}
		for c := x.FirstChild; c != nil; c = c.NextSibling {
			walk(c)
		}
	}
	walk(body)
	if len(same) < 2 {
		return n
	}
	lca := same[0].Parent
	for _, x := range same[1:] {
		for lca != body && !contains(lca, x) {
			lca = lca.Parent
		}
	}
	return lca
}

func contains(anc, n *html.Node) bool {
	for p := n; p != nil; p = p.Parent {
		if p == anc {
			return true
		}
	}
	return false
}

// pickRoot chooses the part of the page to convert: the largest <article>,
// else <main>, else the densest container holding most of the text, else body.
func pickRoot(doc *html.Node) *html.Node {
	body := findFirst(doc, func(n *html.Node) bool { return n.DataAtom == atom.Body })
	if body == nil {
		return doc
	}
	stats := map[*html.Node]stat{}
	computeStats(body, stats, false)

	const minText = 80
	var best *html.Node
	bestText := 0
	var walk func(*html.Node)
	walk = func(n *html.Node) {
		if n.Type == html.ElementNode && n.DataAtom == atom.Article {
			if t := stats[n].text - stats[n].link; t > bestText {
				best, bestText = n, t
			}
		}
		for c := n.FirstChild; c != nil; c = c.NextSibling {
			walk(c)
		}
	}
	walk(body)
	if best != nil && bestText >= minText {
		return widen(best, body, stats)
	}
	if m := findFirst(body, func(n *html.Node) bool {
		return n.DataAtom == atom.Main || attr(n, "role") == "main"
	}); m != nil && stats[m].text-stats[m].link >= minText {
		return widen(m, body, stats)
	}

	bodyText := stats[body].text - stats[body].link
	var cand *html.Node
	candDensity := -1.0
	var scan func(*html.Node)
	scan = func(n *html.Node) {
		if n.Type == html.ElementNode {
			switch n.DataAtom {
			case atom.Div, atom.Section, atom.Td:
				s := stats[n]
				nonlink := s.text - s.link
				if nonlink >= minText && float64(nonlink) >= 0.6*float64(bodyText) {
					d := float64(nonlink) / float64(s.elems+1)
					if d >= candDensity {
						cand, candDensity = n, d
					}
				}
			}
		}
		for c := n.FirstChild; c != nil; c = c.NextSibling {
			scan(c)
		}
	}
	scan(body)
	if cand != nil {
		return widen(cand, body, stats)
	}
	return body
}

// HTMLToMarkdown converts an HTML page to Markdown. It returns the page title
// and the body of the main content.
func HTMLToMarkdown(src string, opts ReadOptions) (title, body string, err error) {
	if strings.Count(src, "<") > maxMarkup {
		return "", "", ErrTooComplex
	}
	doc, err := html.Parse(strings.NewReader(src))
	if err != nil {
		// The only failure html.Parse reports for a string is nesting past its own limit.
		return "", "", ErrTooComplex
	}
	if !prune(doc, 0) {
		return "", "", ErrTooComplex
	}
	if t := findFirst(doc, func(n *html.Node) bool { return n.DataAtom == atom.Title }); t != nil {
		title = nodeText(t)
	}
	if title == "" {
		if m := findFirst(doc, func(n *html.Node) bool {
			return n.DataAtom == atom.Meta && attr(n, "property") == "og:title"
		}); m != nil {
			title = OneLine(attr(m, "content"))
		}
	}
	root := pickRoot(doc)
	if title == "" {
		if h := findFirst(root, func(n *html.Node) bool { return n.DataAtom == atom.H1 }); h != nil {
			title = nodeText(h)
		}
	}
	c := &conv{opts: opts}
	body = strings.TrimSpace(strings.Join(c.children(root), "\n\n"))
	if c.visits > maxVisits {
		return "", "", ErrTooComplex
	}
	return title, StripControls(body), nil
}

type conv struct {
	opts   ReadOptions
	visits int
	code   int // nesting of inline code
}

func (c *conv) over() bool { c.visits++; return c.visits > maxVisits }

var (
	spaceRun = regexp.MustCompile(`[ \t\r\f\v]+`)
	nlRun    = regexp.MustCompile(` *\n[ \n]*`)
)

func tidyInline(s string) string {
	s = spaceRun.ReplaceAllString(s, " ")
	s = nlRun.ReplaceAllStringFunc(s, func(m string) string {
		if strings.Count(m, "\n") > 1 {
			return "\n\n"
		}
		return "\n"
	})
	return strings.TrimSpace(s)
}

func (c *conv) children(n *html.Node) []string {
	var blocks []string
	var inline strings.Builder
	flush := func() {
		if t := tidyInline(inline.String()); t != "" {
			blocks = append(blocks, t)
		}
		inline.Reset()
	}
	for ch := n.FirstChild; ch != nil; ch = ch.NextSibling {
		if c.over() {
			return blocks
		}
		switch {
		case ch.Type == html.TextNode:
			writeText(&inline, ch.Data)
		case ch.Type != html.ElementNode:
		case inlineTags[ch.Data]:
			c.inline(ch, &inline)
		default:
			flush()
			blocks = append(blocks, c.block(ch)...)
		}
	}
	flush()
	return blocks
}

func writeText(sb *strings.Builder, s string) {
	s = strings.Map(func(r rune) rune {
		if unicode.IsSpace(r) && r != ' ' {
			return ' '
		}
		if r == ' ' {
			return ' '
		}
		return r
	}, s)
	sb.WriteString(s)
}

func (c *conv) inlineText(n *html.Node) string {
	var sb strings.Builder
	for ch := n.FirstChild; ch != nil; ch = ch.NextSibling {
		switch {
		case ch.Type == html.TextNode:
			writeText(&sb, ch.Data)
		case ch.Type == html.ElementNode:
			c.inline(ch, &sb)
		}
	}
	return tidyInline(sb.String())
}

func (c *conv) inline(n *html.Node, sb *strings.Builder) {
	if c.over() {
		return
	}
	switch n.Data {
	case "br":
		sb.WriteByte('\n')
		return
	case "img", "wbr":
		return
	case "code":
		c.code++
		t := c.inlineText(n)
		c.code--
		switch {
		case t == "":
		case c.code > 0:
			sb.WriteString(t)
		default:
			sb.WriteString("`" + strings.ReplaceAll(t, "`", "'") + "`")
		}
		return
	case "a":
		t := c.inlineText(n)
		if t == "" {
			return
		}
		if c.opts.Links {
			if href := c.resolve(attr(n, "href")); href != "" {
				sb.WriteString("[" + strings.NewReplacer("[", "(", "]", ")").Replace(t) + "](" + href + ")")
				return
			}
		}
		sb.WriteString(t)
		return
	}
	block := !inlineTags[n.Data]
	if block {
		sb.WriteByte(' ')
	}
	for ch := n.FirstChild; ch != nil; ch = ch.NextSibling {
		switch {
		case ch.Type == html.TextNode:
			writeText(sb, ch.Data)
		case ch.Type == html.ElementNode:
			c.inline(ch, sb)
		}
	}
	if block {
		sb.WriteByte(' ')
	}
}

func (c *conv) resolve(href string) string {
	href = strings.TrimSpace(href)
	if href == "" || strings.HasPrefix(href, "#") {
		return ""
	}
	u, err := url.Parse(href)
	if err != nil {
		return ""
	}
	if c.opts.Base != nil {
		u = c.opts.Base.ResolveReference(u)
	}
	s, ok := SafeURL(u.String())
	if !ok {
		return ""
	}
	return strings.NewReplacer("(", "%28", ")", "%29").Replace(s)
}

func (c *conv) block(n *html.Node) []string {
	switch n.Data {
	case "h1", "h2", "h3", "h4", "h5", "h6":
		if t := c.inlineText(n); t != "" {
			return []string{strings.Repeat("#", int(n.Data[1]-'0')) + " " + t}
		}
		return nil
	case "ul", "ol":
		if l := c.list(n); l != "" {
			return []string{l}
		}
		return nil
	case "blockquote":
		inner := strings.Join(c.children(n), "\n\n")
		if inner == "" {
			return nil
		}
		lines := strings.Split(inner, "\n")
		for i, l := range lines {
			if l == "" {
				lines[i] = ">"
			} else {
				lines[i] = "> " + l
			}
		}
		return []string{strings.Join(lines, "\n")}
	case "pre":
		return c.pre(n)
	case "table":
		return c.table(n)
	case "hr", "br", "img":
		return nil
	}
	return c.children(n)
}

func (c *conv) list(n *html.Node) string {
	ordered := n.Data == "ol"
	idx := 1
	if v, err := strconv.Atoi(attr(n, "start")); ordered && err == nil {
		idx = v
	}
	var out []string
	for li := n.FirstChild; li != nil; li = li.NextSibling {
		if li.Type != html.ElementNode {
			continue
		}
		blocks := c.children(li)
		if len(blocks) == 0 {
			continue
		}
		marker := "- "
		if ordered {
			marker = strconv.Itoa(idx) + ". "
			idx++
		}
		lines := strings.Split(strings.Join(blocks, "\n"), "\n")
		pad := strings.Repeat(" ", len(marker))
		var sb strings.Builder
		for i, l := range lines {
			switch {
			case i == 0:
				sb.WriteString(marker + l)
			case l == "":
				sb.WriteString("\n")
			default:
				sb.WriteString("\n" + pad + l)
			}
		}
		out = append(out, sb.String())
	}
	return strings.Join(out, "\n")
}

func (c *conv) pre(n *html.Node) []string {
	lang := ""
	if code := findFirst(n, func(x *html.Node) bool { return x.DataAtom == atom.Code }); code != nil {
		for _, tok := range strings.Fields(attr(code, "class")) {
			for _, p := range []string{"language-", "lang-"} {
				if strings.HasPrefix(tok, p) {
					lang = strings.TrimPrefix(tok, p)
				}
			}
		}
	}
	var sb strings.Builder
	var walk func(*html.Node)
	walk = func(x *html.Node) {
		switch {
		case x.Type == html.TextNode:
			sb.WriteString(x.Data)
		case x.Type == html.ElementNode && x.Data == "br":
			sb.WriteByte('\n')
		}
		for ch := x.FirstChild; ch != nil; ch = ch.NextSibling {
			walk(ch)
		}
	}
	walk(n)
	text := strings.ReplaceAll(sb.String(), "\r\n", "\n")
	text = strings.Trim(text, "\n")
	text = strings.TrimRight(text, " \t\n")
	if strings.TrimSpace(text) == "" {
		return nil
	}
	fence := "```"
	for strings.Contains(text, fence) {
		fence += "`"
	}
	return []string{fence + lang + "\n" + text + "\n" + fence}
}

func (c *conv) table(n *html.Node) []string {
	var rows []string
	var walk func(*html.Node)
	walk = func(x *html.Node) {
		if x.Type == html.ElementNode && x.Data == "tr" {
			var cells []string
			for td := x.FirstChild; td != nil; td = td.NextSibling {
				if td.Type == html.ElementNode && (td.Data == "td" || td.Data == "th") {
					cells = append(cells, strings.ReplaceAll(c.inlineText(td), "\n", " "))
				}
			}
			if len(strings.Join(cells, "")) > 0 {
				rows = append(rows, strings.Join(cells, " | "))
			}
			return
		}
		for ch := x.FirstChild; ch != nil; ch = ch.NextSibling {
			walk(ch)
		}
	}
	walk(n)
	if len(rows) == 0 {
		return nil
	}
	return []string{strings.Join(rows, "\n")}
}

var refreshContent = regexp.MustCompile(`(?i)^\s*[0-9.]*\s*[;,]?\s*(?:url\s*=\s*)?["']?\s*([^"'\s][^"']*?)\s*["']?\s*$`)

// MetaRefreshTarget returns the address named by a <meta http-equiv="refresh">
// tag in the head of a page, resolved against base. ok is false when there is
// none or it does not name an http or https address.
func MetaRefreshTarget(src string, base *url.URL) (string, bool) {
	z := html.NewTokenizer(strings.NewReader(src))
	for {
		switch z.Next() {
		case html.ErrorToken:
			return "", false
		case html.StartTagToken, html.SelfClosingTagToken:
			name, hasAttr := z.TagName()
			if string(name) == "body" {
				return "", false
			}
			if string(name) != "meta" || !hasAttr {
				continue
			}
			var equiv, content string
			for {
				k, v, more := z.TagAttr()
				switch strings.ToLower(string(k)) {
				case "http-equiv":
					equiv = strings.ToLower(strings.TrimSpace(string(v)))
				case "content":
					content = string(v)
				}
				if !more {
					break
				}
			}
			if equiv != "refresh" {
				continue
			}
			m := refreshContent.FindStringSubmatch(content)
			if m == nil || !strings.Contains(strings.ToLower(content), "url") && !strings.ContainsAny(m[1], "/.") {
				continue
			}
			u, err := url.Parse(strings.TrimSpace(m[1]))
			if err != nil {
				continue
			}
			if base != nil {
				u = base.ResolveReference(u)
			}
			if s, ok := SafeURL(u.String()); ok {
				return s, true
			}
		}
	}
}
