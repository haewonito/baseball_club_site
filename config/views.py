from datetime import timedelta

from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.utils import timezone

from apps.content.models import HeroImage
from apps.tryouts.models import TryoutPoster, TryoutYearSettings

HOME_FIELD_ADDRESS = "1833 E Harmony Rd, Fort Collins, CO, United States, 80528"


def home(request):
    next_tryout_date = TryoutYearSettings.get_next_tryout_date()
    show_tryout_banner = False
    if next_tryout_date:
        today = timezone.localdate()
        show_tryout_banner = today <= next_tryout_date <= today + timedelta(days=30)

    # Banner slides: active try-out posters first (linking to the sign-up
    # form), then the banner pictures (each linking to its team's page).
    banner_slides = [
        {"kind": "poster", "poster": poster}
        for poster in TryoutPoster.objects.filter(is_active=True)
    ] + [
        {"kind": "picture", "image": image}
        for image in HeroImage.objects.filter(is_active=True).select_related("team")
    ]

    return render(
        request,
        "home.html",
        {
            "next_tryout_date": next_tryout_date,
            "show_tryout_banner": show_tryout_banner,
            "banner_slides": banner_slides,
        },
    )


def about(request):
    return render(request, "about.html")


def location(request):
    return render(request, "location.html", {"address": HOME_FIELD_ADDRESS})


# -- Phone "app" (the installable website; user request 2026-12-22) -------------
#
# The Home Screen icon always opens APP_START_URL. That view sends the parent to
# the page they picked under "Open the app to" (a cookie, so it works without an
# account). On iPhone an installed web app keeps its own cookies, separate from
# Safari, so the choice is made inside the app, where it sticks.

APP_START_COOKIE = "app_start"
APP_START_PAGES = {"home": "home", "schedule": "schedule:list"}


def web_manifest(request):
    response = render(request, "app/manifest.webmanifest", content_type="application/manifest+json")
    response["Cache-Control"] = "public, max-age=3600"
    return response


def app_start(request):
    page = request.COOKIES.get(APP_START_COOKIE)
    return redirect(APP_START_PAGES.get(page, "home"))


@require_POST
def app_start_set(request):
    page = request.POST.get("page")
    next_url = request.POST.get("next") or "/"
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        next_url = "/"
    response = redirect(next_url)
    if page in APP_START_PAGES:
        response.set_cookie(
            APP_START_COOKIE, page, max_age=60 * 60 * 24 * 365 * 5, samesite="Lax", secure=request.is_secure()
        )
        messages.success(request, f"The app will now open to the {'Schedule' if page == 'schedule' else 'Home page'}.")
    return response


def add_to_phone(request):
    return render(request, "add_to_phone.html", {"app_start": request.COOKIES.get(APP_START_COOKIE, "home")})
