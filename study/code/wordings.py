"""Everyday ways of asking for each option, for the coverage supplement (supplement.py).

Each list holds 20 or more distinct wordings of ONE option's meaning, none of them using the flag's own name. A request is
composed from a task core ("read {url}"), one or two of these wordings and a carrier sentence (CARRIERS), so the model sees
every option asked for in many forms. Slots in braces are filled by the option's builder."""


def w(text: str) -> list[str]:
    return [t.strip() for t in text.strip().split("\n") if t.strip()]


WORDINGS: dict[str, list[str]] = {
    # how many items ({n})
    "count": w(
        """
just {n} of them
only {n}
the first {n}
the top {n}
{n} results is plenty
give me {n}
a maximum of {n} items
no more than {n} entries
restrict it to {n}
cut it down to {n}
{n} at most
keep it to {n}
I only want {n}
show {n} items
stop after {n} items
{n} tops
a short list of {n}
nothing beyond the first {n}
{n}, no more
just a handful: {n}
return {n} entries
{n} will do
bring back only {n}
trim the list to {n}
"""
    ),
    # a character budget ({n})
    "cap": w(
        """
at most {n} characters
no more than {n} characters
stop at {n} characters
{n} characters tops
trim it to {n} characters
keep it under {n} characters
a budget of {n} characters
cut it off after {n} characters
{n} characters maximum
no longer than {n} characters
only the first {n} characters of output
shorten it to {n} characters
limit the output to {n} characters
within {n} characters
I have room for {n} characters
cap the length at {n} characters
{n} chars is all I can take
nothing past {n} characters
fit it into {n} characters
{n} characters should do
"""
    ),
    # only the first part skipped ({n} characters into a page)
    "offset_chars": w(
        """
pick up at character {n}
skip the first {n} characters
carry on from character {n}
start {n} characters in
begin at character {n}
jump ahead {n} characters
leave out the first {n} characters
resume at character {n}
start reading from character {n}
from character {n} onward
begin {n} characters into the text
ignore the first {n} characters
continue from {n} characters in
the part that starts at character {n}
skip ahead to character {n}
don't show the first {n} characters
start the text at position {n}
go {n} characters past the beginning
pick the text up at {n} characters
move {n} characters into the page first
the text after the first {n} characters
begin from character number {n}
"""
    ),
    # skip items ({n} items, notes, matches)
    "offset_items": w(
        """
skip the first {n}
start after the first {n}
leave out the first {n}
begin with number {m}
pass over the first {n}
ignore the first {n} entries
not the first {n}
from number {m} onward
drop the first {n}
jump past the first {n}
starting after {n} entries
the ones after the first {n}
move {n} entries down the list first
don't include the first {n}
page two: skip {n}
begin {n} entries in
omit the first {n}
the rest after the first {n}
start from entry {m}
step over the first {n}
the next ones, after the first {n}
"""
    ),
    # news newer than a span ({span})
    "hours": w(
        """
from the last {span}
published within the past {span}
nothing older than {span}
only items newer than {span}
from the past {span} only
within {span}
no older than {span}
the freshest, within {span}
stories from the last {span}
recent ones only, at most {span} old
posted in the past {span}
skip anything older than {span}
only what came out in the last {span}
nothing from before the last {span}
newer than {span}
just the last {span} of news
items up to {span} old
only things from the past {span}
limited to the last {span}
that appeared in the last {span}
"""
    ),
    # notes newer than a span ({span})
    "since": w(
        """
saved in the last {span}
from the past {span}
newer than {span}
only notes from the last {span}
nothing older than {span}
written within {span}
from the previous {span}
added in the past {span}
only recent ones, up to {span} old
that I saved during the last {span}
no older than {span}
from the last {span} only
created within {span}
limited to the past {span}
skip anything older than {span}
the ones from the last {span}
notes less than {span} old
only from the past {span}
within the last {span}
restricted to the last {span}
"""
    ),
    # the links only
    "urls": w(
        """
just the addresses
no titles, only where they point
URLs and nothing else
only the links
bare links, please
just the web addresses
skip the headlines, give me the addresses
the links on their own
only the URLs, one per line
nothing but links
addresses only
strip everything except the URLs
a plain list of URLs
I only need where they lead
no text, just the links
just the URLs, no titles or sources
leave out the titles, keep the addresses
only the web links
list the addresses only
just the pointers, no descriptions
a column of links and nothing more
give me only the hyperlinks themselves
"""
    ),
    "markdown": w(
        """
as clickable titled entries I can paste into my notes app
formatted for pasting into a README
each as a [title](address) entry
bracket-and-parenthesis style, one per line
as a list of titled hyperlinks in wiki syntax
ready to paste into a docs page
as bulleted-style entries with the title as link text
in the lightweight markup people use on GitHub
formatted like [text](url) lines
as a numbered list of link-syntax entries
set out the way a README would list them
each title wrapped as a hyperlink with the source after a dash
in plain-text link syntax
as a pasteable list of linked headlines
the way a changelog lists references
in the writing format that renders links from brackets
so each headline is a live link when pasted
as lines with the title in square brackets and the address in round ones
formatted as titled references for a document
in the syntax that turns into hyperlinks when rendered
"""
    ),
    "json": w(
        """
as structured data
in a machine-readable form
so a script can parse it
in a format my program can read
as a data object I can load
in braces-and-brackets data form
as an array of records
as parseable data
nothing but structured output
as records with named fields
in the interchange format programs use
so I can feed it to another tool
as key-value data
as a document a parser accepts
output the structured form
as nested data, not prose
in a form that code can read directly
as records, not sentences
as a data payload
give me the data form of it
"""
    ),
    # context lines/paragraphs around a match ({c})
    "ctx": w(
        """
with {c} lines either side
plus the {c} paragraphs around it
with {c} paragraphs of context
and {c} paragraphs before and after
include {c} paragraphs on each side
showing {c} paragraphs around each match
with {c} paragraphs either side of every hit
and the {c} neighbouring paragraphs
along with {c} paragraphs of surroundings
{c} paragraphs of context please
with {c} paragraphs on both sides
and what comes {c} paragraphs before and after
each with {c} paragraphs around it
bring {c} paragraphs on either side
keep {c} paragraphs around every match
plus {c} paragraphs of what surrounds it
including {c} paragraphs above and below
and {c} paragraphs of the text near it
with a margin of {c} paragraphs
padded with {c} paragraphs each way
"""
    ),
    "ctx0": w(
        """
with no surrounding paragraphs
just the matching paragraph, nothing around it
without any context
only the paragraph that matches
no neighbouring paragraphs
exactly the matching paragraphs and no more
leave out the surroundings
nothing before or after the match
with zero paragraphs of context
only the hits themselves
skip the context
bare matches, no padding
no extra paragraphs around them
just the matches
don't add the paragraphs next to them
the matching paragraph alone
no paragraphs on either side
strictly the matching paragraphs
without the lines around them
matches only, no surroundings
"""
    ),
    "case": w(
        """
match the capitalisation exactly
capital-sensitive
respect upper and lower letters
exact capitals only
treat capital letters as significant
the capitalisation has to match
don't ignore capitals
with the capitals exactly as written
distinguish capitals from lowercase
uppercase and lowercase are different
only if the letters are in that exact form
matching capitals strictly
be strict about capital letters
the same capitals as I typed
do not fold the capitals
exactly that spelling of the capitals
a capital-exact search
caps matter here
only the exact capitalisation
no capital folding
"""
    ),
    "links": w(
        """
keep the hyperlinks
with the hyperlinks in it
don't strip the hyperlinks
and where each hyperlink points
with its hyperlinks intact
leaving the hyperlinks in place
and keep every hyperlink target
including the addresses it points to
keeping the clickable references
along with the addresses it refers to
keep the clickable bits
don't drop the hrefs
with destinations shown
and show me the anchors inside
preserving the references
with each reference's address kept
the references must stay
and the outgoing hyperlinks in the text
with the anchors preserved
including where each reference goes
"""
    ),
    # grep a single phrase ({pat})
    "grep": w(
        """
find where it mentions {pat}
only the paragraphs about {pat}
just the parts that say {pat}
show only where {pat} comes up
pull out the passages with {pat}
only what it says about {pat}
the paragraphs containing {pat}
look for {pat} inside it
search the page for {pat}
the bits that mention {pat}
filter it down to {pat}
only the places that talk about {pat}
where does it say {pat}
every paragraph with {pat} in it
locate {pat} in the text
show me the {pat} parts
the passages on {pat}
just the lines about {pat}
the parts of the page that name {pat}
whatever it says on {pat}
"""
    ),
    # grep alternation ({a} or {b})
    "grep_alt": w(
        """
mentioning either {a} or {b}
the paragraphs about {a} or {b}
anything that says {a} or {b}
where it names {a} or {b}
the parts with {a} or with {b}
find passages on {a} or {b}
look for either {a} or {b}
paragraphs containing {a} or {b}
show where {a} or {b} comes up
whichever mentions {a} or {b}
the bits about {a}, or about {b}
every place with {a} or {b}
either of {a} and {b}
pull out the {a} or {b} passages
search for {a} or {b}
the passages that name {a} or {b}
only parts that talk about {a} or {b}
filter for {a} or {b}
paragraphs that include {a} or {b}
hits for {a} as well as {b}
"""
    ),
    # a time zone ({zone})
    # a reference date for next/prev ({d})
    "from_date": w(
        """
counting from {d}
starting from {d}
using {d} as the starting point
with {d} as the reference date
relative to {d}
taking {d} as today
as of {d}
measured from {d}
from {d} onward
standing on {d}
with {d} as the day to count from
beginning at {d}
reckoned from {d}
treating {d} as the current date
looking from {d}
with {d} as the anchor
as seen on {d}
if today were {d}
pivoting on {d}
from the vantage of {d}
"""
    ),
    "tz": w(
        """
in {zone} time
as it is in {zone}
for {zone}
shown in {zone} time
according to the clock in {zone}
using {zone} time
as seen from {zone}
the way {zone} sees it
in the {zone} zone
local to {zone}
with {zone} as the time zone
reckoned in {zone}
by {zone} time
for someone in {zone}
on {zone} time
expressed in {zone} time
in terms of {zone}
as the {zone} calendar has it
over in {zone}
using the {zone} zone
"""
    ),
    # convert between zones ({a}, {b})
    "convert": w(
        """
from {a} time to {b} time
out of {a} and into {b}
the {a} reading, shown in {b}
starting in {a}, ending in {b}
as {a} time, told in {b} time
what that is in {b} when it starts in {a}
given in {a}, wanted in {b}
the {a} time expressed for {b}
from the {a} zone to the {b} zone
a {a} time converted for {b}
moving it from {a} over to {b}
{a} to {b}
when it's that time in {a}, the time in {b}
translate {a} time into {b} time
re-expressed in {b}, originally {a}
my {a} time, for a friend in {b}
as read in {a} and shown in {b}
taking {a} as the source and {b} as the target
for a call between {a} and {b}, from the {a} side
switch it from {a} to {b}
"""
    ),
    # a diff unit ({unit_word})
    "unit": w(
        """
in {unit_word}
measured in {unit_word}
counted in {unit_word}
expressed as {unit_word}
the answer in {unit_word}
using {unit_word} for the measure
give it as {unit_word}
as a number of {unit_word}
stated in {unit_word}
I want {unit_word}
tell me in {unit_word}
{unit_word}, please
in terms of {unit_word}
reckoned in {unit_word}
converted to {unit_word}
as {unit_word} rather than anything else
the gap in {unit_word}
show it in {unit_word}
given as {unit_word}
reported as {unit_word}
"""
    ),
    "tag": w(
        """
filed under {tag}
labelled {tag}
that carry the label {tag}
marked {tag}
in the {tag} category
with the label {tag}
the {tag} ones
that I filed as {tag}
from my {tag} pile
which are labelled {tag}
belonging to {tag}
within the {tag} group
that are marked as {tag}
only the {tag}-labelled ones
sorted into {tag}
the notes labelled {tag}
under the {tag} heading
in my {tag} folder
classified as {tag}
that fall under {tag}
"""
    ),
    "about": w(
        """
concerning {about}
regarding {about}
on the topic of {about}
relating to {about}
pertaining to {about}
covering {about}
dealing with {about}
touching on {about}
in connection with {about}
with respect to {about}
in reference to {about}
in the matter of {about}
that discuss {about}
over {about}
on {about}
for {about}
as to {about}
whose topic is {about}
that mention {about} as their topic
filed under the name {about}
"""
    ),
    "searxng": w(
        """
use my search server at {url}
through the search instance at {url}
via the metasearch at {url}
ask the search engine I run at {url}
go through my own search instance, {url}
with my private search at {url}
use the instance at {url} first
send it to the search server {url}
the search box I host is at {url}
query my own instance, {url}, first
starting with the metasearch at {url}
try {url} as the search engine first
from the self-hosted search at {url}
using the search service {url}
prefer the instance at {url}
route it through {url}
my own search engine lives at {url}; use it
use the search endpoint {url}
by way of the search host {url}
let {url} do the searching first
"""
    ),
    "help": w(
        """
how do I use it?
show me the usage
what options does it take?
list its flags
what are all its options?
remind me how to call it
print the usage text
show its built-in manual
what does the usage line say?
what can it do, option by option?
I forgot the syntax
show me the manual page
give me its option list
how is it called, and with what flags?
display the usage summary
what arguments does it accept?
tell me its usage
let me see its command-line manual
how do I run it?
what switches does it have?
"""
    ),
}

# Carrier sentences: {core} is the task ("read {url}"), {opt} the option wording(s); {Core}/{Opt} are capitalised.
CARRIERS = w(
    """
{core}, {opt}
{Opt}: {core}
{Core}. {Opt}.
{Core} - {opt}
Please {core}, {opt}
{Core} ({opt})
I need this: {core}, {opt}
Quick one, {core}; {opt}
{Opt}, {core}
Could you {core}? {Opt}, please
{Core}; and one more thing: {opt}
{Core}. Also, {opt}.
Hey, {core}, {opt}, thanks
{Core}, {opt}, if you can
{Opt} - {core}
{Core}, and {opt}
When you {core}, keep this in mind: {opt}
{Core} for me, {opt}
Can you {core}, {opt}?
Task: {core}. Detail: {opt}.
"""
)
