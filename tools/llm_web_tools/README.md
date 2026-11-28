# llm_web_tools

Three small command-line programs for a language model that does web research from a shell:

- `fetch_trending` lists what is current for a few topics, as one numbered list of headlines with their age and direct URLs.
- `web_search` searches the web and prints titles, snippets and direct URLs.
- `readit` fetches one page and prints its main content as Markdown, inside a size budget. It can continue where a cut left off and can print only the paragraphs that match a pattern.

No API key and no account. The only dependencies are the Go standard library and `golang.org/x/net/html`.

The output is short and predictable because the reader is a model with a small context window. The three tools share one grammar: flags may come before or after the words, `-n 5` and `--n 5` both work, and `--json`, `--max-chars` and `-h` mean the same thing everywhere. The full grammar is below under "Grammar".

## Build and install

Requires Go 1.26.

```
make build        # binaries land in ./bin/
make install      # copies them to $(HOME)/.local/bin; use PREFIX=/usr/local/bin to change
make test         # go test ./...
make vet          # go vet ./...
make clean        # removes ./bin/
```

Check that `~/.local/bin` is on your PATH, then:

```
fetch_trending -n 1 --urls-only space | readit
```

## Examples

The output below is illustrative: the places, outlets and addresses are invented, and real runs change every day.

Current items for the default topics (`tech space trucks games`). The age is `45m`, `3h` or `2d`:

```
$ fetch_trending -n 2
1. Harbor ferry timetable changes for winter (Quillon Ledger, 3h) - https://quillon-ledger.example/2026/ferry-winter
2. New observatory releases its first images (Tarn Courier, 1d) - https://tarn-courier.example/science/first-light
3. Telescope mirror arrives at the Tarn site (Tarn Courier, 5h) - https://tarn-courier.example/science/mirror
...
```

Only the last six hours, one topic:

```
$ fetch_trending -n 2 --hours 6 space
1. Telescope mirror arrives at the Tarn site (Tarn Courier, 5h) - https://tarn-courier.example/science/mirror
```

A free-form topic as JSON:

```
$ fetch_trending -n 2 "electric trucks" --json
[{"index":1,"topic":"electric trucks","title":"Quillon Motors shows a battery pickup","source":"Quillon Ledger","url":"https://quillon-ledger.example/autos/battery-pickup","published":"2026-11-26T03:00:00Z"},{"index":2,"topic":"electric trucks","title":"Every new electric truck you can buy","source":"Brindle Motor","url":"https://brindle-motor.example/features/electric-trucks"}]
```

Search:

```
$ web_search -n 2 pickup truck towing capacity
1. Maximum Towing Capacity For Every Truck - Brindle Guide - https://brindle-guide.example/maximum-truck-towing-capacity/
   Find out how to configure any new truck for the highest towing capacity. Compare compact, midsize, full-size and heavy-duty trucks.
2. Towing Capacity Chart - Tow Calc - https://tow-calc.example/guides/towing-capacity-chart
   The highest published tow rating, gross combined weight and payload for each truck model.
```

Read the first item of a feed (the URL arrives on stdin):

```
$ fetch_trending -n 1 --urls-only space | readit --max-chars 400
# Telescope mirror arrives at the Tarn site | Tarn Courier
Source: https://tarn-courier.example/science/mirror

The mirror for the Tarn telescope arrived by road on Tuesday after a three-day journey from the coast.
...
[...truncated: 5120 more chars. Continue with --offset 400]
```

Continue from where the cut fell:

```
$ readit --max-chars 400 --offset 400 https://tarn-courier.example/science/mirror
```

Print only the paragraphs that match, with one paragraph of context on each side:

```
$ readit --grep "mirror|crane" https://tarn-courier.example/science/mirror
# Telescope mirror arrives at the Tarn site | Tarn Courier
Source: https://tarn-courier.example/science/mirror
matches: 2

The mirror for the Tarn telescope arrived by road on Tuesday...

--

A crane lifted the mirror into the dome at dawn...
```

