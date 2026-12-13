from django.contrib.auth.models import User
from django.test import TestCase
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
