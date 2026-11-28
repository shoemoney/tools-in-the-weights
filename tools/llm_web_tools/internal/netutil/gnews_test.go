package netutil

import (
	"encoding/base64"
	"net/url"
	"testing"
)

func oldStyleID(dest string) string {
	b := []byte{0x08, 0x13, 0x22, byte(len(dest))}
	b = append(b, dest...)
	b = append(b, 0xd2, 0x01, 0x00)
	return base64.RawURLEncoding.EncodeToString(b)
}

func TestDecodeGoogleNewsID(t *testing.T) {
	dest := "https://news.example/2026/harbor-lanterns"
	got, ok := DecodeGoogleNewsID(oldStyleID(dest))
	if !ok || got != dest {
		t.Errorf("got %q %v", got, ok)
	}
	opaque := "CBMiiAFBVV95cUxOQ0x2cTY1eldxQW5lTHFueTItMEJDQXlWYXJSLWQzWVdKV3Y5UVNSd2dwMUNCcVNtTTZWLVBZSklFcm11X0JtczRyQzJz"
	if _, ok := DecodeGoogleNewsID(opaque); ok {
		t.Error("new-style id should not decode offline")
	}
	if _, ok := DecodeGoogleNewsID("not base64 !!"); ok {
		t.Error("garbage decoded")
	}
}

func TestGoogleArticleID(t *testing.T) {
	for _, raw := range []string{
		"https://news.google.com/rss/articles/ABC123?oc=5",
		"https://news.google.com/articles/ABC123",
		"https://news.google.com/read/ABC123?hl=en",
	} {
		u, _ := url.Parse(raw)
		if id, ok := GoogleArticleID(u); !ok || id != "ABC123" {
			t.Errorf("%s: %q %v", raw, id, ok)
		}
	}
	u, _ := url.Parse("https://news.google.com/topics/xyz")
	if _, ok := GoogleArticleID(u); ok {
		t.Error("topic page treated as article")
	}
}