A malformed call exits 2 and says how to fix it:

```
$ web_search rust --limit 3
Error: unknown flag --limit (did you mean -n?). Usage: web_search [-n N] [--urls-only | --json] [--max-chars N] [--searxng URL] <query...>
Try: web_search -n 3 rust
```

## Grammar

All three tools.

- Flags may come before or after the positional words. `-n 5`, `--n 5` and `--n=5` are the same. `--` ends the flags.
- `-h` and `--help` print the manual to stdout and exit 0.
- Booleans: `--json` and `--json=true` are the same. Integers outside their range are a malformed call.
- An unknown flag is a malformed call; the error names the nearest real flag when there is one.

### fetch_trending

```
fetch_trending [-n N] [--hours N] [--urls-only | --markdown | --json] [--max-chars N] [topic...]
```

| Flag | Type | Default | Bounds |
|------|------|---------|--------|
| `-n` | integer | 5 | 1 to 50, items per topic |
| `--hours` | integer | none (7 day cut-off) | 1 to 168 |
| `--urls-only` | boolean | off | cannot be combined with `--markdown` or `--json` |
| `--markdown` | boolean | off | |
| `--json` | boolean | off | |
| `--max-chars` | integer | no cap | 50 to 1000000 |

Topics: up to 12. With none, `tech space trucks games`. The presets are `tech`, `space`, `trucks` and `games` in any case; any other word or phrase is searched as news.

Output:

- default: `<number>. <title> (<source>, <age>) - <url>`. The age is `45m` under an hour, `3h` under a day, else `2d` (rounded down). With no date from the feed the line is `<number>. <title> (<source>) - <url>`.
- `--markdown`: `<number>. [<title>](<url>) — <source>, <age>`, or `<number>. [<title>](<url>) — <source>` with no date.
- `--json`: `[{"index","topic","title","source","url"}]`. An item may also have `"published"` (RFC 3339), and an error line has `"error": true`. Nothing else is printed.
- `--urls-only`: one URL per line.
- A topic that fails shows as one line `Error fetching '<topic>': <reason>` in its place, and on stderr.
- `--hours N` keeps items published in the last N hours and drops items with no date. Without it, news items older than 7 days are dropped and undated items stay.
- `--max-chars` drops whole trailing lines (or items, for JSON). Text output then ends with the line `[...truncated at N chars]`; `--urls-only` and `--json` print a note on stderr instead.

Exit codes: 0 at least one item; 1 every topic failed; 2 malformed call; 3 the sources answered but nothing recent was found (stdout `no results`, `[]` with `--json`, nothing with `--urls-only`).

### web_search

```
web_search [-n N] [--urls-only | --json] [--max-chars N] [--searxng URL] <query...>
```

| Flag | Type | Default | Bounds |
|------|------|---------|--------|
| `-n` | integer | 5 | 1 to 50 |
| `--urls-only` | boolean | off | cannot be combined with `--json` |
| `--json` | boolean | off | |
| `--max-chars` | integer | no cap | 50 to 1000000 |
| `--searxng` | string | none | scheme, host, optional port and path |

The query is the words joined by spaces, at most 400 characters.

Output:

- default: `<number>. <title> - <url>`, then the snippet indented by three spaces when there is one.
- `--json`: `[{"index","title","snippet","url"}]` and nothing else.
- `--urls-only`: one URL per line.
- `--max-chars` drops whole trailing results. Text output then ends with the line `[...truncated at N chars]`; `--urls-only` and `--json` print a note on stderr instead.

Exit codes: 0 results; 1 every backend failed (stdout empty); 2 malformed call; 3 no results (stdout `no results`, `[]` with `--json`, nothing with `--urls-only`).

### readit

```
readit [--max-chars N] [--offset N] [--grep PATTERN [-C N] [--case]] [--links] [--json] <url | ->
```

