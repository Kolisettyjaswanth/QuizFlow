"""Run with Python and beautifulsoup4. All data lives in a temporary SQLite file."""
import asyncio
import csv
import io
import os
import re
import secrets
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from bs4 import BeautifulSoup
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

QUESTIONS = [
    dict(prompt="What is 2 + 2?", options=["3", "4", "5", "6"], correct="B"),
    dict(prompt="First list index?", options=["0", "1", "2", "3"], correct="A"),
    dict(prompt="What does len('cat') return?", options=["1", "2", "3", "4"], correct="C"),
    dict(prompt="Which is a tuple?", options=["{}", "[]", "1", "(1,)"], correct="D"),
    dict(prompt="Which loop prints 0 and 1?", options=[
        "for i in range(2):\n    print(i)", "pass", "print(2)", "print(0)"
    ], correct="A"),
]


FUNDAMENTALS = [
    dict(topic="Variables", prompt="Which assignment sets x to 1?",
         options=["x = 1", "x == 1", "1 = x", "x = 2"], correct="A"),
    dict(topic="Variables", prompt="Which is a valid variable name?",
         options=["2x", "x2", "x-y", "for"], correct="B"),
    dict(topic="Loops", prompt="How many iterations in range(2)?",
         options=["0", "1", "2", "3"], correct="C"),
    dict(topic="Functions", prompt="Which keyword defines a function?",
         options=["define", "fn", "func", "def"], correct="D"),
    dict(topic="Functions", prompt="Which keyword sends a value back to the caller?",
         options=["return", "print", "pass", "break"], correct="A"),
]


async def create(url, headers=None, *, title="Python Basics", questions=QUESTIONS):
    async with httpx.AsyncClient(headers=headers, trust_env=False, timeout=15) as client:
        async with streamable_http_client(url, http_client=client) as (read, write, _):
            async with ClientSession(read, write) as session:
                info = await session.initialize()
                assert info.serverInfo.name == "QuizFlow"
                tools = (await session.list_tools()).tools
                assert [t.name for t in tools] == ["create_quiz"]
                schema = tools[0].inputSchema
                assert set(schema["required"]) == {"title", "questions"}
                question = schema["$defs"]["Question"]
                assert "topic" in question["properties"] and "topic" not in question["required"]
                assert set(question["required"]) == {"prompt", "options", "correct"}
                print("MCP initialized, single tool discovered", info.protocolVersion)
                for invalid in [
                    [], QUESTIONS * 7,
                    [dict(QUESTIONS[0], correct="E")],
                    [dict(QUESTIONS[0], options=["a", "b", "c"])],
                    [dict(QUESTIONS[0], options=["a", "b", "c", " A "])],
                    [dict(QUESTIONS[0], prompt=" ")],
                    [{"prompt": "Missing options and answer"}],
                    [dict(QUESTIONS[0], options=["a\nb", "a\r\nb", "c", "d"])],
                ]:
                    rejected = await session.call_tool(
                        "create_quiz", {"title": "Invalid", "questions": invalid}
                    )
                    assert rejected.isError
                result = await session.call_tool(
                    "create_quiz", {"title": title, "questions": questions}
                )
                assert not result.isError
                match = re.search(r"Draft #(\d+) saved with 5 questions", result.content[0].text)
                assert match
                print("Eight invalid calls rejected, draft saved")
                return match[1]


def form(doc):
    return {
        i["name"]: i.get("value", i.text)
        for i in doc.select("input[name],textarea")
        if i.get("type") != "radio" or i.has_attr("checked")
    }


def page(response):
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


def login(client, username, password):
    data = form(page(client.get("/login/")))
    return page(client.post("/login/", data=dict(data, username=username, password=password)))


def verify(client, results):
    table = page(client.get(results))
    assert {row.select("td")[0].text: row.select("td")[2].text
            for row in table.select("tbody tr")} == {
        "Student A": "5 / 5", "Student B": "3 / 5", "Student C": "0 / 5"
    }
    assert "Results (3)" in table.text
    assert "3 submissions" in page(client.get("/")).text


