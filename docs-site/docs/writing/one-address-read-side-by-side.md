# One address, read side by side

*Why most address parsers can't read a Lagos address, how ours learned to, and the part we got wrong about why it works. By Dennis Irorere, December 2026.*

---

A driver in Lagos is handed this address. It is made up, like every address in this article:

> Plot 12, Akintan Crescent, off Unity Road, opposite the old cinema, Ikeja, Lagos

The driver knows what to do. Go to Ikeja. Find Unity Road, turn off it, look for the old cinema, and Plot 12 is across the street. Nobody needs a postcode.

Now give the same line to a computer and ask for the parts: house number, road, suburb, city.

![The Lagos address, split by each tool](../assets/address-side-by-side.png)

libpostal, one of the best-known open-source address parsers, says the road is "akintan crescent off unity road opposite the old cinema ikeja lagos". The directions, the suburb and the city have all become part of the street.

This matters because of what comes next. We want to know when two lists describe the same clinic, shop or person. If the address can't be read, all that's left is the name, and names repeat.

So we built a parser for addresses like this one. This is the story of how it went, why it works where it works, and what we want to do next.

## First, we lost

We began on libpostal's own ground: 2,617 test addresses from the US, UK, Australia and South Africa. libpostal got 93.8% of them fully right. arche got 0.2%.

Then we tried 250 real addresses from Nigeria, Kenya and Ghana, taken from public lists of clinics and hospitals. A person marked the right answer for each one without seeing any parser's output. We expected to win. arche got 23.2% and libpostal got 22.4%. That is a draw.

## Then we read 200 addresses

We took 200 other addresses from the same lists and read what arche got wrong. The same things kept coming up:

- **Whole lists typed in capitals.** arche used capital letters to spot names, so it was lost.
- **No street at all.** Just an area and a town, or a landmark and a town.
- **Directions.** "Off", "opposite", "behind", "by".
- **Floors, wings and shops**, often written before the street.

We wrote rules for these. arche has no trained address model. It is a set of rules we can read, plus a list of place names.

Then we tested once more, on 250 new addresses that nobody had opened. The scoring was fixed in advance and run once. An address counts only if **every** field is right. The brackets are 95% intervals.

**250 addresses from Nigeria, Kenya and Ghana (24 November 2026, blind)**

| | arche | libpostal | pelias |
|---|---|---|---|
| All (250) | 52.0% (45.8–58.1) | 16.4% (12.3–21.5) | 14.8% (10.9–19.7) |
| Nigeria (100) | 62.0% (52.2–70.9) | 15.0% (9.3–23.3) | 19.0% (12.5–27.8) |
| Kenya (85) | 43.5% (33.5–54.1) | 22.4% (14.8–32.3) | 17.6% (11.0–27.1) |
| Ghana (65) | 47.7% (36.0–59.6) | 10.8% (5.3–20.6) | 4.6% (1.6–12.7) |

From a draw to about three times libpostal's score. It is still wrong on almost half.

## So why does it work?

We didn't want to guess, so we checked. First we counted what these 250 addresses are like:

- none has a postcode;
- 123 name no road;
- 106 are typed in one case, nearly always capitals;
- 101 use a direction or landmark word.

Then we switched off one part of arche at a time and scored the same addresses again. These are **not blind results**. They use today's arche (0.15.0), which gets 59.2% on this used set, and they are here only to explain.

| What we switched off | Fully right | Change |
|---|---|---|
| Nothing | 59.2% | |
| Reading text typed without normal capitals | 34.8% | −24.4 points |
| Reading addresses that have no street | 42.4% | −16.8 points |
| Knowing direction words ("off", "opposite") | 48.4% | −10.8 points |
| The list of place names | 59.2% | 0 |

**1. It copes with how people type.** This is the largest part, but it only fixes a weakness of our own. libpostal ignores capitals anyway, so this is not why arche beats it.

**2. It doesn't insist on a street.** If there is no road, arche reads what is there: an area, then a town. libpostal filled in a road for 46 of the 123 addresses that have none. arche did that for 10.

**3. It knows where the street stops.** This is the clearest difference between the two. In 81 of the 127 addresses that do have a road, libpostal had the right road with other words stuck to it, as in Lagos. arche did that in 4. Where there is a direction word, arche gets 63 of 101 fully right and libpostal gets 6.

**The surprise is the last row.** We thought knowing the towns was a big part of it. It isn't. Without the list arche gets four fewer cities and two fewer suburbs right, and avoids a few mistakes, so the total doesn't move. The order of the words does most of the work: the last place is usually the town, and the one before it is the area.

**We also had a home advantage.** We built the rules on addresses from the same lists, using the same labelling guide. libpostal and pelias had never seen either. libpostal learned from addresses around the world. Our guess is that few of them looked like these, but we haven't checked its training data.

