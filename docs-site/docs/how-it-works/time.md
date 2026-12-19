# Time in text

At the end of this page you can read the time expressions in a message (deadlines, clock times, relative days, Swahili and Hausa time), see when arche is unsure and why, and add a language model for what the rules miss without letting it write a date.

```python
from datetime import datetime

from arche.time import extract_times

anchor = datetime(2026, 11, 25, 9, 0)   # when the message was written: a Wednesday morning
text = ("Deliver by Friday 5pm, please. If that fails, any time next week; "
        "invoices are due 30 days after delivery.")
for m in extract_times(text, anchor=anchor):
    print(f"{m.text!r:26} {m.type:9} {m.value!s:17} {m.mod!s:13} {m.start} -> {m.end}")
```

```text
'by Friday 5pm'            datetime  2026-11-27T17:00  ON_OR_BEFORE  2026-11-27T17:00 -> 2026-11-27T17:01
'next week'                date      2026-W49          None          2026-11-30 -> 2026-12-07
'30 days after delivery'   date      None              ON_OR_BEFORE  None -> None
```

Each expression comes back as a `TimeMention`: its words and `span`, a `type`, a TIMEX3-style `value`, the interval it covers (`start` inclusive, `end` exclusive), and `mod` when it is a limit rather than a moment. "30 days after delivery" has no date because the text gives none for the delivery; it keeps `offset={"days": 30}` and `relative_to="event:delivery"`.

A limit written between a day and its time belongs to that day: "next tomorrow b4 5pm" is one mention, the day after tomorrow at 17:00 with `BEFORE`, and so are "tomorrow until 6pm", "Friday latest 4pm" and "Friday no later than 4pm". A day written after the time stays apart ("open 9am until Friday").

`arche.time` is **experimental**. Its first version was scored once on a sealed set of 200 texts: 86% of expressions found and 75% resolved exactly, against pass marks of 90%. The current rules were scored once on a second sealed set of 299 texts (December 2026) and did not pass either: 84% of expressions found and 78% of those resolved exactly, against pass marks of 90%. A check of that set's answers also fell short (10 of 15 blind answers matched at first, 12 needed), so read the numbers as approximate. Most Yoruba and Hausa is not read, and a clock time whose day was given in an earlier sentence is placed on the anchor's day. See [How arche improves a match](improving-a-match.md).

## No anchor, no date

"Tomorrow" means nothing until you say when the text was written. Without `anchor=`, a relative expression keeps its offset and gets no date. arche never assumes the text was written today.

```python
for m in extract_times("See you tomorrow, in 3 days at the latest."):
    print(m.text, "|", m.value, m.offset, m.relative_to)
```

```text
tomorrow | None {'days': 1} anchor
in 3 days | None {'days': 3} anchor
```

## Ambiguity is said, not hidden

An hour with no word for morning or evening, a numeric date that is a real day both ways round, "next Friday": each comes back with `ambiguous=True` and every reading in `alternatives`. `start` and `end` hold the first, which is the more likely one.

```python
m = extract_times("Call me at 8.", anchor=anchor)[0]
print(m.ambiguous, [start for start, _ in m.alternatives])

for jurisdiction in (None, "US"):
    m = extract_times("We will meet on 3/12 at the depot.", anchor=anchor,
                      jurisdiction=jurisdiction)[0]
    print(jurisdiction, m.value, [start for start, _ in m.alternatives])
```

```text
True ['2026-11-25T20:00', '2026-11-25T08:00']
None 2026-12-03 ['2026-12-03', '2027-03-12']
US 2027-03-12 ['2027-03-12', '2026-12-03']
```

`jurisdiction="US"` reads 3/12 as March 12, and every other value as December 3. The tense of the sentence also orders the readings: in a sentence about the past, the reading that has already happened comes first. Show an ambiguous reading to a person as ambiguous.

## Languages and local usage

