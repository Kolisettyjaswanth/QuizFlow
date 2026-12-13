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

    def test_editing_multiline_code_at_character_limits(self):
        q = Question(prompt="x" * 798 + "\r\ny", correct="A",
                     options=["x" * 298 + "\r\ny", "2", "3", "4"])
        self.assertEqual(q.prompt, "x" * 798 + "\ny")
        self.assertEqual(len(q.options[0]), 300)
        with self.assertRaises(ValueError):
            self.question("x" * 799 + "\r\ny")

    def test_equivalent_line_endings_are_duplicate_options(self):
        with self.assertRaises(ValueError):
            Question(prompt="Pick one", correct="B",
                     options=["a\nb", "a\r\nb", "c", "d"])

    def test_preserve_other_prompts(self):
        for prompt in ("[1, 2] example", "[x] + [y]", "[x] is a list", "[Loops]", "Plain",
                       "[label](url)", "[a,b] test", "[" + "x"*61 + "] test"):
            q = self.question(prompt)
            self.assertEqual(q.for_mcp_draft(), q.model_dump())
