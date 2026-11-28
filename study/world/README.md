# The frozen world: rules for anyone writing blind-test tasks

A task is judged by **running** what the model writes and comparing it with a reference command run in the same world. This page is everything the world does, so reference commands can be written without trial and error. `special_urls.json` lists the special URLs below; `example_page.html` is one generated page.

## Time

- Today is **Thursday 2026-11-26**. `dateit` sees `ITKIT_NOW=2026-11-26T12:00:00-06:00` and `TZ=UTC`, so `dateit now` prints `2026-11-26 18:00 UTC (UTC+00:00, Thursday)` and "today" is 2026-11-26.
- `memit` stamps every note with that same instant, so every note is dated 2026-11-26 and `--since 7d` keeps all of them.
- The web tools see `LLM_WEB_TOOLS_NOW=2026-11-26T18:00:00Z`. News items are 20 minutes to 72 hours old, so `--hours 6`, `--hours 24` and `--hours 48` each keep a different share, and `readit --offset N` continues where a cut marker (`[...truncated: N more chars. Continue with --offset M]`) says.

## Commands

- Exactly one of `fetch_trending`, `web_search`, `readit`, `dateit`, `memit` per command line. The line is split like a shell would (quotes work) but no shell runs: `|`, `;`, `&&`, `>`, `<`, backticks and newlines outside quotes make the command **refused** (it counts as wrong), and so does any other program.
- 20 second limit, stdin closed, an environment built from scratch. Run it by hand with `python -c "import world as W; ..."` from `code/`, or use `W.episode(setup)` and `W.run(line, world)`.
- What the model is shown as a tool result is stdout, then stderr, then `[exit N]` when the code is not 0.
- Flags may come before or after the words for the three web tools. `dateit` and `memit` take flags after their other words.

## Notes (`memit`)

- Every task starts with an empty note folder. `setup` is a list of `memit add ...` commands run in order before the model's first call, so the notes get ids 1, 2, 3, ... in that order.
- The folder is private to the episode; its path is always shown as `/home/user/.local/share/itkit`.
- A state-changing command is also judged by `memit list --json --limit 1000` afterwards, so `memit forget 3` and `memit forget 2` are different answers even though both print `forgot N`.

## The fake web

Nothing real is reachable. Every URL the tools ask for is answered by a local server from a hash of the URL or query, so **the same input always gives the same bytes**, in any process.

**Any `http(s)` URL is an article page** (unless listed below):

- Title: the words of the last path segment, in Title Case (`.../how-glaciers-carve-valleys` is "How Glaciers Carve Valleys"); a URL with no words gets a generated title. The same words appear in the headline lists, so a URL found by `fetch_trending` or `web_search` reads back with a matching title.
- Publisher: an invented one (`Harbor Ridge Courier` is `harborridgecourier.example`); other hosts get their name in Title Case.
- Six to twenty paragraphs, 1,500 to 30,000 characters of text, a byline, a "Published" line 20 minutes to 72 hours before now, sometimes a list, a code block or a table, and a few links to `.example` hosts. The page is wrapped in a navigation bar, header, cookie banner, promo box, newsletter sign-up form, comments box and footer, which `readit` must strip.
- **Planted facts**, spread over the page (some past the first 8,000 characters, so `--grep` and `--offset` matter): a person with a role and an organisation ("Warwick Delacroix, lead researcher of the Thistledown Research Institute, said interest ... had grown 75 percent"), a meeting date in December or January ("January 22"), an amount of money ("$11.8 million"), and a count ("170 ferries"). `fakeweb.build_page(url).facts` returns them, which is how the generator asks about them. Use them with `--grep`, but not the money: `$` and `.` are regular-expression characters.
- `.pdf` answers 200 as `application/pdf` (the reader refuses it); `.txt` answers plain text.

**Special URLs** (the host decides, any path):

| URL | What it does |
|---|---|
| `https://missing.example/gone` (any path on `missing.example`) | 404 |
| `https://private.example/members` (any path on `private.example`) | 403 |
| `https://app.example/dashboard` (any path on `app.example`) | a JavaScript-only page: the reader finds no text and exits 1 |
| `https://hop.example/start` | 302 to `/middle`, 302 to `/final`, which is an article (the redirect `Location` is the original URL; the tool follows it through the same server) |
| `https://long.example/almanac` (any path on `long.example`) | a very long page, over 300,000 characters |
| `https://files.example/handbook.pdf` | a PDF |