def exercise(client, student, username, password, headers=None):
    assert not login(client, username, "incorrect").select_one(".copy")
    home = login(client, username, password)
    connector = home.select_one(".copy")["value"]
    # For local proxy checks send requests to loopback with the public Host header.
    def local(url):
        return httpx.URL(url).path

    url = str(client.base_url.join(local(connector)))
    bad = url[:-1] + ("0" if url[-1] != "0" else "1")
    assert client.post(bad, json={}).status_code == 404
    assert client.post(url, headers={"Origin": "https://invalid.example"}, json={}).status_code == 403
    assert client.post(url, headers={"Host": "invalid.example"}, json={}).status_code == 421
    pk = asyncio.run(create(url, headers))
    edit = f"/edit/{pk}/"
    results = f"/results/{pk}/"
    dashboard = page(client.get("/"))
    assert "Invalid" not in dashboard.text and "Python Basics" in dashboard.text
    assert dashboard.select_one('a[href^="/edit/"]')["href"] == edit
    assert client.get(results).status_code == 404
    assert student.get(edit).url.path == "/login/"
    data = form(page(client.get(edit)))
    assert data["correct1"] == "B"
    data.update(prompt1="What is 2 + 3?", correct1="C", action="save")
    saved = form(page(client.post(edit, data=data)))
    assert saved["prompt1"] == data["prompt1"] and saved["correct1"] == "C"
    assert saved["A5"] == QUESTIONS[4]["options"][0]
    published = page(client.post(edit, data=dict(saved, action="publish")))
    link = local(published.select_one(".copy")["value"])
    for name, choices, score in [
        ("Student A", "CACDA", 5), ("Student B", "CACAB", 3), ("Student C", "ABBAB", 0)
    ]:
        exam = page(student.get(link))
        assert "correct" not in str(exam) and not exam.select("[checked]")
        answers = dict(form(exam), name=name)
        answers.update({str(i): a for i, a in enumerate(choices, 1)})
        if score == 5:
            for invalid in [dict(answers, name=" "), dict(answers, **{"1": ""})]:
                assert page(student.post(link, data=invalid)).select_one(".error")
        receipt = student.post(link, data=answers)
        assert f"{name}, your score is {score} / 5" in page(receipt).text
        assert student.post(link, data=answers).url == receipt.url
        assert f"{score} / 5" in page(student.get(receipt.url)).text
    verify(client, results)
    print("Edit, publish, invalid forms, scores 5/5, 3/5, 0/5, retries and counts passed")
    return link, results, url


def verify_insights(client, path):
    doc = page(client.get(path))
    assert [el.text for el in doc.select(".metrics strong")] == ["5", "44%", "100%", "0%"]
    assert "5 of 5 submissions" in doc.text and "Early results" not in doc.text
    assert [n.text for n in doc.select(".revisit strong")] == ["Functions", "Loops", "Variables"]
    assert [n.text for n in doc.select(".topic strong")] == ["Functions", "Loops", "Variables"]
    assert [n.text for n in doc.select(".topic b")] == ["20%", "40%", "70%"]
    for row, expected in zip(doc.select(".topic"), ["2 of 10", "2 of 5", "7 of 10"], strict=True):
        assert expected in row.text
    assert [n.text for n in doc.select(".question b")] == ["80%", "60%", "40%", "20%", "20%"]
    for row, expected in zip(doc.select(".question"), [
        ["B. x == 1"], ["C. x-y"], ["A. 0"], ["A. define", "B. fn"], ["B. print", "C. pass"]
    ], strict=True):
        assert [n.text for n in row.select(".mistake .code")] == expected
    response = client.get(path + "export.csv")
    response.raise_for_status()
    records = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert len(records) == 5
    for record, letter, score in zip(reversed(records), "ABCDE", [5, 3, 2, 1, 0], strict=True):
        assert record["Assessment title"] == "Python Fundamentals Assessment"
        assert record["Student name"] == "Student " + letter
        assert record["Score"] == record["Correct answers"] == str(score)
        assert record["Incorrect answers"] == str(5 - score)
        assert record["Percentage"] == f"{score * 20}%"
    print("Class 44%, topics 20/40/70%, questions 80/60/40/20/20%, mistakes and CSV passed")


SUBMISSIONS = ["ABCDA", "ABCAB", "ABABC", "ACBAB", "BCABC"]


def verify_stored_answers():
    from quizzes.models import Attempt

    stored = Attempt.objects.filter(
        quiz__title="Python Fundamentals Assessment"
    ).order_by("pk").values_list("answers", flat=True)
    assert list(stored) == [list(choices) for choices in SUBMISSIONS]
    print("All 25 answer positions preserved")


