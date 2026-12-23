"""Calendar entries as an iCalendar file (RFC 5545), which phones and other calendars can import.

Times are written as local ("floating") times: 18:00 is 18:00 wherever the calendar is opened, as in Nexo."""

from datetime import date, timedelta

PRODUCT = "-//Nexo//Study calendar//EN"


def _escape(text):
    text = str(text).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return "\\n".join(text.splitlines())


def _fold(line):
    """Lines of at most 75 bytes; the rest continues after a space, without cutting a character."""
    out, current, size = [], "", 0
    for char in line:
        width = len(char.encode("utf-8"))
        if size + width > 75:
            out.append(current)
            current, size = " ", 1
        current, size = current + char, size + width
    return out + [current]


def _stamp(day, time):
    if time == "24:00":
        day, time = (date.fromisoformat(day) + timedelta(days=1)).isoformat(), "00:00"
    return "{}T{}00".format(day.replace("-", ""), time.replace(":", ""))


def render(entries, today):
    """The text of the file for calendar entries (``academic_calendar.entries``). The identifiers are stable, so importing
    a newer file updates the events instead of repeating them (in calendars that follow the standard)."""
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:" + PRODUCT, "CALSCALE:GREGORIAN", "X-WR-CALNAME:Nexo"]
    for entry in entries:
        lines += ["BEGIN:VEVENT", "UID:{}@nexo".format(_escape(entry["id"])), "DTSTAMP:{}T000000Z".format(today.replace("-", ""))]
        if entry.get("start"):
            lines.append("DTSTART:" + _stamp(entry["date"], entry["start"]))
            if entry.get("end"):
                lines.append("DTEND:" + _stamp(entry["date"], entry["end"]))
        else:
            lines.append("DTSTART;VALUE=DATE:" + entry["date"].replace("-", ""))
        name = entry.get("subject_name")
        lines.append("SUMMARY:" + _escape("{} · {}".format(name, entry["title"]) if name else entry["title"]))
        if entry.get("location"):
            lines.append("LOCATION:" + _escape(entry["location"]))
        lines += ["CATEGORIES:" + _escape(entry["type"]), "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "".join(part + "\r\n" for line in lines for part in _fold(line))
