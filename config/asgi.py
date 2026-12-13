import os, re, secrets
from contextvars import ContextVar
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
web = get_asgi_application()

from django.contrib.auth.models import User
from django.db import close_old_connections
from asgiref.sync import sync_to_async
from django.conf import settings
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.server import Settings as MCPSettings
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import Response
from starlette.datastructures import Headers
from quizzes.models import Quiz
from quizzes.connector import connector_path
from quizzes.schema import Title, Questions

owner = ContextVar("owner")
hosts = [settings.HOST, f"{settings.HOST}:443"] if settings.HOST else [
    "localhost", "127.0.0.1", "localhost:*", "127.0.0.1:*"
]
# Resolve the SDK's forward reference to FastMCP before reading environment settings.
MCPSettings.model_rebuild()
server = FastMCP(
    "QuizFlow",
    stateless_http=True,
    json_response=True,
    streamable_http_path="/",
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=hosts,
        allowed_origins=["https://claude.ai", "https://www.claude.ai"],
    ),
)


@server.tool()
async def create_quiz(title: Title, questions: Questions) -> str:
    """Save a new private draft for trainer review. Supply 1 to 30 questions with four distinct options in A to D order and the correct letter. When appropriate, add a concise topic to each question and reuse consistent labels across questions. Never publishes."""
    try:
        quiz = await Quiz.objects.acreate(
            owner_id=owner.get(), title=title, questions=[q.for_mcp_draft() for q in questions]
        )
    finally:
        # MCP requests run outside Django's request_finished signal.
        await sync_to_async(close_old_connections)()
    return f"Draft #{quiz.pk} saved with {len(questions)} questions. Refresh QuizFlow to review and publish."


mcp = server.streamable_http_app()


async def application(scope, receive, send):
    if scope["type"] == "lifespan":
        return await mcp(scope, receive, send)
    if scope["type"] != "http":
        return await send({"type": "websocket.close", "code": 1008})
    path = scope["path"].rstrip("/")
    if not path.startswith("/mcp/"):
        return await web(scope, receive, send)
    headers = Headers(scope=scope)
    proto = headers.get("x-forwarded-proto", scope["scheme"]).split(",")[0].strip()
    if settings.HOST and proto != "https":
        return await Response(status_code=403)(scope, receive, send)
    match = re.fullmatch(r"/mcp/([1-9][0-9]{0,9})/[a-f0-9]{64}", path)
    if not match or int(match[1]) > 2147483647:
        return await Response(status_code=404)(scope, receive, send)
    try:
        user = await User.objects.filter(pk=match[1], is_active=True).afirst()
    finally:
        await sync_to_async(close_old_connections)()
    if not user or not secrets.compare_digest(path, connector_path(user)):
        return await Response(status_code=404)(scope, receive, send)
    token = owner.set(user.pk)
    try:
        await mcp(dict(scope, path="/", raw_path=b"/"), receive, send)
    finally:
        owner.reset(token)
