"""Image Studio API server: local FastAPI app, CKEY client and built web app."""
import logging
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.datastructures import Headers
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Receive, Scope, Send

from . import config, db, files, kol
from .api import router
from .executor import GraphError, executor
from .ckey_api import CkeyAPIError, ckey_client

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _host_name(host: str) -> str:
    return urlsplit(f"//{host.strip()}").hostname or ""


class LocalOnly:
    """Serves only this machine's own pages and rejects cross-site API changes."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        origin = headers.get("origin")
        problem = None
        if _host_name(headers.get("host", "")) not in LOCAL_HOSTS:
            problem = (400, "Open Image Studio at http://127.0.0.1:4747")
        elif (
            scope["method"] not in SAFE_METHODS
            and origin is not None
            and urlsplit(origin).netloc.lower() != headers.get("host", "").lower()
        ):
            problem = (403, "Other websites can't use Image Studio")
        elif (
            scope["path"].startswith("/api/")
            and headers.get("sec-fetch-site") == "cross-site"
            and headers.get("sec-fetch-mode") != "navigate"
        ):
            problem = (403, "Other websites can't use Image Studio")
        if problem:
            await JSONResponse({"error": problem[1]}, status_code=problem[0])(scope, receive, send)
            return

        async def send_no_framing(message: dict) -> None:
            if message["type"] == "http.response.start":
                message["headers"] = [
                    *message.get("headers", []),
                    (b"x-frame-options", b"DENY"),
                    (b"content-security-policy", b"frame-ancestors 'none'"),
                ]
            await send(message)

        await self.app(scope, receive, send_no_framing)


@asynccontextmanager
async def lifespan(_: FastAPI):
    for folder in (config.UPLOADS_DIR, config.THUMBS_DIR):
        folder.mkdir(parents=True, exist_ok=True)
    db.init()
    kol.register_available_assets(config.DEFAULT_KOL_DIR)
    files.purge_trash()
    config.DEFAULT_FOLDER.expanduser().mkdir(parents=True, exist_ok=True)
    configured_folder = str(config.DEFAULT_FOLDER.expanduser().resolve())
    if db.get_setting("defaultFolder") != configured_folder:
        db.set_setting("defaultFolder", configured_folder)
        db.upsert_folder(configured_folder, config.DEFAULT_FOLDER.name, touch=True)
    executor.recover()
    await ckey_client.start()
    try:
        yield
    finally:
        await ckey_client.stop()


app = FastAPI(title="Image Studio · CKEY API", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(LocalOnly)


@app.exception_handler(StarletteHTTPException)
async def http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    return JSONResponse({"error": str(exc.detail)}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    first = exc.errors()[0] if exc.errors() else {}
    where = ".".join(str(item) for item in first.get("loc", [])[1:])
    return JSONResponse({"error": f"Invalid {where or 'request'}: {first.get('msg', 'check the values')}"}, status_code=422)


@app.exception_handler(GraphError)
async def graph_error(_: Request, exc: GraphError) -> JSONResponse:
    return JSONResponse({"error": str(exc)}, status_code=400)


@app.exception_handler(CkeyAPIError)
async def ckey_error(_: Request, exc: CkeyAPIError) -> JSONResponse:
    return JSONResponse({"error": str(exc)}, status_code=502)


@app.exception_handler(Exception)
async def unexpected_error(_: Request, exc: Exception) -> JSONResponse:
    logging.getLogger("studio.api").exception("Unexpected request failure")
    lines = str(exc).strip().splitlines()
    return JSONResponse({"error": f"Something went wrong: {(lines[0] if lines else type(exc).__name__)[:200]}"}, status_code=500)


app.include_router(router)


@app.get("/{path:path}", include_in_schema=False)
async def web_app(path: str) -> FileResponse:
    if path.startswith("api/"):
        raise HTTPException(404, "Not found")
    root = config.STATIC_DIR.resolve()
    candidate = (root / path).resolve()
    if path and candidate.is_file() and root in candidate.parents:
        immutable = path.startswith("assets/")
        cache = "public, max-age=31536000, immutable" if immutable else "no-cache"
        return FileResponse(candidate, headers={"Cache-Control": cache})
    index = root / "index.html"
    if not index.is_file():
        raise HTTPException(404, "The web app isn't built (npm run build in frontend/)")
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
