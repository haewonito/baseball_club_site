import json

from django.test import TestCase, override_settings
from django.urls import reverse

PLAIN_STORAGE = override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
)


@PLAIN_STORAGE
class PhoneAppTests(TestCase):
    def test_manifest_is_valid_json_and_starts_at_the_app_redirect(self):
        response = self.client.get(reverse("web_manifest"))
        self.assertEqual(response["Content-Type"], "application/manifest+json")
        data = json.loads(response.content)
        self.assertEqual(data["start_url"], "/app/")
        self.assertEqual(data["display"], "standalone")
        self.assertTrue(all(icon["src"].startswith("/static/") for icon in data["icons"]))

    def test_app_opens_the_home_page_by_default(self):
        self.assertRedirects(self.client.get(reverse("app_start")), reverse("home"))

    def test_app_opens_the_chosen_page(self):
        self.client.post(reverse("app_start_set"), {"page": "schedule", "next": "/add-to-phone/"})
        self.assertRedirects(self.client.get(reverse("app_start")), reverse("schedule:list"))

    def test_unknown_choice_is_ignored(self):
        self.client.cookies["app_start"] = "admin"
        self.assertRedirects(self.client.get(reverse("app_start")), reverse("home"))

    def test_choice_never_redirects_off_site(self):
        response = self.client.post(reverse("app_start_set"), {"page": "home", "next": "https://evil.example/"})
        self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_add_to_phone_page_and_head_tags(self):
        response = self.client.get(reverse("add_to_phone"))
        self.assertContains(response, "Add to Home Screen")
        self.assertContains(response, 'rel="manifest"')
        self.assertContains(response, "apple-touch-icon")
