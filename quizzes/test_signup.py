from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import Client, TestCase

from .connector import connector_path
from .models import Quiz


class SignupTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.password = "River-Stone!427"
        self.data = dict(username="may", email="May@example.org",
                         password1=self.password, password2=self.password)

    def test_registration_and_return_login(self):
        self.assertContains(self.client.get("/login/"), 'href="/signup/"')
        self.assertContains(self.client.get("/signup/"), "Create trainer account")
        response = self.client.post("/signup/", self.data, follow=True)
        trainer = User.objects.get(username="may")
        self.assertContains(response, connector_path(trainer))
        self.assertFalse(trainer.is_staff or trainer.is_superuser)
        self.assertEqual(trainer.email, "may@example.org")
        self.assertTrue(trainer.check_password(self.password))
        self.assertRedirects(self.client.get("/signup/"), "/")
        self.client.post("/logout/")
        self.assertRedirects(self.client.post("/login/", {
            "username": "may", "password": self.password}), "/")

    def test_invalid_inputs_and_duplicate_accounts(self):
        for changes in [dict(email="bad"), dict(password2="wrong"),
                        dict(password1="abc", password2="abc"), dict(username="bad name")]:
            response = self.client.post("/signup/", {**self.data, **changes})
            self.assertTrue(response.context["form"].errors)
        self.assertFalse(User.objects.exists())
        User.objects.create_user("May", "other@example.org")
        self.client.post("/signup/", self.data)
        self.client.post("/signup/", {**self.data, "username": "other", "email": "OTHER@example.org"})
        self.assertEqual(User.objects.count(), 1)

    def test_two_workspaces(self):
        self.client.post("/signup/", self.data)
        first = User.objects.get(username="may")
        draft = Quiz.objects.create(owner=first, title="Private draft", questions=[])
        live = Quiz.objects.create(owner=first, title="Class test", questions=[], published=True)
        other = Client()
        page = other.post("/signup/", {**self.data, "username":"jay","email":"jay@example.org"}, follow=True)
        self.assertContains(page, connector_path(User.objects.get(username="jay")))
        self.assertNotContains(page, connector_path(first))
        self.assertNotContains(page, "Private draft")
        self.assertNotContains(page, "Class test")
        self.assertEqual(other.post(f"/edit/{draft.pk}/").status_code, 404)
        self.assertEqual(other.get(f"/results/{live.pk}/").status_code, 404)

    def test_csrf_and_throttle(self):
        self.assertEqual(Client(enforce_csrf_checks=True).post("/signup/", self.data).status_code, 403)
        for _ in range(10):
            self.client.post("/signup/", {})
        self.assertEqual(self.client.post("/signup/", self.data).status_code, 429)
        self.assertFalse(User.objects.exists())
