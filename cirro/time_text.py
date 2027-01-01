"""Times as the app writes them, in the user's time zone: the clock time,
the day, "Updated …" and the two lines of the time bar's label. GLib for
the local time zone, no GTK."""

from datetime import date

from gi.repository import GLib


def local_time(time_):
    return GLib.DateTime.new_from_unix_utc(int(time_.timestamp())).to_local()


def _date(time_):
    local = local_time(time_)
    return date(local.get_year(), local.get_month(), local.get_day_of_month())


def clock(time_):
    return local_time(time_).format("%H:%M")


def day(time_):
    """ "Sat 7 Nov", for daily layers."""
    return local_time(time_).format("%a %-d %b")


def when(time_, now, daily=False):
    """First line of the label: the clock time, with the weekday when it
    is not on the date of `now` (and the day of the month six or more
    days away); the date alone for daily layers."""
    if daily:
        return day(time_)
    days = abs((_date(time_) - _date(now)).days)
    if days == 0:
        return clock(time_)
    # A week away the weekday alone reads as this week's.
    return local_time(time_).format("%a %-d %H:%M" if days >= 6 else "%a %H:%M")


def updated(time_, now, daily=False):
    """The header's "Updated 09:00"; with the weekday ("Updated Sat 21:00")
    when the time is not on today's date, so it is not read as today's."""
    return f"Updated {when(time_, now, daily)}"


def _span(minutes):
    minutes = abs(minutes)
    if minutes < 180:
        return f"{minutes // 60} h" if minutes and minutes % 60 == 0 else f"{minutes} min"
    hours = round(minutes / 60)
    if hours < 48:
        return f"{hours} h"
    return f"{round(hours / 24)} days"


def describe(entry, analysis_time, daily=False):
    """Second line of the label: what the selected frame is."""
    minutes = round((entry.valid_time - analysis_time).total_seconds() / 60)
    if daily:
        days = round(minutes / 1440)
        names = {0: "Today", 1: "Tomorrow", -1: "Yesterday"}
        text = names.get(days, f"In {days} days" if days > 0 else f"{-days} days ago")
        return f"Forecast, {text.lower()}" if entry.forecast and days > 0 else text
    if entry.forecast:
        return f"Forecast +{_span(minutes)}"
    if minutes == 0:
        return "Now"
    return f"{_span(minutes)} ago"


def mark(entry, previous, step_minutes):
    """Whether the time bar marks this entry: full hours for steps below
    an hour, midnight for hourly steps, none for daily ones."""
    local = local_time(entry.valid_time)
    if step_minutes < 60:
        return local.get_minute() == 0
    if step_minutes < 1440:
        return (
            previous is not None
            and local_time(previous.valid_time).get_day_of_year() != local.get_day_of_year()
        )
    return False
