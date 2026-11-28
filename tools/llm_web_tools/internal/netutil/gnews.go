package netutil

import (
	"encoding/base64"
	"net/url"
	"strings"
)

// GoogleArticleID extracts the article id from a Google News wrapper link such
// as https://news.google.com/rss/articles/<id>?oc=5 (also /articles/<id> and
// /read/<id>).
func GoogleArticleID(u *url.URL) (string, bool) {
	segs := strings.Split(strings.Trim(u.Path, "/"), "/")
	for i, s := range segs {
		if (s == "articles" || s == "read") && i+1 < len(segs) && segs[i+1] != "" {
			return segs[i+1], true
		}
	}
	return "", false
}

// DecodeGoogleNewsID recovers the destination from an old-style wrapper id,
// which carries the plain URL inside base64. New-style ids (the payload starts
// with "AU_yqL") are opaque and report false; they need a request to resolve.
func DecodeGoogleNewsID(id string) (string, bool) {
	id = strings.TrimRight(id, "=")
	b, err := base64.RawURLEncoding.DecodeString(id)
	if err != nil || len(b) < 5 || b[0] != 0x08 || b[2] != 0x22 {
		return "", false
	}
	rest := b[3:]
	n, w := 0, 0
	for i, c := range rest {
		n |= int(c&0x7f) << (7 * uint(i))
		w = i + 1
		if c&0x80 == 0 {
			break
		}
		if i > 3 {
			return "", false
		}
	}
	rest = rest[w:]
	if n > len(rest) {
		n = len(rest)
	}
	cand := string(rest[:n])
	if !strings.HasPrefix(cand, "http://") && !strings.HasPrefix(cand, "https://") {
		return "", false
	}
	if i := strings.IndexByte(cand, 0xd2); i > 0 {
		cand = cand[:i]
	}
	return SafeURL(cand)
}