| Flag | Type | Default | Bounds |
|------|------|---------|--------|
| `--max-chars` | integer | 8000 | 50 to 1000000 |
| `--offset` | integer | 0 | 0 to 100000000 |
| `--grep` | string (Go regular expression, RE2) | none | 1 to 500 characters |
| `-C` | integer | 1 | 0 to 20; used with `--grep` |
| `--case` | boolean | off | makes `--grep` case-sensitive |
| `--links` | boolean | off | keep `[text](url)` |
| `--json` | boolean | off | |

The URL may come on stdin, either as `-` or when input is piped. If several URLs arrive, the first is read and one line on stderr gives the number ignored. A bare host such as `example.com` is read as `https://example.com`.

Output:

- default: `# <title>`, `Source: <final URL>`, a blank line, then the Markdown text. The title and source lines are not counted in `--max-chars`.
- Cut marker: when text remains, the last line is `[...truncated: N more chars. Continue with --offset M]`. N is what remains. M is the offset that continues with no gap and no overlap. The window ends at a paragraph or word boundary and never in trailing white space, so the next window starts with the white space that followed it. Joining the windows rebuilds the page text exactly.
- A page larger than 2 MB of HTML ends with `[...truncated: the page is larger than 2 MB]`.
- `--offset N` starts N characters into the cleaned page text, the same text `--max-chars` counts. An offset at or past the end is exit 1 with a hint.
- `--grep`: `# <title>`, `Source: <final URL>`, `matches: K`, a blank line, then the groups. K is the number of matching paragraphs (matching lines, for plain text). Each group is the matching paragraphs with `-C` neighbours on each side; groups that touch are merged; the others are separated by a line `--` with a blank line on each side. With `--grep`, `--offset` and `--max-chars` count the characters of the groups.
- `--json`: `{"url","final_url","title","content","char_count","total_chars","truncated","next_offset"}`. `content` is the window, with the cut marker as its last line when there is one. `char_count` is its length. `total_chars` is the length of the whole cleaned text (of the grep output with `--grep`). `next_offset` is the offset that continues, or `null` when nothing remains. `truncated` is true when anything was cut.
- A grep with no match: exit 3 and stdout `no results`. With `--json` the object is printed with `"content":""`.

Exit codes: 0 ok; 1 could not fetch, blocked, or nothing readable, or the offset is past the end (stdout empty, the reason on stderr); 2 malformed call; 3 `--grep` found no match.

### Malformed calls, all three

Exit 2, stdout empty, and two lines on stderr:

```
Error: <what is wrong>. Usage: <one-line usage>
Try: <a command that runs, built from the caller's own arguments>
```

The `Try:` line keeps the caller's words and valid flags, replaces a bad value with the flag's default, maps an unknown flag to the nearest real one, and falls back to a standard example only when nothing of the caller's can be kept. For `readit a b` it suggests the standard example URL, because `a` is not a URL.

### `--json` on failure

With `--json`, a failure (exit 1 or 2) prints nothing on stdout. Exit 3 prints the empty form: `[]` from `fetch_trending` and `web_search`, the object with empty `content` from `readit`.

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | ok |
| 1 | the request failed (network, blocked, nothing readable); stdout is empty and the reason is on stderr |
| 2 | the call was malformed; stderr has `Error: ... Usage: ...` and one `Try:` line |
| 3 | nothing found: `web_search` and `fetch_trending` found no results, or `readit --grep` matched nothing |

## Where the data comes from, and the fallbacks

`fetch_trending`

