"""Request phrasings for every intent. Each list holds 12 or more differently shaped sentences: questions, orders,
fragments, polite and terse forms, with the detail first or last. A flag's own name is used only where a person would
say it. Slots in braces are filled by the intent's draw function in tasks.py."""


def w(text: str) -> list[str]:
    return [t.strip() for t in text.strip().split("\n") if t.strip()]


PHRASINGS: dict[str, list[str]] = {
    # ---------------------------------------------------------------- fetch_trending
    "ft.topic": w(
        """
what's the latest on {topic}?
any news about {topic}?
{topic} headlines please
show me what's trending in {topic}
I want to catch up on {topic}
Find me current stories about {topic}.
{topic}: what's new?
give me the news on {topic}
what are people reading about {topic} right now
catch me up on {topic}
fresh {topic} news, if there is any
Can you pull up some headlines on {topic} for me?
newest items about {topic}
top stories on {topic} today
"""
    ),
    "ft.multi": w(
        """
headlines for {topics}, please
what's going on in {topics}?
news on {topics}
I'd like the latest about {topics}
get me current stories on {topics}
{topics}: what's new in each?
show me what's trending across {topics}
can you check the news for {topics}?
brief me on {topics}
latest headlines: {topics}
what are the top stories for {topics} right now
pull up some news about {topics}
"""
    ),
    "ft.count": w(
        """
give me {n} {topic} headlines
top {n} stories about {topic}
just {n_word} items on {topic}, please
{topic}, {n} results
I only have time for {n_word} stories on {topic}
show {n} of the newest {topic} items
what are the {n} most recent {topic} stories?
Could you list {n_word} headlines about {topic}?
{n} news items about {topic}
limit it to {n} stories: {topic}
quick {topic} update, {n_word} items max
{n_word} fresh headlines on {topic}
"""
    ),
    "ft.quoted": w(
        """
what's new with {topic}?
any news on {topic}?
latest {topic} headlines
find me stories about {topic}
{topic}: anything current?
I want to catch up on {topic}
give me the news on {topic}
what are people reading about {topic}?
top stories for {topic} today
Pull up some headlines about {topic}, will you?
current news, topic is {topic}
what happened lately in {topic}
"""
    ),
    "ft.urls": w(
        """
just the links for {topic} news
URLs only: {topic}
give me bare links about {topic}, no titles
list the URLs of the latest {topic} stories
I need only the addresses of recent {topic} articles
links to current {topic} news, nothing else
{topic} story links please, just the URLs
what are the links for today's {topic} headlines?
strip it down to URLs: {topic} news
Can I get a plain list of {topic} article links?
only urls for {topic}
send me the web addresses for {topic} stories
"""
    ),
    "ft.markdown": w(
        """
format the {topic} headlines as markdown links
I need {topic} news as a markdown list
{topic} headlines, markdown please
give me {topic} stories as markdown
a markdown list of the latest {topic} news
turn the current {topic} stories into markdown links
{topic} news formatted for my notes in markdown
Could you give me the {topic} headlines with markdown links?
markdown output for {topic} news
write up today's {topic} headlines as a markdown list
{topic} stories, each as a markdown link
make me a markdown digest of {topic} news
"""
    ),
    "ft.json": w(
        """
{topic} headlines as JSON
machine-readable list of {topic} news
give me the latest {topic} stories in JSON
JSON output please: {topic} news
I need {topic} headlines as structured data
{topic} news, json format
dump the current {topic} stories as JSON
Can you give me {topic} headlines in a JSON array?
{topic} stories with titles, sources and URLs as JSON
the newest {topic} items, JSON only
get {topic} news in a format my script can parse
list recent {topic} stories as json
"""
    ),
    "ft.hours": w(
        """
{topic} news from the last {span}
what happened with {topic} in the past {span}?
only items newer than {span} about {topic}
anything on {topic} in the last {span}?
{topic} headlines, but only the last {span}
nothing older than {span}, please: {topic} news
what's new in {topic} over the past {span}?
show {topic} stories published within {span}
latest {topic} news, past {span} only
I only care about the last {span} of {topic} news
recent {topic} stories, no more than {span} old
{topic}: fresh stuff from the past {span}
"""
    ),
    "ft.default": w(
        """
what's trending right now?
show me today's headlines
anything interesting in the news?
what's the buzz?
give me a news roundup
surprise me with some current headlines
quick news briefing please
what's happening in the world right now?
headlines?
what should I be reading in the news today?
got any trending stories?
catch me up on the news
"""
    ),
    "ft.default_n": w(
        """
give me the top {n} headlines
{n} news stories please, any topic
what are the {n} biggest stories right now?
a quick roundup: {n} items
show me {n_word} trending stories
just {n_word} headlines, whatever's current
what's trending? {n} items is plenty
{n} general news headlines
top {n} things in the news
gimme {n_word} fresh stories
news roundup, {n} entries
only {n_word} headlines from the usual feeds, please
"""
    ),
    "ft.budget": w(
        """
keep the {topic} news under {chars} characters
{topic} headlines, but cap the output at {chars} characters
short {topic} news list, {chars} characters at most
I only have room for {chars} characters of {topic} news
give me {topic} stories, trimmed to {chars} characters
limit the {topic} headlines to {chars} chars
{topic} news within a {chars} character budget
Can you fit the latest {topic} stories into {chars} characters?
{chars} characters of {topic} headlines, no more
stop after {chars} characters: {topic} news
brief {topic} digest, {chars} character limit
trim the {topic} headlines so they fit in {chars} characters
"""
    ),
    "ft.combo": w(
        """
give me {n} links about {topic} from the last {span}
{n} {topic} URLs, nothing older than {span}
links only: {n} stories on {topic} from the past {span}
what are {n} recent {topic} links, past {span} only?
just {n_word} addresses for {topic} stories newer than {span}
{topic}: {n} URLs from within the last {span}
I want {n_word} bare links to {topic} news from the last {span}
list {n} article links about {topic}, published in the past {span}
{n} urls for {topic} news, max age {span}
send {n_word} links on {topic} from the past {span}
newest {n} {topic} article links, last {span} only
only links please: {topic}, {n} of them, past {span}
"""
    ),
    # ---------------------------------------------------------------- web_search
    "ws.query": w(
        """
search the web for {query}
look up {query}
find pages about {query}
{query}?
what do websites say about {query}
web search: {query}
can you find something on {query}?
I'm looking for information on {query}
search: {query}
find me articles on {query}
dig up some info on {query}
Please search for {query}.
need web results for {query}
what can you find online about {query}
"""
    ),
    "ws.count": w(
        """
search the web for {query} and give me {n} results
top {n} results for {query}
{n} pages about {query}, please
look up {query}, {n_word} results is enough
find {n_word} sources on {query}
web search {query}, just the first {n}
what are the best {n} hits for {query}?
{query}: {n} search results
show me {n} results on {query}
I want {n_word} links about {query}, with snippets
give me {n} web results for {query}
Could you search {query} and show only {n_word} entries?
"""
    ),
    "ws.urls": w(
        """
just the URLs for {query}
search {query}, links only
find pages about {query} and give me only the addresses
URLs only: {query}
I only need the links for {query}
list the web addresses for {query} results
bare links for {query}, no snippets
search for {query} and strip it down to URLs
give me nothing but URLs for {query}
what are the links for {query}?
web search {query}, addresses only please
plain list of urls: {query}
"""
    ),
    "ws.json": w(
        """
search {query} and give me JSON
{query} search results as JSON
JSON output: web search for {query}
look up {query}, results as structured data
I need search results for {query} in JSON
web search {query}, json please
give me a JSON list of results for {query}
find pages about {query} and output JSON
{query}: results in a machine-readable format
Can you return the search results for {query} as JSON?
search the web for {query}, format as json
json results for {query}
"""
    ),
    "ws.combo_urls": w(
        """
give me {n} links for {query}
{n} URLs about {query}, nothing else
search {query} and list just {n_word} addresses
top {n} links for {query}, bare URLs
what are {n_word} good links on {query}? URLs only
{query}: {n} result links
just {n_word} links please, topic is {query}
find {n} pages on {query}, addresses only
{n_word} URLs for {query}
list {n} urls matching {query}
I need {n_word} bare links on {query}
links only, {n} of them: {query}
"""
    ),
    "ws.combo_json": w(
        """
give me {n} results for {query} as JSON
{n} search hits for {query}, JSON format
search {query}, {n_word} results, structured output
JSON please: top {n} results on {query}
{query}, first {n} results, as json
I need {n_word} results about {query} in JSON
find {n} pages on {query} and output them as JSON
return {n_word} hits for {query} as a JSON list
web search {query} limited to {n} results in JSON
json, {n} results: {query}
what are the first {n} results for {query}? JSON, please
{n} results about {query}, machine-readable
"""
    ),
    "ws.budget": w(
        """
search for {query}, but keep the output under {chars} characters
{query} results, {chars} characters max
look up {query} and cut it off at {chars} characters
web search {query}, limit the output to {chars} chars
I have room for {chars} characters: results for {query}
find pages on {query} within a {chars}-character budget
short answer: search {query}, {chars} characters at most
trim the {query} search results to {chars} characters
{query}: results, no more than {chars} characters
keep the search for {query} brief, under {chars} characters
fit the results for {query} into {chars} characters
cap the {query} results at {chars} characters
"""
    ),
    # ---------------------------------------------------------------- readit
    "rd.url": w(
        """
read {url}
open {url} and show me the text
what does {url} say?
fetch the page at {url}
pull up {url}
show me the article at {url}
{url} - what's on it?
get me the contents of {url}
I'd like to read this: {url}
load {url} for me
tl;dr {url}
what is this page about: {url}
Could you open {url} and tell me what it says?
"""
    ),
    "rd.budget": w(
        """
read {url} but keep it to about {chars} characters
first {chars} characters of {url}
short version of {url}: no more than {chars} chars
open {url}, {chars} characters only
show me just the start of {url}, around {chars} characters
{url} - give me {chars} characters of it
I only need the first {chars} characters from {url}
fetch {url} and cut it at {chars} characters
limit the text from {url} to {chars} characters
skim {url}, {chars} characters is plenty
read the opening {chars} characters of {url}
Could you load {url} but stop after {chars} characters?
"""
    ),
    "rd.links": w(
        """
read {url} and keep the links
show me {url} with its hyperlinks
I need the page text and the URLs it links to: {url}
open {url}, links included
fetch {url} with all its links intact
what does {url} say, and where does it link?
read {url} but don't drop the hyperlinks
pull up {url} with link targets
{url}, with links please
get the text of {url} along with the URLs it points to
show {url} and every link in it
Could you read {url} and preserve the links?
"""
    ),
    "rd.json": w(
        """
read {url} as JSON
give me {url} in JSON form
open {url} and return the result as JSON
{url} as structured JSON
fetch {url}, json output
I need the page at {url} as a JSON object
read {url} and output JSON
get {url} in a machine-readable form
JSON version of {url}, please
pull up {url} and wrap it in JSON
what's at {url}? JSON format
return {url} as json
"""
    ),
    "rd.grep": w(
        """
where does {url} mention {pattern}?
find "{pattern}" on {url}
does {url} say anything about {pattern}?
search inside {url} for {pattern}
{url}: the part about {pattern}
show me where {pattern} comes up in {url}
look for {pattern} on the page at {url}
which lines of {url} talk about {pattern}?
I only care about {pattern} on {url}
pull the passages from {url} that mention {pattern}
what does {url} say regarding {pattern}?
find mentions of {pattern} in {url}
"""
    ),
    "rd.grep_ctx": w(
        """
where does {url} mention {pattern}? give me a couple of lines around it
find "{pattern}" on {url} with some surrounding context
{url}: the part about {pattern}, with {c} lines of context
show me where {pattern} comes up in {url}, plus the lines around it
look for {pattern} on {url} and include {c} lines either side
which lines of {url} mention {pattern}? I want context too
pull {pattern} out of {url} with {c} lines before and after
search {url} for {pattern}, with a bit of context
mentions of {pattern} in {url}, {c} lines around each
find {pattern} in {url} and show what surrounds it
what's around {pattern} on the page {url}?
{pattern} on {url}, with context please
"""
    ),
    "rd.continue": w(
        """
read {url}
open {url} and show me the text
what does {url} say?
fetch the page at {url}
pull up {url}
show me the article at {url}
let's read {url}
I'd like to go through this page: {url}
start reading {url} for me
get me the contents of {url}
load {url}
Could you open {url} for me?
"""
    ),
    "rd.continue_budget": w(
        """
read {url} {chars} characters at a time, starting now
give me the first {chars} characters of {url}
show me {url}, {chars} characters to begin with
open {url} but only the first {chars} characters
start reading {url}, {chars} characters per go
read {url} in chunks of {chars} characters; first chunk please
fetch {url}, just {chars} characters for now
let's read {url} in small pieces of {chars} characters
first {chars} characters of {url} to start
page in {chars}-character pieces: {url}
begin reading {url}, {chars} characters
read the start of {url}, about {chars} characters
"""
    ),
    # ---------------------------------------------------------------- dateit
    "dt.now_zone": w(
        """
what time is it in {zone}?
current time in {zone}
{zone} time right now
what's the date and time over in {zone}?
tell me the time in {zone}
clock check: {zone}
what time is it in {zone} at the moment?
is it morning or evening in {zone} right now?
time in {zone}?
what's the local time in {zone}?
what day is it in {zone} right now?
give me the current date and time for {zone}
"""
    ),
    "dt.now_default": w(
        """
what's today's date?
what day is it?
what's the date today?
today's date please
which day of the week is it today?
what time is it now?
current date and time?
tell me the date
what's the date and time right now
date check
what day of the week is today?
do you know today's date?
"""
    ),
    "dt.convert": w(
        """
when it's {clock} on {day} in {a}, what time is it in {b}?
convert {clock} {a} time on {day} to {b} time
my meeting is at {clock} {a} time on {day}; what's that in {b}?
{clock} in {a} on {day} is what time in {b}?
what time will it be in {b} when it's {clock} in {a} on {day}?
I'll call at {clock} {a} time on {day}. What time is that for someone in {b}?
{day}, {clock} in {a}: what's that in {b}?
translate {clock} {a} on {day} into {b} time
a webinar starts {clock} {a} time on {day}; when is that in {b}?
time zone help: {clock} {a} on {day} to {b}
what's {clock} {a} time on {day} in {b} terms?
Could you convert {clock} on {day} from {a} to {b}?
"""
    ),
    "dt.add_days": w(
        """
what's the date {n} days after {start}?
{n} days from {start}: what date is that?
what date is {n} days from {start}?
add {n} days to {start}
if I start on {start}, which day is {n} days later?
{n} days after {start}
what day will it be {n} days after {start}?
work out {start} plus {n} days
count {n} days forward from {start}
{start} + {n} days = ?
what's the date {n} days past {start}?
tell me the date that falls {n} days after {start}
"""
    ),
    "dt.add_weeks": w(
        """
what's the date {n} weeks after {start}?
{n} weeks from {start}: what date is that?
what date is {n} weeks from {start}?
add {n} weeks to {start}
if I start on {start}, what's the date {n} weeks later?
{n} weeks after {start}
which day falls {n} weeks after {start}?
{start} plus {n} weeks?
count {n} weeks forward from {start}
what will the date be {n} weeks past {start}?
a {n}-week project starting {start} ends on what date?
what's {n} weeks out from {start}?
"""
    ),
    "dt.add_months": w(
        """
what's the date {n} months after {start}?
{n} months from {start}: what date is that?
what date is {n} months from {start}?
add {n} months to {start}
when is {n} months after {start}?
{n} months after {start}
a {n}-month lease starting {start} ends when?
{start} plus {n} months?
count {n} months forward from {start}
what's the date {n} months past {start}?
which date is {n} months on from {start}?
my subscription renews {n} months after {start}; what date is that?
"""
    ),
    "dt.add_bd": w(
        """
what's the date {n} business days after {start}?
{n} working days from {start}: what date is that?
if a task takes {n} business days starting {start}, when does it end?
add {n} business days to {start}
due {n} business days after {start}: which date?
{n} working days after {start}
what date is {n} workdays from {start}?
{start} plus {n} business days?
count {n} working days forward from {start}
delivery takes {n} business days from {start}. What day does it arrive?
skip weekends: {n} days from {start}
what's {n} business days out from {start}?
"""
    ),
    "dt.add_hours": w(
        """
what time is it {n} hours after {stamp}?
{n} hours from {stamp}: what date and time is that?
add {n} hours to {stamp}
if something starts at {stamp}, when is it {n} hours later?
{n} hours after {stamp}
what will the date and time be {n} hours past {stamp}?
{stamp} plus {n} hours?
a {n}-hour job starting at {stamp} finishes when?
count {n} hours forward from {stamp}
when is {n} hours after {stamp}?
what's the clock time {n} hours on from {stamp}?
{n} hours on from {stamp}, please
"""
    ),
    "dt.sub": w(
        """
what was the date {n} {unit} before {start}?
{n} {unit} before {start}: what date?
go back {n} {unit} from {start}
what date is {n} {unit} earlier than {start}?
subtract {n} {unit} from {start}
{n} {unit} prior to {start}
which date comes {n} {unit} before {start}?
{start} minus {n} {unit}?
count back {n} {unit} from {start}
what's {n} {unit} ago, counting from {start}?
rewind {n} {unit} from {start}
tell me the date {n} {unit} before {start}
"""
    ),
    "dt.diff": w(
        """
how many days between {a} and {b}?
how long from {a} to {b}?
what's the gap between {a} and {b}?
days from {a} until {b}?
how far apart are {a} and {b}?
{a} to {b}: how many days?
count the days from {a} to {b}
how much time is there between {a} and {b}?
tell me the difference between {a} and {b}
how many days lie between {a} and {b}?
what's the span from {a} to {b}?
how many days is it from {a} to {b}?
"""
    ),
    "dt.diff_until": w(
        """
how many days until {b}?
how far away is {b}?
how long until {b}?
days remaining until {b}?
countdown to {b}: how many days?
how much time is left until {b}?
how many days from today until {b}?
{b} is how many days away?
how soon is {b}?
how many days do I have until {b}?
what's the wait until {b}?
tell me the number of days until {b}
"""
    ),
    "dt.diff_unit": w(
        """
how many {unit_word} between {a} and {b}?
what's the difference between {a} and {b} in {unit_word}?
{a} to {b}, in {unit_word}
how many {unit_word} from {a} to {b}?
express the gap from {a} to {b} in {unit_word}
give me {unit_word} between {a} and {b}
{unit_word}: {a} until {b}
how long is it from {a} to {b} in {unit_word}?
count {unit_word} from {a} to {b}
what's the span between {a} and {b}, measured in {unit_word}?
tell me the {unit_word} separating {a} and {b}
{a} → {b}: how many {unit_word}?
"""
    ),
    "dt.info": w(
        """
what day of the week is {date}?
which weekday is {date}?
what ISO week is {date} in?
what's the day of the year for {date}?
what quarter is {date} in?
tell me about the date {date}: weekday, week number
is {date} on a weekend?
what weekday does {date} fall on?
give me the calendar details for {date}
what is the week number of {date}?
{date}: what day is that?
what day will {date} be?
"""
    ),
    "dt.leap": w(
        """
is {year} a leap year?
was {year} a leap year?
does {year} have a February 29?
how many days are in {year}?
leap year check: {year}
is {year} a leap year or not?
tell me if {year} is a leap year
does February have 29 days in {year}?
{year}: leap year?
how long is February in {year}?
Can you tell me whether {year} is a leap year?
quick question, {year}, leap year?
"""
    ),
    "dt.nth": w(
        """
what's the {ordinal} {weekday} of {month_name} {year}?
date of the {ordinal} {weekday} in {month_name} {year}
when is the {ordinal} {weekday} of {month_name}, {year}?
which date is the {ordinal} {weekday} in {month_name} {year}?
{month_name} {year}: the {ordinal} {weekday} falls on what date?
find the {ordinal} {weekday} of {month_name} {year}
I need the date of the {ordinal} {weekday} in {month_name} {year}
what day of the month is the {ordinal} {weekday} in {month_name} {year}?
tell me the {ordinal} {weekday} of {month_name} {year}
our meetup is on the {ordinal} {weekday} of {month_name} {year}. Which date is that?
{ordinal} {weekday}, {month_name} {year}: date?
what date is the {ordinal} {weekday} of {month_name} {year}?
"""
    ),
    "dt.next": w(
        """
when is the next {weekday}?
what date is next {weekday}?
the next {weekday}: which date?
what's the date of the coming {weekday}?
when does {weekday} come around next?
tell me the date of next {weekday}
which date is the upcoming {weekday}?
next {weekday}?
what day of the month is next {weekday}?
give me the date for next {weekday}
the first {weekday} from today: what date?
date of the next {weekday}, please
"""
    ),
    "dt.next_from": w(
        """
the first {weekday} after {start}: what date?
what's the next {weekday} after {start}?
when is the {weekday} following {start}?
{weekday} after {start}: which date?
find the next {weekday} strictly after {start}
which date is the first {weekday} after {start}?
counting from {start}, when is the next {weekday}?
what {weekday} date comes next after {start}?
after {start}, when's the next {weekday}?
the {weekday} following {start}, please
I'm free from {start}; what's the first {weekday} after that?
tell me the date of the next {weekday} past {start}
"""
    ),
    "dt.prev": w(
        """
when was the last {weekday}?
what date was last {weekday}?
the previous {weekday}: which date?
what's the date of the most recent {weekday}?
when was {weekday} last?
tell me the date of last {weekday}
which date was the previous {weekday}?
last {weekday}?
what day of the month was last {weekday}?
give me the date for the {weekday} before today
the last {weekday} before today: what date?
date of the previous {weekday}, please
"""
    ),
    "dt.prev_from": w(
        """
the last {weekday} before {start}: what date?
what's the previous {weekday} before {start}?
when was the {weekday} preceding {start}?
{weekday} before {start}: which date?
which date is the {weekday} just before {start}?
counting back from {start}, when was the last {weekday}?
what {weekday} date came right before {start}?
before {start}, when was the previous {weekday}?
the {weekday} preceding {start}, please
I'm looking back from {start}; what was the last {weekday} before that?
tell me the date of the {weekday} prior to {start}
find the most recent {weekday} strictly before {start}
"""
    ),
    "dt.unix_date": w(
        """
unix timestamp for {date}
what's the epoch time of {date} in UTC?
convert {date} to unix seconds
epoch seconds for {date}, UTC
give me the unix time for {date}
how many seconds since 1970 is {date} UTC?
unix time of {date} (UTC)
what's the epoch value for {date}?
turn {date} into a unix timestamp
timestamp for midnight UTC on {date}
{date} as epoch seconds
tell me the unix timestamp of {date} in UTC
"""
    ),
    "dt.unix_ts": w(
        """
what date is unix time {ts}?
convert epoch {ts} to a date
what time does the timestamp {ts} correspond to?
turn {ts} into a readable date in {zone}
unix {ts}: what's that in {zone}?
what is epoch {ts} in {zone} time?
decode the timestamp {ts} for {zone}
{ts} seconds since 1970 is what date in {zone}?
translate unix time {ts} into {zone} time
what moment is {ts}, shown in {zone}?
read this timestamp for me, in {zone}: {ts}
epoch {ts} → {zone} date and time?
"""
    ),
    "dt.zones": w(
        """
what's the time zone for {city}?
find the zone name for {city}
which time zone is {city} in?
look up the UTC offset of {city}
what's the zone identifier for {city}?
what offset does {city} use?
zone name for {city}, please
what's {city}'s time zone called?
tell me the time zone and offset for {city}
which zone does {city} belong to?
UTC offset for {city}?
is there a time zone entry for {city}?
"""
    ),
    # ---------------------------------------------------------------- memit
    "mm.add": w(
        """
remember this: {text}
save a note: {text}
note to self: {text}
write this down: {text}
jot this down: {text}
keep this in my notes: {text}
add a note saying "{text}"
please save "{text}"
make a note of this: {text}
store this for later: {text}
don't let me forget: {text}
put this in my notes: {text}
"""
    ),
    "mm.add_tag": w(
        """
save this under {tag}: {text}
add a note tagged {tag}: {text}
{text} - file that under {tag}
note, tag {tag}: {text}
remember this and tag it {tag}: {text}
make a {tag} note: {text}
jot down "{text}" with the tag {tag}
store this in my {tag} notes: {text}
please save this note and label it {tag}: {text}
tag it {tag} and save: {text}
new note for {tag}: {text}
keep this one under {tag}: {text}
"""
    ),
    "mm.add_about": w(
        """
note about {about}: {text}
make a note regarding {about}: {text}
save this, it's about {about}: {text}
remember for {about}: {text}
jot down something on {about}: {text}
add a note on {about}: {text}
{text} (this is about {about})
file under the subject {about}: {text}
note, subject {about}: {text}
store this note about {about}: {text}
write this down about {about}: {text}
{about}: {text}. Save that as a note.
"""
    ),
    "mm.add_both": w(
        """
save a {tag} note about {about}: {text}
note about {about}, tagged {tag}: {text}
remember this about {about} and tag it {tag}: {text}
add a note on {about} under {tag}: {text}
tag {tag}, subject {about}: {text}
{text} - subject {about}, tag {tag}
make a note regarding {about}, label it {tag}: {text}
store under {tag}, concerning {about}: {text}
jot down for {about} (tag: {tag}): {text}
new {tag} note on {about}: {text}
please save this: {text}. It's about {about} and belongs under {tag}.
write this down, about {about}, with the tag {tag}: {text}
"""
    ),
    "mm.find": w(
        """
what did I save about {key}?
find my notes on {key}
do I have anything about {key}?
look up {key} in my notes
what do my notes say about {key}?
recall: {key}
search my notes for {key}
did I write something down about {key}?
any notes mentioning {key}?
what do I know about {key}, from my notes?
check my notes for {key}
pull up what I saved on {key}
"""
    ),
    "mm.find_since": w(
        """
what did I save about {key} in the last {span}?
notes on {key} from the past {span}
anything about {key} that I saved within {span}?
find my {key} notes, only from the last {span}
search recent notes (last {span}) for {key}
look up {key} in notes newer than {span}
did I write about {key} in the past {span}?
{key} notes from the last {span}, please
check my notes from the last {span} for {key}
only notes less than {span} old: {key}
what did I note on {key} over the past {span}?
recent notes about {key}, going back {span}
"""
    ),
    "mm.list": w(
        """
list my notes
show me everything I've saved
what notes do I have?
show my recent notes
list all my notes
read me back my notes
what's in my notes?
show me my notes, newest first
let me see my saved notes
display all notes
what have I saved so far?
give me a list of my notes
"""
    ),
    "mm.list_tag": w(
        """
show notes tagged {tag}
list everything under {tag}
what's in my {tag} notes?
my {tag} notes, please
show me the notes I filed under {tag}
which notes carry the tag {tag}?
list the {tag} notes
pull up everything tagged {tag}
any {tag} notes?
display notes with the {tag} tag
what did I save under {tag}?
read me my {tag} notes
"""
    ),
    "mm.list_limit": w(
        """
show my last {n} notes
the {n} most recent notes
list just {n_word} notes
give me my {n} newest notes
only the latest {n} notes, please
show {n_word} recent notes
what are my {n} latest notes?
top {n} notes by recency
I only want to see {n_word} notes
list {n} of my notes, newest first
a quick look at my last {n} notes
show no more than {n_word} notes
"""
    ),
    "mm.list_about": w(
        """
what notes do I have about {about}?
list notes concerning {about}
show everything I saved about {about}
notes with the subject {about}
all notes regarding {about}, please
what have I noted on {about}?
pull up my notes on {about}
display notes filed about {about}
anything I saved on {about}?
my notes about {about}
list the notes for {about}
show what I wrote about {about}
"""
    ),
    "mm.show": w(
        """
show note {id}
open note number {id}
read me note #{id}
what does note {id} say?
display note {id} in full
let me see note {id}
note {id}, please
pull up note {id}
what's in note {id}?
give me the full text of note {id}
I want to read note {id}
look at note {id} for me
"""
    ),
    "mm.update": w(
        """
change note {id} to say: {text}
update note {id}: {text}
rewrite note {id} as: {text}
replace the text of note {id} with: {text}
edit note {id} so it reads "{text}"
note {id} should now say: {text}
fix note {id}, new text: {text}
overwrite note {id} with: {text}
correct note {id}: {text}
modify note {id} to: {text}
set the text of note {id} to "{text}"
note {id} is out of date; make it say: {text}
"""
    ),
    "mm.update_tag": w(
        """
retag note {id} as {tags_text}
set the tags of note {id} to {tags_text}
change the tags on note {id} to {tags_text}
mark note {id} with {tags_text}
note {id} should be filed under {tags_text}
relabel note {id}: {tags_text}
swap the tags on note {id} for {tags_text}
put note {id} under {tags_text}
update note {id}'s tags to {tags_text}
tag note {id} as {tags_text} instead
move note {id} to {tags_text}
note {id}: new tags are {tags_text}
"""
    ),
    "mm.forget": w(
        """
delete note {id}
forget note {id}
remove note number {id}
drop note {id}
erase note {id} from my notes
get rid of note {id}
please delete note #{id}
I don't need note {id} anymore
trash note {id}
note {id} can go
clear out note {id}
wipe note {id}
"""
    ),
    "mm.tags": w(
        """
what tags do I use?
list my tags
show all note tags with counts
which tags exist in my notes?
what are my note tags?
give me every tag and how often I used it
tag overview, please
which labels have I put on notes?
display my tags
how many notes carry each tag?
what categories do my notes fall into?
show me my tag list
"""
    ),
    "mm.stats": w(
        """
how many notes do I have?
give me stats on my notes
how big is my note collection?
when did I last save a note?
what's the size of my notebook?
note count please
tell me how many notes are saved
how much have I saved in my notes?
summarize my notes database
number of notes?
what are my note statistics?
how many notes and tags are there?
"""
    ),
    # ---------------------------------------------------------------- chains
    "ch.ft_read": w(
        """
read the top story about {topic}
open the first {topic} headline and show me the article
find the latest {topic} news and read it
get me the full text of the newest {topic} story
what's the newest {topic} story, and what does it say?
pull up the top {topic} article and read it to me
find me a current {topic} story and read it
read the most recent article about {topic}
open whatever the first {topic} headline links to
catch me up on {topic}: read the lead story
{topic} news: read the first item through
look up the latest {topic} headline, then open it
"""
    ),
    "ch.ws_read": w(
        """
find a page about {query} and read it
search for {query} and open the top result
look up {query} and show me the first page you find
find the best page on {query} and tell me what it says
search {query}, then read the first hit
open the top search result for {query}
google {query} and read me the first page
read whatever comes first when you search for {query}
get me the text of the top result for {query}
I want to read the first page about {query}
search for {query}, open the best result and summarize it
find one good page on {query} and read it
"""
    ),
    "ch.ws_read_nth": w(
        """
search for {query} and read the {ordinal} result
look up {query}, then open result number {n}
find pages on {query} and read the {ordinal} one
the {ordinal} search result for {query}: what does it say?
open the {ordinal} hit for {query}
search {query}; I want to read the {ordinal} page
read result {n} when you search for {query}
get me the text of the {ordinal} result for {query}
search for {query} and pull up the {ordinal} one
among the results for {query}, read the {ordinal}
show me what the {ordinal} result for {query} says
look up {query} and read the {ordinal} link
"""
    ),
    "ch.read_save": w(
        """
read {url} and save its title as a note tagged {tag}
open {url}, then note down the headline under {tag}
save the title of {url} in my notes with the tag {tag}
read {url}, then remember its title (tag {tag})
what's the headline at {url}? save it as a {tag} note
file the title of {url} under {tag} in my notes
open {url} and store the page title as a note, tag {tag}
read this and save its title with the tag {tag}: {url}
note the title of {url} in my {tag} notes
bookmark {url}: save the page title as a note labelled {tag}
fetch {url} and keep its title in my notes under {tag}
look at {url} and write the title into a {tag} note
"""
    ),
    "ch.note_days": w(
        """
how many days until the {key} thing in my notes?
how long until my {key}? it's in my notes
check my notes for {key} and tell me how many days away it is
my notes mention a {key} date; how many days from today is that?
days left until the {key} date I saved?
find my {key} note and count the days from today
when is my {key} due, and how many days is that from now?
look up {key} in my notes and tell me how far off it is in days
how soon is the {key} date in my notes?
what's the countdown for my {key} note?
I saved a {key} date; how many days from today is it?
use my {key} note to work out the days remaining
"""
    ),
    "ch.note_weekday": w(
        """
what weekday is the date in my {key} note?
which day of the week is my {key} date?
look up my {key} note and tell me the weekday
my {key} note has a date; what day of the week is it?
find my {key} note, then give me the weekday of that date
is the {key} date in my notes on a weekend?
check my {key} note: what weekday does it fall on?
what day of the week did I note for {key}?
the date in my {key} note: which weekday?
open my {key} note and tell me what weekday that date is
what day is the {key} thing in my notes?
which weekday is my {key} note about?
"""
    ),
    "ch.note_before": w(
        """
what's the date a week before the {key} date in my notes?
find my {key} note and give me the date one week earlier
{key} is in my notes; what date is a week before it?
one week ahead of the {key} date: what date is that?
what date is seven days before my {key} date?
look up my {key} note and count back a week from its date
a week before my {key} date, what day is that?
find the date in my {key} note and subtract a week
what's one week earlier than the date I saved for {key}?
my {key} note has a date; what date is a week prior?
remind me what date falls a week before the {key} one in my notes
the date seven days before the {key} date in my notes?
"""
    ),
    "ch.find_forget": w(
        """
delete the note about {key}
forget my {key} note
remove the note that mentions {key}
get rid of my note on {key}
erase whatever I saved about {key}
I don't need the {key} note anymore, drop it
find my note about {key} and delete it
clear out the {key} note
trash the note about {key}
the {key} note can go
wipe my {key} note
please remove the note about {key}
"""
    ),
    "ch.find_show": w(
        """
open the note about {key} in full
show me the whole {key} note
find my {key} note and display it completely
I want the full text of my note on {key}
pull up the {key} note and show it in full
read me the complete note about {key}
find the note on {key} and open it
show my {key} note from start to finish
look up {key} and then open that note
give me everything in my {key} note
display the entire note about {key}
open up my note that mentions {key}
"""
    ),
    "ch.find_update": w(
        """
change the note about {key} to say: {text}
update my {key} note: {text}
rewrite the note on {key} as: {text}
my {key} note is out of date; make it say: {text}
replace the text of my {key} note with: {text}
find the {key} note and change it to "{text}"
edit the note about {key} so it reads: {text}
overwrite my {key} note with: {text}
correct the note on {key}: {text}
the {key} note should now say: {text}
modify my note on {key}: {text}
fix the {key} note, new text: {text}
"""
    ),
    # ---------------------------------------------------------------- recovering
    "rc.read_gone": w(
        """
read {url}
open {url} and show me the text
what does {url} say?
fetch the page at {url}
pull up {url}
show me the article at {url}
get me the contents of {url}
I'd like to read this: {url}
load {url} for me
what is this page about: {url}
Could you open {url} and tell me what it says?
can you check {url}?
"""
    ),
    "rc.search_empty": w(
        """
search the web for {query}
look up {query}
find pages about {query}
web search: {query}
can you find something on {query}?
I'm looking for information on {query}
find me articles on {query}
dig up some info on {query}
Please search for {query}.
what can you find online about {query}
search: {query}
need web results for {query}
"""
    ),
    "rc.topic_empty": w(
        """
what's the latest on {topic}?
any news about {topic}?
{topic} headlines please
show me what's trending in {topic}
Find me current stories about {topic}.
give me the news on {topic}
catch me up on {topic}
fresh {topic} news, if there is any
newest items about {topic}
top stories on {topic} today
what are people reading about {topic} right now
I want to catch up on {topic}
"""
    ),
    "rc.note_missing": w(
        """
show note {id}
open note number {id}
what does note {id} say?
let me see note {id}
note {id}, please
pull up note {id}
read me note #{id}
display note {id} in full
what's in note {id}?
I want to read note {id}
look at note {id} for me
give me the full text of note {id}
"""
    ),
    "rc.forget_missing": w(
        """
delete note {id}
forget note {id}
remove note number {id}
drop note {id}
get rid of note {id}
please delete note #{id}
I don't need note {id} anymore
trash note {id}
clear out note {id}
erase note {id} from my notes
wipe note {id}
note {id} can go
"""
    ),
    "rc.find_none": w(
        """
what did I save about {key}?
find my notes on {key}
do I have anything about {key}?
look up {key} in my notes
what do my notes say about {key}?
search my notes for {key}
did I write something down about {key}?
any notes mentioning {key}?
check my notes for {key}
pull up what I saved on {key}
what do I know about {key}, from my notes?
recall: {key}
"""
    ),
}

CONTINUE_TEXT = w(
    """
go on
next part
keep going
continue
more please
and the rest?
carry on
what comes next?
keep reading
show me the next part
go ahead and continue
I'd like the next section
and then?
please continue from there
"""
)

DECOR_PREFIX = [
    "",
    "",
    "",
    "please ",
    "hey, ",
    "quick one: ",
    "hi, ",
    "um, ",
    "ok so ",
]
DECOR_SUFFIX = ["", "", "", "", " thanks", " please", " :)", " when you can", " asap", " thx"]