Swahili time counts from sunrise, so `saa mbili asubuhi` (the second hour of the morning) is 08:00 and `saa nne usiku` is 22:00. Nigerian `next tomorrow` is the day after tomorrow. Hausa (`gobe da safe`, tomorrow morning) is recognised by its function words, and Yoruba and Hausa day words written without tone marks are read when you pass `language="yo"` or `"ha"`.

```python
for text in ["Tutaonana saa mbili asubuhi kesho.", "Mzigo utafika saa nne usiku.",
             "I will come next tomorrow.", "Za mu hadu gobe da safe."]:
    for m in extract_times(text, anchor=anchor):
        print(f"{m.text!r:26} {m.value:17} {m.language}")
```

```text
'saa mbili asubuhi kesho'  2026-11-26T08:00  sw
'saa nne usiku'            2026-11-25T22:00  sw
'next tomorrow'            2026-11-27        pcm
'gobe da safe'             2026-11-26TMO     ha
```

`TMO` in a value is TIMEX3 for morning: the day is known, the hour is not.

## Business days, ranges and repeats

Business days skip `weekend` (Saturday and Sunday by default) and the dates in `holidays`. arche ships no holiday calendar, so pass the one that applies.

```python
for m in extract_times("Refunds take 5 business days from today.", anchor=anchor,
                       holidays=["2026-11-27"]):
    print(m.text, "|", m.value)
for m in extract_times("Open Monday to Friday 8-5, and every Saturday.", anchor=anchor):
    print(m.text, "|", m.type, m.value)
```

```text
5 business days from today | 2026-12-03
Monday to Friday 8-5 | range 2026-11-30T08:00/2026-12-04T17:00
every Saturday | set XXXX-WXX-6
```

With Friday 27 November a holiday, the fifth business day after Wednesday 25 November is Thursday 3 December.

Days with their hours ("Monday to Friday 8-5", "Mon-Fri 8am-5pm", "Friday from 8am to 5pm") are one range: `start` is the first day at the opening time and `end` the last day at the closing time. Over several days the hours hold on each day, so read the days from the dates and the hours from the times; the mention does not mean the shop stays open overnight.

A repeat keeps its time of day in its value, TIMEX3 style: "every Saturday morning" is `XXXX-WXX-6TMO`, "daily at 6pm" `XXXX-XX-XXT18:00`, "every weekday 8-5" `XXXX-WXX-WDT08:00/XXXX-WXX-WDT17:00`. A repeat has no date, so an hour with no word for morning or evening cannot show both readings: it reads as the afternoon from 1 to 6 and the morning from 7 to 12, at confidence 0.6. Days listed after a repeat repeat too, and a time after the last one holds for each: "every Tuesday and Thursday at 3pm" is two mentions, `XXXX-WXX-2T15:00` and `XXXX-WXX-4T15:00`, each with its own span.

## Adding a language model

`propose=` adds a model for the expressions the rules miss or read only in part. It takes any callable from chat messages to the model's text, or an `arche.llm.LLMConfig`. The rules run first and the model is shown what they found.

**The model never writes a date.** It answers in a closed form that points at the text: the verbatim span, the numbers in it, a weekday or month, and the words that set the part of the day or a limit. The rules check that every number and word is written in the span and every cue sits next to it, read the cues with their own tables, and compute the date from the anchor. Below, a stand-in model makes one good proposal and one it has no right to:

```python
import json

def model(messages):
    return json.dumps([
        {"text": "tonight around eight", "day": {"days_from_anchor": 0},
         "clock": {"hour": 8}, "part_cue": "tonight", "mark_cue": "around"},
        {"text": "around eight", "clock": {"hour": 20}},
    ])

text = "Bring the cold box tonight around eight."
print([m.text for m in extract_times(text, anchor=anchor)])
found = extract_times(text, anchor=anchor, propose=model)
print([(m.text, m.value, m.mod) for m in found])
print(found.proposal.violations)
```

```text
['tonight']
[('tonight around eight', '2026-11-25T20:00', 'APPROX')]
["proposal[1] ('around eight'): hour 20 is not written in the span"]
```

The rules read only "tonight". The first proposal completes it: the hour is written ("eight"), "tonight" says evening, and "around" is in the rules' own table as `APPROX`. The second is dropped, because the text never says 20. What else holds:

