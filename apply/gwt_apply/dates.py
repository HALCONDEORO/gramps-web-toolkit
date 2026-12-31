"""Turn the change list's date strings into Gramps Date dicts.

Grammar (case-insensitive):

    DATE   := [CAL " "] [QUALITY " "] [MOD " "] YMD
            | [CAL " "] [QUALITY " "] ("bet" | "between") YMD "and" YMD
            | [CAL " "] [QUALITY " "] "from" YMD "to" YMD
            | "text:" ANY TEXT
    CAL    := "gregorian" | "julian" | "french"
    QUALITY:= "est" | "estimated" | "calc" | "calculated"
    MOD    := "abt" | "about" | "bef" | "before" | "aft" | "after"
    YMD    := YYYY | YYYY-MM | YYYY-MM-DD

A Julian or French Republican date keeps its own day, month and year, as Gramps stores them; its sortval is the
Gregorian day it fell on. A French year may be written in Roman numerals after "an" ("french an XII-01-01"); its
months are 1-12 and 13 for the extra days. "text: ..." is a date Gramps keeps as text only, never sorted: the
writer says so on purpose. Anything else is refused: a date the tool cannot read is never stored as text by
accident.
"""

from __future__ import annotations

import re

MOD_NONE, MOD_BEFORE, MOD_AFTER, MOD_ABOUT, MOD_RANGE, MOD_SPAN, MOD_TEXTONLY = 0, 1, 2, 3, 4, 5, 6
QUAL_NONE, QUAL_ESTIMATED, QUAL_CALCULATED = 0, 1, 2
CAL_GREGORIAN, CAL_JULIAN, CAL_FRENCH = 0, 1, 3  # Gramps' own calendar numbers
_CALENDAR = {"gregorian": CAL_GREGORIAN, "julian": CAL_JULIAN, "french": CAL_FRENCH, "fr": CAL_FRENCH, "republican": CAL_FRENCH}
_ROMAN = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}
_AN = re.compile(r"\ban ([ivxlc]+)(?=-|$|\s)")

_QUALITY = {
    "est": QUAL_ESTIMATED,
    "estimated": QUAL_ESTIMATED,
    "calc": QUAL_CALCULATED,
    "calculated": QUAL_CALCULATED,
}
_MOD = {
    "abt": MOD_ABOUT,
    "about": MOD_ABOUT,
    "bef": MOD_BEFORE,
    "before": MOD_BEFORE,
    "aft": MOD_AFTER,
    "after": MOD_AFTER,
}
_YMD = re.compile(r"^(\d{1,4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?$")


class DateError(ValueError):
    pass


def _roman(word: str) -> int:
    values = [_ROMAN[c] for c in word]
    total = sum(-v if i + 1 < len(values) and v < values[i + 1] else v for i, v in enumerate(values))
    if total < 1:
        raise DateError(f"unreadable Roman year {word!r}")
    return total


def _ymd(text: str, calendar: int = CAL_GREGORIAN) -> tuple[int, int, int]:
    m = _YMD.match(text)
    if not m:
        raise DateError(f"unreadable date part {text!r}")
    year = int(m.group(1))
    month = int(m.group(2) or 0)
    day = int(m.group(3) or 0)
    if calendar == CAL_FRENCH and not 1 <= year <= 14:
        raise DateError(f"Republican year {year} is outside 1 to 14 in {text!r}")
    if not year and calendar != CAL_FRENCH:
        # there is no year 0: it used to pass and take the sort value of 4713 BC, so a "0" written by mistake
        # landed in the tree as a real date. A date with no year is the empty date, written as ''.
        raise DateError(f"no year 0 in {text!r}: give a year of 1 or later, or leave the date empty")
    months = 13 if calendar == CAL_FRENCH else 12
    if not 0 <= month <= months or not 0 <= day <= 31 or (day and not month):
        raise DateError(f"impossible date {text!r}")
    if day and year:
        if day > _month_length(month, year, calendar):
            raise DateError(f"impossible date {text!r}: that month has no day {day}")
    return day, month, year


def _last_day(day: int, month: int, year: int, calendar: int) -> int:
    """The last day a written part covers: its own day, the end of its month, or the end of its year."""
    if day:
        return day
    if not month:
        return 31
