"""Run with Python and beautifulsoup4. All data lives in a temporary SQLite file."""
import asyncio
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


async def create(url, headers=None):
    async with httpx.AsyncClient(headers=headers, trust_env=False, timeout=15) as client:
        async with streamable_http_client(url, http_client=client) as (read, write, _):
            async with ClientSession(read, write) as session:
                info = await session.initialize()
                assert info.serverInfo.name == "QuizFlow"
                tools = (await session.list_tools()).tools
                assert [t.name for t in tools] == ["create_quiz"]
                schema = tools[0].inputSchema
                assert set(schema["required"]) == {"title", "questions"}
                print("MCP initialized, single tool discovered", info.protocolVersion)
                for invalid in [
                    [], QUESTIONS * 7,
                    [dict(QUESTIONS[0], correct="E")],
                    [dict(QUESTIONS[0], options=["a", "b", "c"])],
                    [dict(QUESTIONS[0], options=["a", "b", "c", " A "])],
                    [dict(QUESTIONS[0], prompt=" ")],
                ]:
                    rejected = await session.call_tool(
                        "create_quiz", {"title": "Invalid", "questions": invalid}
                    )
                    assert rejected.isError
                result = await session.call_tool(
                    "create_quiz", {"title": "Python Basics", "questions": QUESTIONS}
                )
                assert not result.isError
                match = re.search(r"Draft #(\d+) saved with 5 questions", result.content[0].text)
                assert match
                print("Six invalid calls rejected, Python Basics saved")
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
            for _ in range(100):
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


def main():
    if not __debug__:
        raise RuntimeError("Run without -O so validation is enabled")
    with TemporaryDirectory() as directory:
        env = dict(os.environ, APP_HOST="", RENDER_EXTERNAL_HOSTNAME="",
                   DJANGO_SETTINGS_MODULE="config.settings", TRAINER_USERNAME="audit",
                   TRAINER_PASSWORD=secrets.token_urlsafe(24),
                   DATABASE_URL="sqlite:///" + Path(directory, "smoke.sqlite3").as_posix())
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
                client.post("/logout/", data=form(page(client.get("/"))))
                other = login(client, "second", env["TRAINER_PASSWORD"])
                assert "No assessments yet" in other.text
                assert client.get(results).status_code == 404
                assert other.select_one(".copy")["value"] != url
        run(env, "setuptrainer")
        with serve(env) as base, httpx.Client(base_url=base, follow_redirects=True, trust_env=False) as client:
            assert "Python Basics" in page(client.get(link)).text
            login(client, "audit", env["TRAINER_PASSWORD"])
            verify(client, results)
            run(env, "shell", "-c", "from django.contrib.auth.models import User; "
                "u=User.objects.get(username='audit'); u.set_unusable_password(); u.save()")
            assert client.post(httpx.URL(url).path, json={}).status_code == 404
            print("Restart persistence and connector revocation passed")


if __name__ == "__main__":
    main()