def exercise_insights(client, student, url):
    questions = [q.copy() for q in FUNDAMENTALS]
    # Exercise both import paths through the SDK, then review before publishing.
    questions[0].pop("topic")
    questions[0]["prompt"] = "[Variables] " + questions[0]["prompt"]
    questions[1]["prompt"] = "[Python] " + questions[1]["prompt"]
    pk = asyncio.run(create(url, title="Python Fundamentals Assessment", questions=questions))
    edit, results = f"/edit/{pk}/", f"/results/{pk}/"
    data = form(page(client.get(edit)))
    assert data["topic1"] == "Variables" and data["prompt1"] == FUNDAMENTALS[0]["prompt"]
    assert data["topic2"] == "Variables" and data["prompt2"] == questions[1]["prompt"]
    data.update(prompt2="Which Python variable name is valid?", topic2="  variables ", action="save")
    saved = form(page(client.post(edit, data=data)))
    assert saved["topic2"] == "variables" and saved["prompt2"] == data["prompt2"]
    published = page(client.post(edit, data=dict(saved, action="publish")))
    link = published.select_one(".copy")["value"]
    assert student.get(results + "export.csv").url.path == "/login/"
    for letter, choices, score in zip("ABCDE", SUBMISSIONS,
                                      [5, 3, 2, 1, 0], strict=True):
        answers = form(page(student.get(link)))
        answers.update({str(i): a for i, a in enumerate(choices, 1)})
        answers.update(name="Student " + letter, score="5")
        receipt = page(student.post(link, data=answers))
        assert f"Student {letter}, your score is {score} / 5" in receipt.text
        assert f"{20 * score}%" in receipt.text and "Export CSV" not in receipt.text
        assert ("Functions" in receipt.text) == (score < 5)
        assert ("Loops" in receipt.text) == (score < 3)
        assert ("Variables" in receipt.text) == (score < 2)
    verify_insights(client, results)
    return results


def run(env, *args):
    subprocess.run([sys.executable, "manage.py", *args], env=env, check=True)


@contextmanager
def serve(env, headers=None):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    process = subprocess.Popen([
        sys.executable, "-m", "uvicorn", "config.asgi:application", "--port", str(port),
        "--lifespan", "on", "--no-access-log", "--log-level", "warning",
    ], env=env)
    try:
        with httpx.Client(base_url=base, headers=headers, trust_env=False) as probe:
            for _ in range(600):
                if process.poll() is not None:
                    raise RuntimeError("Uvicorn exited")
                try:
                    assert probe.get("/login/").status_code == 200
                    break
                except httpx.ConnectError:
                    time.sleep(0.1)
            else:
                raise TimeoutError("Uvicorn startup")
        yield base
    finally:
        process.terminate()
        process.wait(timeout=10)


def check_upgrade(env):
    """Use only a fresh disposable database, before the HTTP acceptance tests."""
    run(env, "migrate", "auth", "--verbosity", "0")
    run(env, "migrate", "sessions", "--verbosity", "0")
    run(env, "migrate", "quizzes", "0001", "--verbosity", "0")
    run(env, "shell", "-c", "from smoke import verify_upgrade; verify_upgrade()")