- `space`, `trucks` and `games` ask Reddit's hot JSON first (`r/space`, `r/Trucks`, `r/gaming`; stickied and age-restricted posts are skipped). Reddit refuses keyless requests with a 403 or 429, so in practice each topic falls back to a news search for `space`, `pickup trucks` and `video games`. The source column then shows the real publisher, never `r/...`.
- News search asks Bing News RSS first, newest first. Each item's link carries the destination in a `url` parameter, so the tool prints direct article URLs without extra requests. If Bing fails or does not return a feed, it asks Google News RSS. Google links are wrapper links; ones whose id contains the plain URL are decoded offline, the rest are left as wrapper links, which `readit` can resolve.
- `tech` is searched as `latest technology` on the Google News technology topic feed first, then Bing.
- Links on `msn.com` go last in a list, because that site serves a script shell that `readit` cannot read.
- Topics are fetched in parallel and printed in the order given.

`web_search`

1. A SearXNG instance, when `--searxng URL` or the `SEARXNG_URL` environment variable is set (`<url>/search?q=...&format=json`). The flag wins over the variable.
2. DuckDuckGo's HTML endpoint, with sponsored results dropped and redirect links unwrapped. A 202 status, or no results plus `anomaly` in the page, is treated as a bot challenge.
3. Bing's web RSS.

When an earlier backend failed, one line on stderr says which one answered. Stdout is the same either way.

`readit`

- HTML is cleaned (`script style noscript svg nav header footer aside form iframe` and a few controls are dropped), then the largest `<article>`, else `<main>`, else the densest container holding most of the text, else `<body>` is converted to Markdown. Headings, paragraphs, lists, blockquotes, code blocks and simple tables are kept.
- Listing pages: when the chosen container holds under 40% of the page's visible text and other containers of the same tag with real text sit elsewhere on the page (a news front page with many `<article>` elements), the lowest element that holds all of them is used, so the page is not reduced to one story.
- A page that only redirects: when a page has under 200 characters of text and a `<meta http-equiv="refresh">` target, that target is read instead, once, through the same address guard. A page with under 200 characters of text that says "click here" or "redirected" and has no such target is "no readable text" and exits 1.
- Google News wrapper links are resolved first: ids that carry the URL are decoded offline; others use the page's signature and timestamp with the `batchexecute` endpoint. If that fails the tool exits 1 with `could not resolve Google News link` and does not print Google's own page.
- `--links` keeps `[text](url)`; the default keeps anchor text only.

## What these tools depend on

None of this is a supported API. Each endpoint below is a public page or feed that works today without a key, and any of them can change or stop answering without notice.

| Endpoint | Used by | Notes |
|----------|---------|-------|
| `https://www.reddit.com/r/<sub>/hot.json` | `fetch_trending` | Usually refused without a key (403 or 429). |
| `https://www.bing.com/news/search?q=...&format=rss` | `fetch_trending` | Sometimes answers with its HTML page instead of a feed; the tool asks once more. |
| `https://news.google.com/rss/...` | `fetch_trending` | Wrapper links, and the `batchexecute` endpoint that `readit` uses to resolve them. |
| `https://html.duckduckgo.com/html/` | `web_search` | Answers a bot challenge (HTTP 202) when it dislikes the client. |
| `https://www.bing.com/search?q=...&format=rss` | `web_search` | Last backend. |
| A SearXNG instance you run | `web_search` | Optional, first in line when set. |
| The page you ask for | `readit` | Any public http or https page. |

When an endpoint disappears or changes shape, the tool does not guess:

- `fetch_trending` tries the next source for that topic (Reddit, then Bing and Google News in the order above). If every source fails, the topic shows `Error fetching '<topic>': <reason>` and the reasons name each source. If all topics fail the exit code is 1. A feed that answers but whose items cannot be parsed is reported as "the feed format may have changed".
- `web_search` tries the next backend and says on stderr which one answered. If every backend fails it exits 1 and lists each backend's reason.
- `readit` has no fixed endpoint. If the Google News resolver stops working it exits 1 with `could not resolve Google News link` and suggests `web_search` for the headline.

The tests run each parser against a saved sample of what the endpoint returned. A live format change shows up to the user as the messages above.