- The rules' own mentions stand. A proposal is added where they found nothing, or completes one mention with a clock time it lacked, on the same day; any other overlap is recorded in `found.proposal.superseded` and ignored.
- A cue that fails (a word for evening that is not next to the span, a limit word the rules do not read as one) is removed and recorded in `found.proposal.downgrades`. A clock time with no supported word for morning or evening keeps both readings.
- A model's reading carries confidence 0.6, below every rule reading.
- The anchor is never sent to the model. `found.proposal.pins()` records the model and the prompt digest, and says the proposal step is not reproducible: the verification step is.

On the second sealed set this hook, with `qwen2.5:7b-instruct` on a local Ollama, changed nothing that matters: it found 0.4 points more and resolved no more than the rules alone.

### Let a model read the text

`read=` goes further: the model reads the whole text and says what each expression means, and code works out the date. It is experimental. The model answers in steps from a closed list, so it never has to know what day Friday is:

```python
def reader(messages):
    return json.dumps([
        {"text": "Friday", "kind": "point",
         "start": {"base": "written", "steps": [{"weekday": "friday", "which": "coming"}]}},
        {"text": "7pm", "kind": "point", "start": {"base": 1, "clock": {"h": 19}}},
        {"text": "two days later", "kind": "point",
         "start": {"base": 1, "steps": [{"add": 2, "unit": "day"}]}},
    ])

text = "The launch is on Friday. Doors open at 7pm, and we pack up two days later."
print([(m.text, m.value) for m in extract_times(text, anchor=anchor, read=reader)])
print([(m.text, m.value) for m in extract_times(text, anchor=anchor)])
```

```text
[('Friday', '2026-11-27'), ('7pm', '2026-11-27T19:00'), ('two days later', '2026-11-29')]
[('on Friday', '2026-11-27'), ('7pm', '2026-11-25T19:00'), ('two days later', '2026-11-27')]
```

The rules alone put 7pm on the day the text was written. What is checked: the words must be in the text, a clock time the rules can read in those words is theirs, and a day with two readings (`12/07/2026`) stays ambiguous. What an expression means is the model's judgment. Unlike `propose=`, this sends the anchor to the model, and the country when you pass `jurisdiction`. `read=` has not been scored on held-out text yet.

### A local model with Ollama

With [Ollama](https://ollama.com) the text never leaves the machine. Pull a model once (`ollama pull qwen2.5:7b-instruct`, about 4.7 GB, which fits an 8 GB GPU), then:

<!-- docs-test: skip -->
```python
from arche.llm import LLMConfig

local = LLMConfig(
    provider="ollama",
    model="qwen2.5:7b-instruct",
    seed=7,        # with temperature 0 (the default), the same answer each run
    timeout=120,   # the first call also loads the model
)
found = extract_times("pls deliver next tomorrow b4 5pm", anchor=anchor, propose=local)
```

arche finds Ollama at `base_url`, else at the address in `OLLAMA_HOST` (the variable Ollama itself reads), else at `http://localhost:11434`. Model options go in `extra={"options": {...}}` (for example `num_ctx`), and other request fields such as `keep_alive` go in `extra` directly. Under WSL, a Windows Ollama listens only on Windows' own localhost: set `OLLAMA_HOST=0.0.0.0:11434` for the Windows user and restart Ollama, then point `base_url` at the Windows host.

## What it does not read yet

Found while building the current rules, and left for the next version or for the model:

- implicit deadlines ("it must end two days before the hearing");
- "the following Monday" counted from a date in the text, not the anchor;
- hours given before the days ("8-5, Monday to Friday");
- a range whose end is before its start, seasons, "mid-November", "week commencing".

## Reference

`extract_times(text, *, anchor=None, jurisdiction=None, language=None, weekend=(5, 6), holidays=(), propose=None)` returns a `TimeMentions` list of `TimeMention`. Every parameter and field is documented in the docstrings (`help(extract_times)`), with examples that run as tests.