So arche isn't cleverer. It was built by people who read these addresses first.

## Back on libpostal's ground

We didn't want a parser that works in only one part of the world, so we worked on Western addresses too. Then we tested on 200 that nobody had seen, from public registers.

**200 addresses from the UK, US, Australia and South Africa (14 December 2026, blind)**

| | arche | libpostal | pelias |
|---|---|---|---|
| All (200) | 72.0% (65.4–77.8) | 73.0% (66.5–78.7) | 39.5% (33.0–46.4) |
| UK (60) | 80.0% (68.2–88.2) | 66.7% (54.1–77.3) | 0.0% (0.0–6.0) |
| US (60) | 88.3% (77.8–94.2) | 95.0% (86.3–98.3) | 81.7% (70.1–89.4) |
| Australia (40) | 62.5% (47.0–75.8) | 77.5% (62.5–87.7) | 45.0% (30.7–60.2) |
| South Africa (40) | 45.0% (30.7–60.2) | 45.0% (30.7–60.2) | 30.0% (18.1–45.4) |

That is a tie with libpostal, not a win.

- **UK: arche is ahead.** It is better at telling the suburb from the town, as in "Headingley, Leeds".
- **US: both do well**, and libpostal is a little ahead. These addresses are regular, and libpostal has learned from a great many of them.
- **Australia: libpostal is ahead.** In the blind test arche found only 1 of the 6 unit numbers.
- **pelias gets no UK address fully right** because it didn't read any of the 60 UK postcodes. It still found most of the streets and house numbers. It is built to help a search box find a place, not to fill in seven fields.

What helped in Africa doesn't help here. Only one of these 200 addresses has a direction word, and none is typed in one case.

## Then we tried adding a model

Rules leave gaps. Could a small model fill them? We used GLiNER 2.5, a general model that finds whatever you name in a text, just as it comes. arche's answer always stood. GLiNER only filled fields that arche had left empty.

It made things worse. On the African addresses arche fell from 59.2% to 42.4%. GLiNER filled 97 empty fields and 16 were right. In 77 cases the field should have stayed empty, and 48 of those were roads. On the Western addresses it made almost no difference (81.5% to 80.5%).

It is the same lesson as before. In these addresses, **an empty field is often the right answer**. Ask a model for a road and it tends to find one.

There was one good sign: GLiNER found 10 house numbers that arche had missed, and got 6 wrong. That is an idea to test on new addresses, not a result.

This was one small model with one simple rule. A larger one, or one trained on addresses, could do better.

## Where arche is still wrong

- **Suburbs.** On the African addresses it finds 31 of 80. This is its biggest gap.
- **Ghana.** It was fully right on under half in the blind test.
- **Australian unit numbers.** In the blind test it found 1 of 6. After more work it finds 3 of those same 6.
- **PO boxes.** In 0.15.0 it had no field for them. "PO Box 991" landed in the same field as "Plot 12", so it could be taken for a house number. libpostal keeps the two apart. We have since fixed this, for the next release.

## What we are building, and what comes next

Reading an address is only the first step. This is where it leads:

1. **Read** the address, including the directions.
2. **Find** the few records it could match.
3. **Decide** whether they are the same place, or send it to a person when it isn't clear.
4. **Remember** the answer and the reasons, so that the next list is easier.

Some of what comes next has already been started:

1. **Fix what we know is broken: partly done.** After the blind Western test we added corners, more road endings, and short Australian units such as "U5". Since these tests, PO boxes have a field of their own. Suburbs in Africa are still open.
2. **Use the landmarks: built, but not tested on real addresses.** arche keeps the landmark as a field of its own. In 0.15.0 it kept only the first one: in the Lagos address it remembered "off Unity Road" and lost the old cinema. The next release keeps both. If you give it your own list of places, with the landmark on it, it can use "behind Elim Pharmacy" to suggest the right door. In a made-up town it put the right door first 75% of the time when it knew which way the landmark faces, and 42% when it didn't. Next is a fair test on real addresses. Nothing else in this article scores landmarks.
3. **Train a small address model of our own: planned, not started.** We think the rules are close to their limit. The model would learn from made-up addresses, labelled by a model running on our own machine and checked by people. It has to learn when to leave a field empty. We will use it only if it beats the rules on addresses neither has seen.
4. **Get a second person to label.** So far one person has marked every answer.
5. **Test again on new addresses**, from other lists and other countries. That will show how much of our lead was home advantage.

The models we have published so far do a different job. They find an organisation under another of its names. They don't read addresses.

The driver in Lagos never needed a house number to find the place. We want a computer to be able to say the same, and to show how it got there.

## What these tests don't show

