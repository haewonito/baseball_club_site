import datetime

from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.teams.models import Team

from .models import Event, EventStatus, EventType


class CalendarLabelTests(SimpleTestCase):
    def test_color_word_becomes_a_letter(self):
        self.assertEqual(Team(name="Choice Select 14U Black", division="14U").calendar_label, "14B")
        self.assertEqual(Team(name="choice select 14u red", division="14U").calendar_label, "14R")

    def test_single_team_age_group_keeps_its_u(self):
        self.assertEqual(Team(name="Choice Select 12U", division="12U").calendar_label, "12U")

    def test_age_from_division_when_the_name_has_none(self):
        self.assertEqual(Team(name="Bulldogs Red", division="10U").calendar_label, "10R")

    def test_no_age_anywhere_falls_back_to_the_name(self):
        self.assertEqual(Team(name="Choice Select Bulldogs", division="Open").calendar_label, "Bulldogs")


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)
class ScheduleCalendarViewTests(TestCase):
    def setUp(self):
        self.team = Team.objects.create(name="Choice Select 14U Black", division="14U", season_year=2027)
        self.hidden = Team.objects.create(name="Choice Select 9U", division="9U", season_year=2028, is_public=False)
        self.today = timezone.localdate()

    def _event(self, team, day, hour=17, minute=30, **kwargs):
        start = timezone.make_aware(datetime.datetime.combine(day, datetime.time(hour, minute)))
        return Event.objects.create(team=team, start_datetime=start, **{"event_type": EventType.PRACTICE, **kwargs})

    def _get(self, **params):
        return self.client.get(reverse("schedule:list"), {"view": "calendar", **params})

    def test_list_is_the_default_view(self):
        response = self.client.get(reverse("schedule:list"))
        self.assertEqual(response.context["view"], "list")

    def test_month_shows_past_events_and_short_labels(self):
        first = self.today.replace(day=1)
        self._event(self.team, first)  # may be in the past; the calendar still shows it
        response = self._get(month=first.strftime("%Y-%m"))
        self.assertContains(response, "5:30pm 14B")
        self.assertContains(response, f'id="cal-day-{first.isoformat()}"')

    def test_one_team_selected_drops_the_team_tag(self):
        first = self.today.replace(day=1)
        self._event(self.team, first)
        response = self._get(month=first.strftime("%Y-%m"), team=self.team.pk)
        self.assertContains(response, "5:30pm</span>")
        self.assertNotContains(response, "5:30pm 14B")

    def test_hidden_team_events_stay_off_the_calendar(self):
        first = self.today.replace(day=1)
        self._event(self.hidden, first, title="Secret")
        response = self._get(month=first.strftime("%Y-%m"), team=self.hidden.pk)
        self.assertEqual(response.context["event_days"], [])

    def test_more_than_two_events_say_how_many_more(self):
        first = self.today.replace(day=1)
        for hour in (8, 10, 12, 14):
            self._event(self.team, first, hour=hour, minute=0)
        response = self._get(month=first.strftime("%Y-%m"))
        self.assertContains(response, "+2 more")

    def test_day_param_lists_that_day_without_javascript(self):
        day = datetime.date(2027, 1, 16)
        self._event(self.team, day, event_type=EventType.TOURNAMENT, title="MLK Showcase", status=EventStatus.CANCELLED)
        response = self._get(month="2027-01", day="2027-01-16")
        self.assertEqual(response.context["selected_day"], day)
        self.assertContains(response, 'id="day"')
        self.assertContains(response, "is-cancelled")

    def test_bad_month_falls_back_to_this_month(self):
        response = self._get(month="nonsense")
        self.assertEqual(response.context["month"], self.today.replace(day=1))
