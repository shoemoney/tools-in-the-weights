package main

import (
	"context"
	"encoding/json"
	"fmt"
	"net/url"
	"regexp"
	"strings"

	"llm_web_tools/internal/netutil"
)

// googleBase is the Google News origin; tests point it at a local server.
var googleBase = "https://news.google.com"

var (
	attrID   = regexp.MustCompile(`data-n-a-id="([^"]+)"`)
	attrTS   = regexp.MustCompile(`data-n-a-ts="([^"]+)"`)
	attrSG   = regexp.MustCompile(`data-n-a-sg="([^"]+)"`)
	resRaw   = regexp.MustCompile(`garturlres\\",\\"(https?:[^"\\]+(?:\\u[0-9a-fA-F]{4}[^"\\]*)*)`)
	errGnews = fmt.Errorf("could not resolve Google News link")
)

func isGoogleWrapper(u *url.URL) (string, bool) {
	base, err := url.Parse(googleBase)
	if err != nil || !strings.EqualFold(u.Host, base.Host) {
		return "", false
	}
	return netutil.GoogleArticleID(u)
}

// resolveGoogle turns a news.google.com wrapper link into the article URL.
// Old ids carry the URL in base64. Newer ids need the page's signature and
// timestamp, posted to the batchexecute endpoint.
func resolveGoogle(ctx context.Context, id string) (string, error) {
	if dest, ok := netutil.DecodeGoogleNewsID(id); ok {
		return dest, nil
	}
	page, err := netutil.Fetch(ctx, netutil.Request{URL: googleBase + "/rss/articles/" + url.PathEscape(id) + "?hl=en-US&gl=US&ceid=US:en"})
	if err != nil || !page.OK() {
		return "", errGnews
	}
	ts, sg := firstGroup(attrTS, page.Body), firstGroup(attrSG, page.Body)
	pid := firstGroup(attrID, page.Body)
	if pid == "" {
		pid = id
	}
	if ts == "" || sg == "" {
		return "", errGnews
	}
	tsNum := strings.TrimSpace(ts)
	inner := fmt.Sprintf(`["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],"X","X",1,[1,1,1],1,1,null,0,0,null,0],%q,%s,%q]`, pid, tsNum, sg)
	freq, err := json.Marshal([][][]any{{{"Fbv4je", inner, nil, "generic"}}})
	if err != nil {
		return "", errGnews
	}
	resp, err := netutil.Fetch(ctx, netutil.Request{
		URL:  googleBase + "/_/DotsSplashUi/data/batchexecute",
		Form: url.Values{"f.req": {string(freq)}},
	})
	if err != nil || !resp.OK() {
		return "", errGnews
	}
	dest := parseBatchExecute(resp.Body)
	if dest == "" {
		return "", errGnews
	}
	if du, err := url.Parse(dest); err != nil || strings.EqualFold(du.Host, mustHost(googleBase)) {
		return "", errGnews
	}
	return dest, nil
}

func mustHost(base string) string {
	u, _ := url.Parse(base)
	if u == nil {
		return ""
	}
	return u.Host
}

func firstGroup(re *regexp.Regexp, s string) string {
	if m := re.FindStringSubmatch(s); m != nil {
		return m[1]
	}
	return ""
}

func parseBatchExecute(body string) string {
	body = strings.TrimSpace(strings.TrimPrefix(strings.TrimSpace(body), ")]}'"))
	var rows [][]any
	dec := json.NewDecoder(strings.NewReader(body))
	if err := dec.Decode(&rows); err == nil {
		for _, row := range rows {
			if len(row) < 3 || row[0] != "wrb.fr" {
				continue
			}
			payload, _ := row[2].(string)
			var inner []any
			if json.Unmarshal([]byte(payload), &inner) != nil || len(inner) < 2 || inner[0] != "garturlres" {
				continue
			}
			if s, _ := inner[1].(string); s != "" {
				if safe, ok := netutil.SafeURL(s); ok {
					return safe
				}
			}
		}
	}
	if m := resRaw.FindStringSubmatch(body); m != nil {
		var s string
		if json.Unmarshal([]byte(`"`+m[1]+`"`), &s) == nil {
			if safe, ok := netutil.SafeURL(s); ok {
				return safe
			}
		}
	}
	return ""
}