**News** (`fetch_trending`): any topic or query works. Bing News RSS and Google News RSS answer for every topic (about 40 items, newest first, each headline contains the topic's words); the Google technology topic feed answers for `tech`; Reddit hot JSON answers **403** for every subreddit, as the real site does for keyless clients, so `space`, `trucks` and `games` fall back to news. About one non-preset topic in 40 has no items on either feed (the tool prints `no results` and an `Error fetching '<topic>': ...` line and exits 3); the four presets never do, and a topic containing `zzyzx` always does.

**Search** (`web_search`): any query works. DuckDuckGo HTML answers with one sponsored block (skipped by the tool) and 20 results; Bing web RSS answers with 20 as well. About one query in 25 finds nothing on both (exit 3, `no results`), chosen by a hash of the query; a query containing `zzyzx` always finds nothing. Whether a query is empty does not depend on the other words, so check a reference command with `fakeweb.is_empty_query(query)` or just run it.

## What counts as the same call

A call is right when, run in the frozen world, it behaves like a reference call: the **same exit code, the same stdout and the same stderr** (both normalised as in rule 2), and the same notes afterwards. `readit https://missing.example/gone` and `readit https://private.example/members` both print nothing and exit 1, but their stderr names a 404 and a 403, so they are different calls; so is `web_search --searxng https://searx.example q` against plain `web_search q` (stderr says it fell back). Stderr is deterministic for all five tools (tested on 31 commands, errors and no-result cases included). Four loosenings apply to free text; everything else (counts, flags, URLs, dates, ids, exit codes) is exact.

1. **Queries and topics.** Search results and news feeds are generated from a normal form of the query or topic: casefolded, punctuation removed, the filler words `a an the of for about on in to and with is are what how latest news` dropped, one plural `s` stripped from words longer than three letters that do not end in `ss`, then the words sorted. Word order, case, plurals, quoting and filler words therefore do not change what comes back: `web_search -n 2 pickup truck towing capacity` and `web_search -n 2 towing capacity of pickup trucks` return the same results. Headlines contain the (singular) content words. The "about one query in 25 is empty" rule uses the same normal form. A text made only of filler words keeps its words.
2. **Case in output.** Stdout is compared after stripping trailing whitespace per line and casefolding, so an echoed topic `AI` equals `ai`.
3. **Notes.** After a `memit` command the stores are compared by id (exact), tags and subject (casefolded, exact otherwise), and each note's text as a bag of content words (casefolded, punctuation removed, the same filler words dropped, and a leading `that` or `to` dropped; no plural stripping). `memit add "the wifi password is tulip42"` and `memit add "Wifi password is tulip42."` leave equal stores. The notes a command prints (find, list, show, and the `text` field of `--json`) are compared the same way, line by line: the header line (id, date, tags, subject) exactly, the indented text line as a bag of words.

4. **`fetch_trending` echoes.** The `topic` field of `--json` and the topic in an `Error fetching '<topic>'` line are compared in the query normal form, so `gardens` and `garden` given as the same topic compare equal there. Several topics are still compared **in the order given** (that is the order of the output), so `space trucks` and `trucks space` differ.

**No-result rows.** When the reference exits 3 (`no results`: a `readit --grep` with no match, `memit find` with nothing, an empty search or topic), stdout and stderr say nothing about what was asked. So the call must also have the same tool, the same subcommand (aliases such as `memit recall` count as `find`) and the same non-flag arguments: the URL exactly; the search query, the topics (one by one, in order) and the words of `memit find` / `dateit zones` in the query normal form; the `--grep` pattern, `--tag` and `--about` values casefolded. Other flags (`-n`, `-C`, `--hours`, `--max-chars`) are not part of the question. Which flags take a value is the table `tools.FLAGS`, tested against every flag in the five manuals and each `dateit` and `memit` subcommand's manual. So `memit find umbrella` and `memit find ferry` are different calls even when both find nothing, and `readit URL --grep x` with a wrong URL is wrong while the same URL and pattern in another case is right.

Still different on purpose: a different count, a missing flag, another URL or another topic always differ; `trucks` (a preset that falls back to another news query) and `truck` return different results.

**Lenient score (round two).** The summary also reports `first_command_right_lenient`. It changes only *which command is judged*, never how: the first turn's first command however it was delivered (the first of several parallel calls, a wrongly named function call whose arguments hold a `command` or `args`, or a turn whose text is exactly one command line) is run and compared with the references by every rule above. The strict score still counts only the arm's own call shape (`bash` with `command`; in the `native` arm one of the five tools with `args`).

## Task file

JSON Lines, one object per line:

```json
{"id": "b001", "request": "what did I save about tea?", "setup": ["memit add 'green tea at noon'"], "reference": ["memit find tea"], "then": []}
```

- `reference`: acceptable command lines for the **first** call; `[]` means the right move is to answer with no call.
- `then`: acceptable command lines for a **second** call (after the first result, and after `followup` when there is one); `[]` means no second call is scored.
- Optional: `followup` (a second user turn, sent after the model's first answer; use it for "go on"), `then_answer` (true when, after the first result, a plain statement is also right, as when a page is 404 or a search finds nothing), `kind`, `intent`.
- Write a reference so that it **runs**: exit 2 is a malformed call and counts against the reference, not the model. Exit 1 and 3 are fine when that is the point of the task.