- **That arche is better everywhere.** On the blind Western test it tied with libpostal.
- **That today's arche beats libpostal on Western addresses.** Its 81.5% comes from addresses we had already used to improve it. That needs a new blind test.
- **That our labels are perfect.** One person labelled everything. The parser's author advised on 18 of the African labels, and six of the African addresses had been seen before.
- **One version against another.** The two blind tests used different versions of arche.
- **How the tools do on free-text Western addresses.** The Western ones were joined from neat register fields.
- **How well landmarks are read.** No score here covers them.
- **What a larger language model would do.** We meant to include Qwen 2.5 7B on the same laptop. That day it started without the graphics card and needed more memory than we had free, so we left it out.

## Which one should you use?

- **arche**: African addresses, and UK ones. It is small and fast.
- **libpostal**: US and Australian addresses, and countries we didn't test. It needs about 3 GB of memory.
- **pelias**: finding a house number and a street for a search box.
- **GLiNER**: pulling many kinds of things out of ordinary text. Used as it comes, it isn't an address parser.

Time for one address, on a busy laptop with no graphics card in use: arche about 0.1 ms, libpostal about 0.4 ms, pelias about 1 ms, GLiNER about 300 ms. Treat these as rough.

## Every answer, side by side

This is the real output on seven made-up addresses. A ✗ marks a field that differs from our labelling guide. Capitals and punctuation don't count. The rule is strict: our guide wants `27`, so "house no. 27" is marked wrong, although a person would accept it. libpostal is Senzing's v1.2 model.

These seven flatter arche, which gets five of the first six fully right. The blind tables above are the ones to trust.

**Nigeria:** Plot 12, Akintan Crescent, off Unity Road, opposite the old cinema, Ikeja, Lagos

| | Should be | arche | libpostal | pelias | GLiNER | arche + GLiNER |
|---|---|---|---|---|---|---|
| House number | 12 | 12 | **plot 12** ✗ | 12 | **Plot 12** ✗ | 12 |
| Road | Akintan Crescent | Akintan Crescent | **akintan crescent off unity road opposite the old cinema ikeja lagos** ✗ | Akintan Crescent | Akintan Crescent | Akintan Crescent |
| Suburb | Ikeja | Ikeja | **missed** ✗ | **missed** ✗ | **Unity Road** ✗ | Ikeja |
| City | Lagos | Lagos | **missed** ✗ | **Ikeja** ✗ | **Ikeja** ✗ | Lagos |
| State | (none) | (none) | (none) | **Lagos** ✗ | **Lagos** ✗ | (none) |
| **All right?** | | yes | no | no | no | yes |

libpostal puts everything after the plot number into the road. pelias calls Ikeja the city and Lagos the state, which is a fair reading, but not the one our guide uses.

