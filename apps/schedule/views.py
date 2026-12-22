import calendar
import datetime
from collections import defaultdict

from django.shortcuts import render
from django.utils import timezone

from apps.teams.models import Team

from .models import Event

# How many event labels fit in a calendar day box before it says "+N more".
CALENDAR_LABELS_PER_DAY = 2


def schedule_list(request):
    """
    Public schedule, filterable by team, as a list of upcoming events
    (the default) or a month calendar (?view=calendar&month=YYYY-MM). No
    login required. Events on a not-yet-public team (see Team.is_public) are
    excluded even if someone guesses its id via ?team=, not just hidden from
    the filter dropdown.
    """
    team_id = request.GET.get("team", "")
    view = "calendar" if request.GET.get("view") == "calendar" else "list"

    events = Event.objects.filter(team__is_public=True).select_related("team")
    if team_id:
        events = events.filter(team_id=team_id)

    context = {
        "view": view,
        "teams": Team.objects.filter(is_public=True, is_deleted_placeholder=False).order_by("-season_year", "division"),
        "selected_team_id": team_id,
    }
    if view == "calendar":
        context.update(_calendar_context(request, events))
    else:
        context["events"] = events.filter(start_datetime__gte=timezone.now())
    return render(request, "schedule/list.html", context)


def _parse_month(value, today):
    """'2027-01' -> date(2027, 1, 1); anything unparseable -> this month."""
    try:
        year, month = (int(part) for part in value.split("-"))
        return datetime.date(year, month, 1)
    except (AttributeError, ValueError):
        return today.replace(day=1)


def _parse_day(value):
    try:
        return datetime.date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _calendar_context(request, events):
    """
    The month grid (Sunday-first weeks). Past events in the month are shown
    too, so the month isn't half empty. Days are grouped in the site's local
    time zone. ?day= picks the day whose events are listed under the grid;
    that's how a day is opened without JavaScript (with it, a pop-up opens).
    """
    today = timezone.localdate()
    month = _parse_month(request.GET.get("month"), today)
    weeks = calendar.Calendar(firstweekday=6).monthdatescalendar(month.year, month.month)

    tz = timezone.get_current_timezone()
    range_start = datetime.datetime.combine(weeks[0][0], datetime.time.min, tzinfo=tz)
    range_end = datetime.datetime.combine(weeks[-1][-1] + datetime.timedelta(days=1), datetime.time.min, tzinfo=tz)
    by_day = defaultdict(list)
    for event in events.filter(start_datetime__gte=range_start, start_datetime__lt=range_end):
        by_day[timezone.localtime(event.start_datetime).date()].append(event)

    selected_day = _parse_day(request.GET.get("day"))
    if selected_day and (selected_day.year, selected_day.month) != (month.year, month.month):
        selected_day = None

    grid = [
        [
            {
                "date": day,
                "in_month": day.month == month.month,
                "is_today": day == today,
                "is_past": day < today,
                "is_selected": day == selected_day,
                "events": by_day[day] if day.month == month.month else [],
                "shown": by_day[day][:CALENDAR_LABELS_PER_DAY] if day.month == month.month else [],
                "more": max(0, len(by_day[day]) - CALENDAR_LABELS_PER_DAY) if day.month == month.month else 0,
            }
            for day in week
        ]
        for week in weeks
    ]
    prev_month = (month - datetime.timedelta(days=1)).replace(day=1)
    next_month = (month + datetime.timedelta(days=32)).replace(day=1)
    return {
        "month": month,
        "weeks": grid,
        "event_days": [cell for week in grid for cell in week if cell["events"]],
        "selected_day": selected_day,
        "selected_events": by_day[selected_day] if selected_day else [],
        "prev_month": prev_month.strftime("%Y-%m"),
        "next_month": next_month.strftime("%Y-%m"),
        "this_month": today.strftime("%Y-%m"),
        "is_this_month": (month.year, month.month) == (today.year, today.month),
    }
