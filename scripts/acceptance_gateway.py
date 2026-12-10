"""Password-protected acceptance entry point; serves only the compiled UI."""
import base64
import binascii
import json
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response

HERE = Path(__file__).resolve().parents[1] / ".local-share"
DIST = HERE.parent / "frontend" / "dist"
credentials = json.loads((HERE / "credentials.json").read_text(encoding="utf-8-sig"))
HOP_HEADERS = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
               "te", "trailer", "transfer-encoding", "upgrade", "content-length",
               "content-encoding"}


@asynccontextmanager
async def lifespan(app):
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8000", timeout=660, trust_env=False) as client:
        app.state.client = client
        yield


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.middleware("http")
async def authenticate(request: Request, call_next):
    valid = False
    try:
        scheme, value = request.headers.get("authorization", "").split(" ", 1)
        username, password = base64.b64decode(value, validate=True).decode().split(":", 1)
        valid = (scheme.lower() == "basic"
                 and secrets.compare_digest(username.encode(), credentials["username"].encode())
                 and secrets.compare_digest(password.encode(), credentials["password"].encode()))
    except (ValueError, UnicodeError, binascii.Error):
        pass
    if not valid:
        return Response("Acceptance access requires a username and password.", status_code=401,
                        headers={"WWW-Authenticate": 'Basic realm="CRaaS Acceptance", charset="UTF-8"',
                                 "Cache-Control": "no-store"})
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    return response


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
async def api_proxy(path: str, request: Request):
    headers = {key: value for key, value in request.headers.items()
               if key.lower() not in HOP_HEADERS | {"host", "authorization", "cookie"}}
    try:
        upstream = await request.app.state.client.request(
            request.method, "/api/" + path, params=request.query_params,
            headers=headers, content=await request.body())
    except httpx.HTTPError:
        return JSONResponse({"detail": "Local API is unavailable"}, status_code=502)
    response_headers = {key: value for key, value in upstream.headers.items()
                        if key.lower() not in HOP_HEADERS and not key.lower().startswith("access-control-")}
    return Response(upstream.content, status_code=upstream.status_code, headers=response_headers)


@app.get("/{path:path}")
async def frontend(path: str):
    candidate = (DIST / path).resolve()
    if not candidate.is_relative_to(DIST.resolve()) or any(part.startswith(".") for part in Path(path).parts):
        return Response(status_code=404)
    if candidate.is_file():
        return FileResponse(candidate)
    if Path(path).suffix or path.startswith("assets/"):
        return Response(status_code=404)
    return FileResponse(DIST / "index.html")
