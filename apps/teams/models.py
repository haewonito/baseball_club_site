import re

from django.conf import settings
from django.db import models


class Team(models.Model):
    name = models.CharField(max_length=100)  # e.g. "12U Bulldogs"
    division = models.CharField(max_length=50)  # e.g. "12U"
    # The spring/summer year the season plays out in -- e.g. 2027 for a
    # 2026-2027 season (see season_label below).
    season_year = models.PositiveIntegerField()
    is_public = models.BooleanField(
        default=True,
        help_text=(
            "Whether this team shows up anywhere on the public site (Teams "
            "index/detail, Coaches, public Schedule). A team pre-created for "
            "an upcoming season should start unpublished until its roster is "
            "finalized and it's ready to be revealed."
        ),
    )
    accepting_tryouts = models.BooleanField(
        default=False,
        help_text="Whether this team appears as a choice on the public try-out sign-up form.",
    )
    # Secret: the team's GameChanger calendar link ("Copy calendar link").
    # Anyone holding it can read that team's schedule, so it is only edited
    # in Django admin and never rendered on a public page.
    gamechanger_feed_url = models.CharField(
        "GameChanger calendar link",
        max_length=500,
        blank=True,
        help_text=(
            "Paste the team's GameChanger \"Copy calendar link\" here to sync its "
            "schedule (python manage.py sync_gamechanger). Leave blank to turn syncing off."
        ),
    )
    gamechanger_last_synced_at = models.DateTimeField(null=True, blank=True, editable=False)
    # Marks the single "Deleted team" placeholder (see get_deleted_team
    # below) -- not a real team. It's never public or accepting try-outs
    # (forced in save()), is hidden from TeamAdmin so it can't be edited
    # or deleted, and is left out of every team picker.
    is_deleted_placeholder = models.BooleanField(default=False, editable=False)

    class Meta:
        ordering = ["-season_year", "division"]
        constraints = [
            models.UniqueConstraint(fields=["name", "season_year"], name="unique_team_name_per_season"),
            models.UniqueConstraint(
                fields=["is_deleted_placeholder"],
                condition=models.Q(is_deleted_placeholder=True),
                name="single_deleted_team_placeholder",
            ),
        ]

    def save(self, *args, **kwargs):
        if self.is_deleted_placeholder:
            self.is_public = False
            self.accepting_tryouts = False
        super().save(*args, **kwargs)

    @property
    def season_label(self):
        """e.g. season_year=2027 -> "2026-2027" -- distinguishes this season
        from the one before/after it more intuitively than a bare year.
        The deleted-team placeholder has no season."""
        if self.is_deleted_placeholder:
            return ""
        return f"{self.season_year - 1}-{self.season_year}"

    @property
    def display_name(self):
        """Team name for authenticated pages, without the redundant club prefix."""
        prefix = "Choice Select "
        if self.name.startswith(prefix):
            return self.name[len(prefix):]
        return self.name

    @property
    def short_label(self):
        """Team name and season, matching __str__ without the club prefix."""
        if self.is_deleted_placeholder:
            return self.display_name
        return f"{self.display_name} ({self.season_label})"

    @property
    def calendar_label(self):
        """
        Tiny team tag for the schedule calendar's day boxes: the age plus the
        first letter of a color word in the name when an age group has more
        than one team ("Choice Select 14U Black" -> "14B"), else the age with
        its U ("Choice Select 12U" -> "12U"). Built from the team, never from
        event text, so it's the same however a schedule was typed in. Falls
        back to display_name when neither the name nor division has an age.
        """
        age = re.search(r"(\d+)\s*U\b", self.name, re.I) or re.search(r"(\d+)", self.division)
        if not age:
            return self.display_name
        color = re.search(r"\b(black|red|white)\b", self.name, re.I)
        return age.group(1) + (color.group(1)[0].upper() if color else "U")

    def __str__(self):
        if self.is_deleted_placeholder:
            return self.name
        return f"{self.name} ({self.season_label})"


DELETED_TEAM_NAME = "Deleted team"