def _month_length(month: int, year: int, calendar: int) -> int:
    """How many days that month has in that calendar."""
    if calendar == CAL_FRENCH:
        # 30 days a month; the 13th has 5 extra days, 6 in years 3, 7, 11 (as Gramps counts them)
        return 30 if month < 13 else (6 if (year + 1) % 4 == 0 else 5)
    leap = year % 4 == 0 and (calendar == CAL_JULIAN or year % 100 != 0 or year % 400 == 0)
    return (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[month - 1]


def _last_day(day: int, month: int, year: int, calendar: int) -> int:
    """The last day a written part covers: its own day, the end of its month, or the end of its year."""
    if day:
        return day
    if not month:
        return 31
    return _month_length(month, year, calendar)


def gregorian_sdn(year: int, month: int, day: int) -> int:
    """Serial day number, the same value Gramps stores as `sortval`."""
    year += 4801 if year < 0 else 4800
    if month > 2:
        month -= 3
    else:
        month += 9
        year -= 1
    return (
        ((year // 100) * 146097) // 4
        + ((year % 100) * 1461) // 4
        + (month * 153 + 2) // 5
        + day
        - 32045
    )


def julian_sdn(year: int, month: int, day: int) -> int:
    """Serial day number of a day in the Julian calendar."""
    year += 4801 if year < 0 else 4800
    if month > 2:
        month -= 3
    else:
        month += 9
        year -= 1
    return (year * 1461) // 4 + (month * 153 + 2) // 5 + day - 32083


def french_sdn(year: int, month: int, day: int) -> int:
    """Serial day number of a day in the French Republican calendar, as Gramps computes it: an I 1 Vendemiaire
    is 1792-09-22."""
    return (year * 1461) // 4 + (month - 1) * 30 + day + 2375474


_SDN = {CAL_GREGORIAN: gregorian_sdn, CAL_JULIAN: julian_sdn, CAL_FRENCH: french_sdn}


def empty_date() -> dict:
    return {
        "_class": "Date",
        "calendar": 0,
        "modifier": MOD_NONE,
        "quality": QUAL_NONE,
        "dateval": [0, 0, 0, False],
        "text": "",
        "sortval": 0,
        "newyear": 0,
    }


def parse_date(text: str | None) -> dict:
    """Return a Gramps Date dict for `text`; None or "" gives the empty date."""
    if text is None or not str(text).strip():
        return empty_date()
    raw = str(text).strip()
    if raw[:5].lower() == "text:":
        if not raw[5:].strip():
            raise DateError(f"a text-only date needs its text: {text!r}")
        date = empty_date()
        date.update(modifier=MOD_TEXTONLY, text=raw[5:].strip())
        return date
    words = raw.lower().split()
    calendar = CAL_GREGORIAN
    if words and words[0] in _CALENDAR:
        calendar = _CALENDAR[words.pop(0)]
        if calendar == CAL_FRENCH:  # "an XII-01-01": the year in Roman numerals
            words = _AN.sub(lambda m: str(_roman(m.group(1))), " ".join(words)).split()
    quality = QUAL_NONE
    if words and words[0] in _QUALITY:
        quality = _QUALITY[words.pop(0)]
    modifier = MOD_NONE
    second = None
    if len(words) == 4 and words[0] in ("bet", "between") and words[2] == "and":
        modifier, first, second = MOD_RANGE, words[1], words[3]
    elif len(words) == 4 and words[0] == "from" and words[2] == "to":
        modifier, first, second = MOD_SPAN, words[1], words[3]
    elif len(words) == 2 and words[0] in _MOD:
        modifier, first = _MOD[words[0]], words[1]
    elif len(words) == 1:
        first = words[0]
    else:
        raise DateError(f"unreadable date {text!r}")
    day, month, year = _ymd(first, calendar)
    dateval: list = [day, month, year, False]
    if second is not None:
        end = _ymd(second, calendar)
        # compared at the precision each end was written with: an end of "1850-03" covers the whole of March, so
        # "bet 1850-03-12 and 1850-03" is a range and not a mistake
        if (end[2], end[1] or 12, _last_day(end[0], end[1], end[2], calendar)) < (year, month or 1, day or 1):
            # a range that ends before it starts would be written as a real date and sort by its larger year
            raise DateError(f"range ends before it starts: {text!r}")
        dateval += [*end, False]
    date = empty_date()
    date.update(
        calendar=calendar,
        modifier=modifier,
        quality=quality,
        dateval=dateval,
        sortval=_SDN[calendar](max(year, 1), max(month, 1), max(day, 1)),
    )
    return date


def date_key(date: dict | None) -> tuple:
    """What two dates must share to count as the same date: modifier, quality, values, then the calendar, and the
    text of a text-only date. 1700-02-11 Julian and 1700-02-11 Gregorian are eleven days apart."""
    if not date:
        return (MOD_NONE, QUAL_NONE, (0, 0, 0), CAL_GREGORIAN, "")
    val = date.get("dateval") or [0, 0, 0, False]
    parts = tuple(v for i, v in enumerate(val) if i % 4 != 3)
    if all(v == 0 for v in parts):
        parts = (0, 0, 0)
    text = (date.get("text") or "") if date.get("modifier") == MOD_TEXTONLY else ""
    return (date.get("modifier", 0), date.get("quality", 0), parts, date.get("calendar") or CAL_GREGORIAN, text)


_MOD_WORD = {MOD_BEFORE: "bef", MOD_AFTER: "aft", MOD_ABOUT: "abt"}
_QUAL_WORD = {QUAL_ESTIMATED: "est", QUAL_CALCULATED: "calc"}
_CAL_WORD = {CAL_JULIAN: "julian", CAL_FRENCH: "french"}


def expect_text(date: dict | None) -> str:
    """A stored date written back in the grammar this change list reads, so a conflict can name the string to use.

    `bef 1800` is what a date with modifier before, no quality, Gregorian and year 1800 is written as;
    `est bef 1800` is the same date with quality estimated, which is a different date to date_key and
    therefore a different expect. A text-only date comes back as `text: ...`. The empty date is `""`.

    Only a hint that reads back as the same date is offered. The grammar names three calendars, and a date in a
    Hebrew or Islamic one would come back Gregorian; a date with a day but no month, or with a modifier or a quality
    and no date at all, comes back different or not at all. In those cases there is no string to name, and a wrong
    hint is worse than none: the conflict still says what it saw, it just does not pretend to know the expect.
    """
    hint = _expect_hint(date)
    if not hint:
        return ""
    try:
        back = parse_date(hint)
    except (DateError, ValueError, TypeError, KeyError):
        return ""
    return hint if date_key(back) == date_key(date) else ""


def _expect_hint(date: dict | None) -> str:
    """The date written in the grammar, before it is checked to read back as itself."""
    if not date:
        return ""
    modifier = date.get("modifier", MOD_NONE)
    if modifier == MOD_TEXTONLY:
        return f"text: {(date.get('text') or '').strip()}".strip()
    val = list(date.get("dateval") or [0, 0, 0, False])
    parts = [v for i, v in enumerate(val) if i % 4 != 3] or [0, 0, 0]
    if all(v == 0 for v in parts):
        parts = [0, 0, 0]

    def ymd(triple) -> str:
        day, month, year = (list(triple) + [0, 0, 0])[:3]
        if not year and not month and not day:
            return ""
        out = f"{year:04d}"
        if month:
            out += f"-{month:02d}"
            if day:
                out += f"-{day:02d}"
        return out

    words = []
    calendar = date.get("calendar") or CAL_GREGORIAN
    if calendar in _CAL_WORD:
        words.append(_CAL_WORD[calendar])
    if date.get("quality", QUAL_NONE) in _QUAL_WORD:
        words.append(_QUAL_WORD[date["quality"]])
    if modifier in (MOD_RANGE, MOD_SPAN) and len(parts) >= 6:
        joiner = "and" if modifier == MOD_RANGE else "to"
        lead = "bet" if modifier == MOD_RANGE else "from"
        words += [lead, ymd(parts[:3]), joiner, ymd(parts[3:6])]
        return " ".join(w for w in words if w)
    if modifier in _MOD_WORD:
        words.append(_MOD_WORD[modifier])
    words.append(ymd(parts))
    return " ".join(w for w in words if w)