??? note "The other six addresses, field by field"

    **Kenya:** 2nd floor, eastern wing, Mwangaza House, Moi Avenue, Nairobi

    | | Should be | arche | libpostal | pelias | GLiNER | arche + GLiNER |
    |---|---|---|---|---|---|---|
    | House number | (none) | (none) | (none) | (none) | **Mwangaza House** ✗ | **Mwangaza House** ✗ |
    | Road | Moi Avenue | Moi Avenue | moi avenue | Moi Avenue | Moi Avenue | Moi Avenue |
    | Unit | 2nd floor, eastern wing | **2nd floor** ✗ | **missed** ✗ | **missed** ✗ | **2nd floor** ✗ | **2nd floor** ✗ |
    | Suburb | (none) | (none) | (none) | (none) | **eastern wing** ✗ | **eastern wing** ✗ |
    | City | Nairobi | Nairobi | nairobi | Nairobi | Nairobi | Nairobi |
    | **All right?** | | no | no | no | no | no |

    Nobody gets this one. arche finds the floor and drops the wing. GLiNER then adds the wing as a suburb and the building as a house number, so arche with help is further off than arche alone.

    **Ghana:** House No. 27, Nii Ablade Street, Osu, Accra

    | | Should be | arche | libpostal | pelias | GLiNER | arche + GLiNER |
    |---|---|---|---|---|---|---|
    | House number | 27 | 27 | **house no. 27** ✗ | 27 | **House No. 27** ✗ | 27 |
    | Road | Nii Ablade Street | Nii Ablade Street | nii ablade street | Nii Ablade Street | Nii Ablade Street | Nii Ablade Street |
    | Suburb | Osu | Osu | osu | **missed** ✗ | **missed** ✗ | Osu |
    | City | Accra | Accra | accra | Accra | Accra | Accra |
    | State | (none) | (none) | (none) | (none) | **Osu** ✗ | (none) |
    | **All right?** | | yes | no | no | no | yes |

    **UK:** Flat 3, Larkfield House, 18 Penhallow Road, Headingley, Leeds, LS6 9QX

    | | Should be | arche | libpostal | pelias | GLiNER | arche + GLiNER |
    |---|---|---|---|---|---|---|
    | House number | 18 | 18 | **larkfield house 18** ✗ | 18 | **Flat 3** ✗ | 18 |
    | Road | Penhallow Road | Penhallow Road | **penhallow road ls6** ✗ | Penhallow Road | Penhallow Road | Penhallow Road |
    | Unit | Flat 3 | Flat 3 | flat 3 | **missed** ✗ | **missed** ✗ | Flat 3 |
    | Suburb | Headingley | Headingley | headingley | **missed** ✗ | Headingley | Headingley |
    | City | Leeds | Leeds | leeds | **Headingley** ✗ | **missed** ✗ | Leeds |
    | State | (none) | (none) | (none) | **Leeds** ✗ | **Leeds** ✗ | (none) |
    | Postcode | LS6 9QX | LS6 9QX | **9qx** ✗ | **missed** ✗ | LS6 9QX | LS6 9QX |
    | **All right?** | | yes | no | no | no | yes |

    libpostal splits the postcode in two here and pulls the building name into the house number.

    **US:** 1450 N Ashbrook Ave Suite 210, Tulsa, OK 74103

    | | Should be | arche | libpostal | pelias | GLiNER | arche + GLiNER |
    |---|---|---|---|---|---|---|
    | House number | 1450 | 1450 | 1450 | 1450 | 1450 | 1450 |
    | Road | N Ashbrook Ave | N Ashbrook Ave | n ashbrook ave | N Ashbrook Ave | N Ashbrook Ave | N Ashbrook Ave |
    | Unit | Suite 210 | Suite 210 | suite 210 | **missed** ✗ | **missed** ✗ | Suite 210 |
    | City | Tulsa | Tulsa | tulsa | Tulsa | Tulsa | Tulsa |
    | State | OK | OK | ok | OK | OK | OK |
    | Postcode | 74103 | 74103 | 74103 | 74103 | **missed** ✗ | 74103 |
    | **All right?** | | yes | yes | no | no | yes |

    **Australia:** 5/22 Wattlebird Street, Newtown NSW 2042

    | | Should be | arche | libpostal | pelias | GLiNER | arche + GLiNER |
    |---|---|---|---|---|---|---|
    | House number | 22 | 22 | **5/22** ✗ | **5/22** ✗ | **5/22** ✗ | 22 |
    | Road | Wattlebird Street | Wattlebird Street | wattlebird street | Wattlebird Street | Wattlebird Street | Wattlebird Street |
    | Unit | 5 | 5 | **missed** ✗ | **missed** ✗ | **missed** ✗ | 5 |
    | City | Newtown | Newtown | newtown | Newtown | Newtown | Newtown |
    | State | NSW | NSW | nsw | NSW | NSW | NSW |
    | Postcode | 2042 | 2042 | 2042 | 2042 | **missed** ✗ | 2042 |
    | **All right?** | | yes | no | no | no | yes |

    In Australia "5/22" means unit 5 at number 22. Only arche splits it here. Don't read too much into that: on real Australian addresses libpostal did better than arche.

    **One arche gets wrong:** PO Box 991, Boise, ID 83702

    | | Should be | arche | libpostal | pelias | GLiNER | arche + GLiNER |
    |---|---|---|---|---|---|---|
    | House number | (none) | **PO Box 991** ✗ | (none) | **991** ✗ | **991** ✗ | **PO Box 991** ✗ |
    | Road | (none) | (none) | (none) | **PO Box** ✗ | (none) | (none) |
    | City | Boise | Boise | boise | Boise | **missed** ✗ | Boise |
    | State | ID | ID | id | ID | **missed** ✗ | ID |
    | Postcode | 83702 | 83702 | 83702 | 83702 | **missed** ✗ | 83702 |
    | **All right?** | | no | yes | no | no | no |

    A PO box is not a house number. arche 0.15.0 has no field for one, so it goes in the same field as "Plot 12", which our comparison counts as the house number. The next release gives it a field of its own. We picked this address because arche fails on it. The other six were written before we saw any output for them.

## Try it

arche is open source, and the parser runs on the base install (`pip install arche-core`), with no model and no network.

```python
from arche.addr import parse_address

c = parse_address("Plot 12, Akintan Crescent, off Unity Road, opposite the old cinema, Ikeja, Lagos").components
print(c.street_number, "|", c.street, "|", c.neighborhood, "|", c.city)
print(c.anchor)
```

```text
12 | Akintan Crescent | Ikeja | Lagos
off Unity Road
```

The labelled addresses are not public, so the scores can't yet be repeated from public material. If you can share a list of addresses from a place we haven't tested, that is the most useful thing you could do with this post.

---

*The scores here are also on the [Benchmarks](../reference/benchmarks.md#addresses) page, with everything else we have measured.*