def verify_upgrade():
    """Exercise actual previous-schema rows inside the isolated Django process."""
    import uuid
    from django.contrib.auth.models import User
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor
    from django.test import Client
    from quizzes.connector import connector_path
    from quizzes.models import Attempt, Quiz
    from django.core.management import call_command

    state = MigrationExecutor(connection).loader.project_state([("quizzes", "0001_initial")])
    OldQuiz = state.apps.get_model("quizzes", "Quiz")
    OldAttempt = state.apps.get_model("quizzes", "Attempt")
    password = os.environ["TRAINER_PASSWORD"]
    owner = User.objects.create_user("legacy", password=password)
    url = connector_path(owner)
    question = dict(prompt="First index?", options=["0", "1", "2", "3"], correct="A")
    quiz = OldQuiz.objects.create(owner_id=owner.pk, title="Legacy", published=True, questions=[question])
    draft = OldQuiz.objects.create(owner_id=owner.pk, title="Old draft", questions=[question])
    old = OldAttempt.objects.create(quiz=quiz, name="Previous", score=1, receipt=uuid.uuid4())
    client = Client(HTTP_HOST="localhost")
    assert client.login(username="legacy", password=password)
    call_command("migrate", interactive=False, verbosity=0)
    assert connector_path(User.objects.get(pk=owner.pk)) == url
    assert Quiz.objects.get(pk=quiz.pk).code == quiz.code
    assert Quiz.objects.get(pk=draft.pk).questions == [question]
    saved = Attempt.objects.get(pk=old.pk)
    assert saved.answers is None and saved.score == 1 and saved.name == old.name
    assert saved.submitted == old.submitted and saved.receipt == old.receipt
    assert client.get("/").status_code == 200
    assert client.login(username="legacy", password=password)
    assert client.get(f"/edit/{draft.pk}/").status_code == 200
    assert client.get(f"/exam/{quiz.code}/").status_code == 200
    receipt = client.get(f"/exam/{quiz.code}/{old.receipt}/")
    assert b"1 / 1" in receipt.content and b"Topics to practise" not in receipt.content
    report = client.get(f"/results/{quiz.pk}/")
    assert b"0 of 1 submissions" in report.content and b"100%" in report.content
    assert b"Previous" in client.get(f"/results/{quiz.pk}/export.csv").content
    edited = dict(revision=0, title="Old draft", prompt1="First index?", correct1="A",
                  A1="0", B1="1", C1="2", D1="3", action="save")
    assert client.post(f"/edit/{draft.pk}/", edited).status_code == 302
    assert Quiz.objects.get(pk=draft.pk).questions == [dict(question, topic="General")]
    print("Legacy login, session, connector, IDs, links, draft, receipt and score preserved")


def main():
    if not __debug__:
        raise RuntimeError("Run without -O so validation is enabled")
    with TemporaryDirectory() as directory:
        env = dict(os.environ, APP_HOST="", RENDER_EXTERNAL_HOSTNAME="",
                   DJANGO_SETTINGS_MODULE="config.settings", TRAINER_USERNAME="audit",
                   TRAINER_PASSWORD=secrets.token_urlsafe(24),
                   DATABASE_URL="sqlite:///" + Path(directory, "smoke.sqlite3").as_posix())
        check_upgrade(env)
        run(env, "migrate", "--noinput", "--verbosity", "0")
        run(dict(env, TRAINER_USERNAME="second"), "setuptrainer")
        with serve(env) as base:
            with httpx.Client(base_url=base, follow_redirects=True, trust_env=False) as client, \
                    httpx.Client(base_url=base, follow_redirects=True, trust_env=False) as student:
                registration = form(page(client.get("/signup/")))
                registration.update(username="audit", email="audit@example.org",
                                    password1=env["TRAINER_PASSWORD"],
                                    password2=env["TRAINER_PASSWORD"])
                workspace = page(client.post("/signup/", data=registration))
                assert workspace.select_one(".copy") and "No assessments yet" in workspace.text
                client.post("/logout/", data=form(workspace))
                print("Trainer signup and private workspace passed")
                link, results, url = exercise(client, student, "audit", env["TRAINER_PASSWORD"])
                insights = exercise_insights(client, student, url)
                client.post("/logout/", data=form(page(client.get("/"))))
                other = login(client, "second", env["TRAINER_PASSWORD"])
                assert "No assessments yet" in other.text
                assert client.get(results).status_code == 404
                assert client.get(insights).status_code == 404
                assert client.get(insights + "export.csv").status_code == 404
                assert other.select_one(".copy")["value"] != url
        run(env, "shell", "-c", "from smoke import verify_stored_answers; verify_stored_answers()")
        run(env, "setuptrainer")
        with serve(env) as base, httpx.Client(base_url=base, follow_redirects=True, trust_env=False) as client:
            assert "Python Basics" in page(client.get(link)).text
            login(client, "audit", env["TRAINER_PASSWORD"])
            verify(client, results)
            verify_insights(client, insights)
            run(env, "shell", "-c", "from django.contrib.auth.models import User; "
                "u=User.objects.get(username='audit'); u.set_unusable_password(); u.save()")
            assert client.post(httpx.URL(url).path, json={}).status_code == 404
            print("Restart persistence and connector revocation passed")


if __name__ == "__main__":
    main()
