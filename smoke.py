import asyncio, httpx, os
from bs4 import BeautifulSoup
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def create(url):
    async with streamable_http_client(url) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            assert [t.name for t in tools.tools] == ["create_quiz"]
            result = await session.call_tool(
                "create_quiz",
                {
                    "title": "Python loops",
                    "questions": [
                        dict(
                            prompt=f"How many iterations in range({n})?",
                            options=["0", "1", "2", "3"],
                            correct=letter,
                        )
                        for n, letter in [(2, "C"), (3, "D")]
                    ],
                },
            )
            assert not result.isError, result.content
            print("MCP draft created")


def form(page):
    return {
        i["name"]: i.get("value", i.text)
        for i in page.select("input[name],textarea")
        if i.get("type") != "radio" or i.has_attr("checked")
    }


def page(r):
    r.raise_for_status()
    return BeautifulSoup(r.text, "html.parser")


base = "http://127.0.0.1:8000"
c = httpx.Client(base_url=base, follow_redirects=True)
login = page(c.get("/"))
home = page(
    c.post(
        "/login/",
        data={
            **form(login),
            "username": os.environ["TEST_USER"],
            "password": os.environ["TEST_PASS"],
        },
    )
)
asyncio.run(create(home.select_one(".copy")["value"]))
edit = page(c.get("/")).select_one('a[href^="/edit/"]')["href"]
data = form(page(c.get(edit)))
assert data["correct1"] == "C" and data["correct2"] == "D"
data.update(title="Loops • practice", action="publish")
results = page(c.post(edit, data=data))
link = results.select_one(".copy")["value"]
s = httpx.Client(follow_redirects=True)
exam = page(s.get(link))
result = page(
    s.post(link, data={**form(exam), "name": "Test student", "1": "C", "2": "A"})
)
assert "1 / 2" in result.text
assert (
    "Test student"
    in page(c.get(page(c.get("/")).select_one('a[href^="/results/"]')["href"])).text
)
print("Trainer login, edit, publish, student score and trainer results passed")
