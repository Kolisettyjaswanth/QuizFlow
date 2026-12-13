from django.contrib.auth.models import User
from django.test import Client, TestCase
from .models import Quiz, Attempt
from .schema import Draft
from .connector import connector_path


class Flow(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("trainer")
        self.q = Quiz.objects.create(
            owner=self.owner,
            title="Loops",
            questions=[
                dict(prompt="First index?", options=["0", "1", "2", "3"], correct="A")
            ],
        )
        self.url = f"/exam/{self.q.code}/"
        self.edit = f"/edit/{self.q.pk}/"

    def test_private(self):
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.client.force_login(User.objects.create_user("other"))
        self.assertEqual(self.client.get(self.edit).status_code, 404)
        self.assertEqual(self.client.get(f"/results/{self.q.pk}/").status_code, 404)

    def test_validation(self):
        self.q.questions[0]["options"][2] = "1"
        with self.assertRaises(ValueError):
            Draft(title="Example", questions=self.q.questions)

    def test_revoke(self):
        link = connector_path(self.owner)
        self.owner.set_password("changed")
        self.assertNotEqual(link, connector_path(self.owner))

    def test_publish_and_submit(self):
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.edit), "First index?")
        self.client.post(
            self.edit,
            dict(
                title="Edited",
                prompt1="First?",
                A1="0",
                B1="1",
                C1="2",
                D1="3",
                correct1="A",
                action="publish",
                revision=0,
            ),
        )
        self.client.logout()
        page = self.client.get(self.url)
        self.assertContains(page, "Edited")
        self.assertNotContains(page, " checked")
        self.assertNotContains(page, "correct")
        data = {"ticket": page.context["ticket"], "name": "Student"}
        self.client.post(self.url, data)
        self.assertFalse(Attempt.objects.exists())
        data["1"] = "A"
        self.assertContains(self.client.post(self.url, data, follow=True), "1 / 1")
        self.client.post(self.url, data)
        self.assertEqual(Attempt.objects.count(), 1)

    def test_login_logout_and_csrf(self):
        self.owner.set_password("test-only-password")
        self.owner.save()
        credentials = dict(username=self.owner.username, password="test-only-password")
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post("/login/", credentials).status_code, 403)
        client.get("/login/")
        credentials["csrfmiddlewaretoken"] = client.cookies["csrftoken"].value
        self.assertRedirects(client.post("/login/", credentials), "/")
        self.assertEqual(client.post(self.edit, {}).status_code, 403)
        self.assertEqual(client.get("/logout/").status_code, 405)
        self.assertRedirects(client.post("/logout/", {
            "csrfmiddlewaretoken": client.cookies["csrftoken"].value
        }), "/login/")
        self.assertRedirects(client.get("/"), "/login/?next=/")

    def test_other_trainer_cannot_publish_or_read_results(self):
        self.client.force_login(User.objects.create_user("other"))
        self.assertNotContains(self.client.get("/"), self.q.title)
        self.assertEqual(self.client.post(self.edit, {"action": "publish"}).status_code, 404)
        self.q.published = True
        self.q.save()
        self.assertEqual(self.client.get(f"/results/{self.q.pk}/").status_code, 404)

    def test_stale_revision_and_locked_published_quiz(self):
        self.client.force_login(self.owner)
        data = dict(title="New", prompt1="First?", A1="1", B1="0", C1="2",
                    D1="3", correct1="B", revision=0, action="save")
        self.assertRedirects(self.client.post(self.edit, data), self.edit)
        data.update(title="Stale", action="publish")
        self.assertRedirects(self.client.post(self.edit, data), "/")
        self.q.refresh_from_db()
        self.assertFalse(self.q.published)
        self.assertEqual(self.q.questions[0]["correct"], "B")
        data.update(title="Final", revision=1)
        self.client.post(self.edit, data)
        self.client.post(self.edit, dict(data, revision=2, title="Overwrite"))
        self.q.refresh_from_db()
        self.assertTrue(self.q.published)
        self.assertEqual(self.q.title, "Final")

    def test_invalid_ticket_and_escaped_content(self):
        self.q.published = True
        self.q.questions[0]["prompt"] = "<script>alert(1)</script>"
        self.q.save()
        page = self.client.get(self.url)
        self.assertContains(page, "&lt;script&gt;")
        self.assertNotIn("correct", page.context["quiz"].questions[0])
        for ticket in ("tampered", page.context["ticket"] + "x"):
            response = self.client.post(self.url, {"ticket": ticket, "name": "Sam", "1": "B"})
            self.assertContains(response, "Enter your name")
            self.assertContains(response, 'value="B" checked')
        self.assertFalse(Attempt.objects.exists())

    def test_schema_rejects_nonportable_values(self):
        for title in (" ", "x" * 121, "one\ntwo", "x\x00y"):
            with self.assertRaises(ValueError):
                Draft(title=title, questions=self.q.questions)
        with self.assertRaises(ValueError):
            Draft(title="Title", questions=[dict(self.q.questions[0], prompt="x\x00y")])
