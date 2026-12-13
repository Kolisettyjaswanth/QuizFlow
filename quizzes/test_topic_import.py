from unittest import TestCase

from quizzes.schema import Question


class TopicImportTests(TestCase):
    def question(self, prompt, **kwargs):
        return Question(prompt=prompt, options=list("1234"), correct="B", **kwargs)

    def test_import(self):
        for topic in ({}, {"topic": "General"}, {"topic": ""}):
            q = self.question("[Variables] What prints?\n    print(y)", **topic)
            self.assertEqual(q.for_mcp_draft(), dict(
                prompt="What prints?\n    print(y)", topic="Variables",
                options=list("1234"), correct="B"))
            self.assertTrue(q.prompt.startswith("["))

    def test_explicit_topic_wins(self):
        q = self.question("[Loops] Example", topic="Python")
        self.assertEqual(q.for_mcp_draft(), q.model_dump())

    def test_preserve_other_prompts(self):
        for prompt in ("[1, 2] example", "[x] + [y]", "[x] is a list", "[Loops]", "Plain",
                       "[label](url)", "[a,b] test", "[" + "x"*61 + "] test"):
            q = self.question(prompt)
            self.assertEqual(q.for_mcp_draft(), q.model_dump())