class TeamPhoto(models.Model):
    """
    A picture of a team, added by that team's coaches or an admin (on the
    team detail page, or in Django admin). Only the ones marked
    ``is_featured`` are public: the single featured photo per team is a slide
    in the Teams page banner (teams.views.team_index). The rest are visible
    only to the people who can manage the team, since there is no
    per-family photo consent yet (see "Team photo gallery" in CLAUDE.md).
    """

    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to="team_photos/")
    caption = models.CharField(max_length=200, blank=True)
    is_featured = models.BooleanField(
        default=False,
        help_text="Shown in the Teams page banner. Only one picture per team can be; ticking this unticks the others.",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "Team Photo"
        verbose_name_plural = "Team Photos"
        constraints = [
            models.UniqueConstraint(
                fields=["team"],
                condition=models.Q(is_featured=True),
                name="one_featured_photo_per_team",
            )
        ]

    def __str__(self):
        return self.caption or f"{self.team.name} photo {self.pk}"

    def save(self, *args, **kwargs):
        # Featuring a photo un-features the team's previous one, wherever the
        # save comes from (site button or Django admin).
        if self.is_featured:
            TeamPhoto.objects.filter(team_id=self.team_id, is_featured=True).exclude(pk=self.pk).update(
                is_featured=False
            )
        super().save(*args, **kwargs)


def get_deleted_team():
    """
    The "Deleted team" placeholder that a TryoutSignup moves to when its
    team is deleted (TryoutSignup.team's on_delete=SET), so a signup always
    has a team without a deletion being blocked. Created on first use rather
    than by a data migration, so it comes back after a `flush` too.
    Returns the pk, which is what on_delete=SET needs.
    """
    team, _ = Team.objects.get_or_create(
        is_deleted_placeholder=True,
        defaults={"name": DELETED_TEAM_NAME, "division": "", "season_year": 0},
    )
    return team.pk


class TeamCoachRole(models.TextChoices):
    HEAD = "head", "Head coach"
    ASSISTANT = "assistant", "Assistant coach"


class TeamCoach(models.Model):
    """
    Join table between a coach (User with the Coach role) and a Team.
    A coach can be linked to multiple teams; a team can have one head
    coach and several assistants. Head and assistant currently carry
    the same permission level -- this field is for display only.
    """

    team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        related_name="coach_assignments",
        limit_choices_to={"is_deleted_placeholder": False},
    )
    coach = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="team_assignments"
    )
    role = models.CharField(max_length=20, choices=TeamCoachRole.choices)

    class Meta:
        ordering = ["coach__last_name", "coach__first_name"]
        constraints = [
            models.UniqueConstraint(fields=["team", "coach"], name="unique_team_coach"),
        ]

    def __str__(self):
        return f"{self.coach} - {self.team} ({self.get_role_display()})"


class CoachProfile(models.Model):
    """Bio content, kept separate from the auth/role record."""

    coach = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="coach_profile"
    )
    bio_text = models.TextField(blank=True)
    photo = models.ImageField(upload_to="coach_photos/", blank=True, null=True)
    contact_email = models.EmailField(blank=True)  # optional; may route through admins instead
    # Pins this coach above the alphabetical list on the public Coaches
    # page (the club owner). Admin-set only, via Django admin.
    list_first = models.BooleanField(
        default=False,
        help_text="Show this coach at the top of the public Coaches page.",
    )

    class Meta:
        ordering = ["coach__last_name", "coach__first_name"]
        verbose_name = "Coach Profile"
        verbose_name_plural = "Coach Profiles"

    def save(self, *args, **kwargs):
        if not self.contact_email:
            self.contact_email = self.coach.email
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Bio for {self.coach}"


class Position(models.TextChoices):
    """
    The one canonical list of positions for the whole site -- used here for
    roster assignments and by apps.tryouts for sign-up position selection,
    so a position is never spelled/named two different ways in two places.
    """

    LEFT_PITCHER = "LP", "LH Pitcher"
    RIGHT_PITCHER = "RP", "RH Pitcher"
    CATCHER = "C", "Catcher"
    FIRST_BASE = "B1", "First Base"
    SECOND_BASE = "B2", "Second Base"
    THIRD_BASE = "B3", "Third Base"
    SHORTSTOP = "SS", "Shortstop"
    LEFT_FIELD = "LF", "Left Field"
    CENTER_FIELD = "CF", "Center Field"
    RIGHT_FIELD = "RF", "Right Field"


class PlayerPosition(models.Model):
    """
    Many-to-many: a player usually plays multiple positions.
    """

    player = models.ForeignKey(
        "accounts.Player", on_delete=models.CASCADE, related_name="positions"
    )
    position = models.CharField(max_length=5, choices=Position.choices)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["player", "position"], name="unique_player_position"),
        ]

    def __str__(self):
        return f"{self.player} - {self.get_position_display()}"
