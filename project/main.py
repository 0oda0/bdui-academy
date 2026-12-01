import hmac
import os
import re
from contextlib import asynccontextmanager
from fastapi import FastAPI, Header, Depends, HTTPException, Response, Request
from fastapi.responses import JSONResponse
from models import CreateScreen, ScreenConfig, Missing, Conflict, ProjectionPending
from repository import Repository

def create_app(repo=None, token=None):
    admin_token = token or os.environ.get("ADMIN_TOKEN")
    if not admin_token:
        raise RuntimeError("ADMIN_TOKEN must be set")

    @asynccontextmanager
    async def lifespan(app):
        owned = repo is None
        app.state.repo = repo if repo is not None else Repository()
        try:
            yield
        finally:
            if owned:
                app.state.repo.close()

    app = FastAPI(title="BDUI Lab", version="1.0", lifespan=lifespan)

    def require_admin(authorization: str = Header(default="")):
        expected = "Bearer " + admin_token
        if not hmac.compare_digest(authorization.encode(), expected.encode()):
            raise HTTPException(401, "valid admin token required",
                                headers={"WWW-Authenticate": "Bearer"})

    def version(if_match: str | None = Header(default=None)):
        if if_match is None:
            raise HTTPException(428, "If-Match required, for example: \"1\"")
        if not re.fullmatch(r'"[1-9][0-9]*"', if_match) or len(if_match) > 20:
            raise HTTPException(400, "expected a quoted positive version")
        value = int(if_match[1:-1])
        if value > 9223372036854775807:
            raise HTTPException(400, "version out of range")
        return value

    @app.exception_handler(Missing)
    async def missing(request, exc):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(Conflict)
    async def conflict(request, exc):
        return JSONResponse(status_code=412, content={"detail": str(exc)})

    @app.exception_handler(ProjectionPending)
    async def pending(request, exc):
        return JSONResponse(status_code=503, content={"detail": str(exc)},
                            headers={"Retry-After": "1"})

    def metadata(row, response):
        response.headers["ETag"] = f'"{row["version"]}"'
        response.headers["Cache-Control"] = "no-store"
        return row

    @app.get("/health/live")
    def health():
        return {"status": "alive"}

    @app.post("/screens", status_code=201, dependencies=[Depends(require_admin)])
    def create(body: CreateScreen, response: Response):
        try:
            row = app.state.repo.create(body.slug, body.config.model_dump())
        except Conflict as exc:
            raise HTTPException(409, str(exc)) from exc
        return metadata(row, response)

    @app.get("/screens/{slug}", dependencies=[Depends(require_admin)])
    def draft(slug: str, response: Response):
        return metadata(app.state.repo.get(slug), response)

    @app.put("/screens/{slug}", dependencies=[Depends(require_admin)])
    def edit(slug: str, body: ScreenConfig, response: Response, expected: int = Depends(version)):
        return metadata(app.state.repo.edit(slug, expected, body.model_dump()), response)

    @app.post("/screens/{slug}/publish", status_code=202, dependencies=[Depends(require_admin)])
    def publish(slug: str, response: Response, expected: int = Depends(version)):
        return metadata(app.state.repo.publish(slug, expected), response)

    @app.get("/render/{slug}")
    def render(slug: str, request: Request):
        result = app.state.repo.render(slug)
        etag = f'"{result["version"]}"'
        headers = {"ETag": etag, "Cache-Control": "no-cache"}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=headers)
        return JSONResponse(content=result, headers=headers)

    return app
