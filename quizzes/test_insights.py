import csv
import io
import uuid
from datetime import datetime, timezone

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse

from .insights import class_report, percentage, performance
from .models import Attempt, Quiz
from .schema import Question


class InsightsTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner")
        self.client.force_login(self.owner)
        self.questions = [
            dict(prompt="Code\n    print(1)", options=["<img>", "two", "three", "four"],
                 correct="B", topic=t)
            for t in ("Data Types", " data   TYPES ", " ")
        ]
        self.quiz = Quiz.objects.create(owner=self.owner, title='=SUM(1,2) "test"',
                                        questions=self.questions, published=True)
        self.results = reverse("results", args=[self.quiz.pk])
        self.export = reverse("export_results", args=[self.quiz.pk])
        self.exam = reverse("exam", args=[self.quiz.code])

    def add(self, answers=None, score=0, name="Sam"):
        return Attempt.objects.create(quiz=self.quiz, name=name, receipt=uuid.uuid4(),
                                      score=score, answers=list(answers) if answers else None)

    def rows(self):
        response = self.client.get(self.export)
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertTrue(response.content.startswith(b"\xef\xbb\xbf"))
        return list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))

    def test_old_and_new_schema(self):
        q = dict(self.questions[0])
        del q["topic"]
        self.assertEqual(Question(**q).topic, "General")
        for label, expected in [(" ", "General"), ("  a   b ", "a b"), ("x"*60, "x"*60)]:
            self.assertEqual(Question(**q, topic=label).topic, expected)
        for invalid in ("x"*61, "a\x00b", 42):
            with self.assertRaises(ValueError):
                Question(**q, topic=invalid)

    def test_empty(self):
        page = self.client.get(self.results)
        self.assertContains(page, "Question-level insights will appear")
        self.assertContains(page, "\u2014", count=3)
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(percentage(0, 0), "\u2014")
        self.assertEqual(class_report([], [self.add()])["average"], "\u2014")

    def test_historical_and_partial_data(self):
        old = self.add(score=2)
        self.assertContains(self.client.get(self.results), "66.7%")
        receipt = self.client.get(self.exam + str(old.receipt) + "/")
        self.assertContains(receipt, "2 / 3")
        self.assertNotContains(receipt, "Topics to practise")
        self.add("BBB", 3)
        self.add("A", 0)
        page = self.client.get(self.results)
        self.assertContains(page, "1 of 3 submissions")
        self.assertContains(page, "Early results")
        self.assertContains(page, "strong performance across all classified topics")
        report = page.context["report"]
        self.assertEqual(report["average"], "55.6%")
        self.assertEqual(report["questions"][0]["total"], 1)
        self.assertFalse(report["questions"][0]["common"])
        self.assertEqual(len(self.rows()), 4)

    def test_boundaries_and_rounding(self):
        for points, total, status in [(4, 5, "Strong"), (1, 2, "Needs practice"),
                                      (7999, 10000, "Needs practice"),
                                      (4999, 10000, "Needs revision"), (0, 0, "No responses")]:
            self.assertEqual(performance(points, total)["status"], status)
        self.assertEqual(percentage(1, 3), "33.3%")

    def test_grouping_ties_and_escaping(self):
        self.add("ABA", 1)
        self.add("CBA", 1)
        page = self.client.get(self.results)
        report = page.context["report"]
        self.assertEqual([t["name"] for t in report["topics"]], ["General", "Data Types"])
        self.assertEqual([t["name"] for t in report["priorities"]], ["Data Types"])
        topic, = report["priorities"]
        self.assertEqual((topic["size"], topic["correct"], topic["total"]), (2, 2, 4))
        self.assertEqual(report["questions"][0]["common"], [("A", "<img>"), ("C", "three")])
        self.assertContains(page, "&lt;img&gt;")
        self.assertNotContains(page, "<img>")

    def test_recommendation_limit_and_general(self):
        questions = [dict(self.questions[0], topic=t) for t in ("B", "A", "D", "C")]
        report = class_report(questions, [self.add("AAAA")])
        self.assertEqual([t["name"] for t in report["priorities"]], ["A", "B", "C"])
        self.assertFalse(class_report([dict(questions[0], topic="GENERAL")],
                                      [self.add("A")])["priorities"])

    def test_privacy_scoring_and_replay(self):
        self.add("BBB", 3, "Private other name")
        student = Client()
        page = student.get(self.exam)
        self.assertNotContains(page, "Data Types")
        self.assertNotContains(page, "correct")
        data = {"ticket": page.context["ticket"], "name": "n"*80, "score": 3,
                "1": "A", "2": "A", "3": "A"}
        for changes in ({"name": "n"*81}, {"1": "E"}, {"name": " "}, {"3": ""}):
            student.post(self.exam, {**data, **changes})
        self.assertEqual(Attempt.objects.count(), 1)
        url = student.post(self.exam, data).url
        self.assertEqual(student.post(self.exam, {**data, "1": "B"}).url, url)
        attempt = Attempt.objects.get(name="n"*80)
        self.assertEqual((attempt.answers, attempt.score), (list("AAA"), 0))
        receipt = student.get(url)
        self.assertContains(receipt, "Data Types", count=1)
        for private in ("General", "Private other name", "two", "Class performance",
                        "Correct answer", "/mcp/", "Export CSV"):
            self.assertNotContains(receipt, private)
        self.assertEqual(student.get(self.exam + str(uuid.uuid4()) + "/").status_code, 404)

    def test_owner_only(self):
        outsider = Client()
        for path in (self.export, self.results):
            self.assertEqual(outsider.get(path).status_code, 302)
        outsider.force_login(User.objects.create_user("elsewhere"))
        for path in (self.export, self.results):
            self.assertEqual(outsider.get(path).status_code, 404)
        self.quiz.published = False
        self.quiz.save()
        self.assertEqual(self.client.get(self.export).status_code, 404)

    def test_csv_injection_unicode_time_and_quoting(self):
        for prefix in ("=", "+", "-", "@", "  =", "\t", "\r", "\ufeff  =", "\uff20"):
            self.add(name=prefix + "formula")
        special = '\u0938\u0940\u092e\u093e, "S"'
        a = self.add(score=1, name=special)
        Attempt.objects.filter(pk=a.pk).update(submitted=datetime(2024, 1, 1, 20, tzinfo=timezone.utc))
        rows = self.rows()
        self.assertEqual(len(rows[0]), 10)
        for row in rows[1:]:
            self.assertEqual(row[0], "'" + self.quiz.title)
            if row[1] != special:
                self.assertTrue(row[1].startswith("'"))
        self.assertEqual(next(row[2:] for row in rows if row[1] == special),
                         ["1", "3", "33.3%", "1", "2", "2024-01-02", "01:30:00", "IST (UTC+05:30)"])
