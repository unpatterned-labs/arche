# arche.time

Time expressions in text, resolved against when the text was written. Experimental. The walkthrough is [Time in text](../../how-it-works/time.md).

```python
from arche.time import extract_times

print([(m.text, m.value) for m in extract_times("See you tomorrow.", anchor="2026-11-25")])
```

```text
[('tomorrow', '2026-11-26')]
```

::: arche.time
    options:
      show_root_heading: false
      members: [extract_times, TimeMention, TimeMentions]