## Safety limits

- Only `http` and `https`, and no credentials in URLs.
- The fetchers refuse hosts that are or resolve to loopback, private, link-local, multicast, unspecified or reserved addresses, including IPv4-mapped IPv6 and non-standard spellings such as `2130706433` or `0x7f000001`. Every redirect hop, and a meta refresh target, is checked again, and the connection is made to the address that was checked.
- The SearXNG URL from the environment is exempt, since it is normally on a local network.
- One 10 second deadline per request, covering the body read, and one 20 second deadline per run. At most 5 MB is read (2 MB for HTML), at most 5 redirects are followed, gzip is handled.
- Only HTML, text, JSON and XML responses are read; anything else is an error naming the content type.
- UTF-8, ISO-8859-1 and Windows-1252 are decoded (ISO-8859-1 is read as Windows-1252, as browsers do). Any other declared charset is an error that names it.
- Titles, snippets and sources are reduced to one line with control characters removed. Printed URLs are `http` or `https` and come from the response.
- `--grep` patterns are Go regular expressions (RE2), which match in time linear in the text, so no pattern can run away.

## Threat model

The private-address guard stops a page, a search result or a prompt injection from steering a tool toward `localhost`, a router, a cloud metadata address or another machine on the local network. It does that only when the harness limits the model to these commands.

A model with a full shell is not held by it:

- It can set `LLM_WEB_TOOLS_ALLOW_PRIVATE=1` in the environment of a command it runs. There is deliberately no flag for this, and the tools do not mention the variable in their help or errors, so that text from the web cannot talk a model into a flag. A shell can still set a variable.
- It can use another program (`curl`, a script) that has no guard at all.

So the guard is a seatbelt for a restricted tool harness, and not a sandbox. If the model has a shell, put the limit where it cannot be lifted: a network policy, a container without access to the local network, or a separate user. `LLM_WEB_TOOLS_REPLAY` and `LLM_WEB_TOOLS_NOW` (see Testing) change where requests go and what time it is, not what is allowed; the address guard still checks the original URL in replay mode.

Other limits help against a hostile page without needing the harness: the size and time caps above, the character-set check, control characters removed from everything printed, and one line per title or snippet so a page cannot add lines to a list.

## Testing

```
go vet ./...
go test ./...
```

The tests use `net/http/httptest` servers and small fixtures in each package's `testdata/`; they never touch the network. Backend base URLs are package-level variables that the tests point at local servers.

Two environment variables make a run repeatable:

- `LLM_WEB_TOOLS_REPLAY=http://127.0.0.1:PORT` sends every HTTP request of every tool, whatever its host, to a replay server instead. The server receives `GET /fetch` with the query parameters `url` (the original URL), `method` (`GET` or `POST`) and, for a POST, `body` (the form body). Its status, headers and body are treated as the answer of the original URL. Redirects are followed as usual, each hop going through `/fetch` again. `final_url` and every printed URL stay the original URLs. In this mode no DNS lookup is made and no socket is opened to any other address, and the address guard still checks the original URL's form (scheme, credentials, literal private addresses, `localhost`). The switch lives in the shared HTTP client, so no code path can skip it. Use it to score a model offline against recorded pages. `internal/clitest` has a replay server for Go tests that records each call.
- `LLM_WEB_TOOLS_NOW=2026-11-26T12:00:00Z` (RFC 3339) fixes the time used for the ages in `fetch_trending` and for `--hours`. Without it the clock is used. A value that is not RFC 3339 is a malformed call.

## Layout

```
cmd/fetch_trending/   feeds and merge
cmd/web_search/       SearXNG, DuckDuckGo and Bing backends
cmd/readit/           page reader and Google News resolver
internal/netutil/     HTTP client, address guard and replay switch, URL and text cleaning, HTML to Markdown, flag grammar
internal/clitest/     test helpers: replay server, command splitter
```
