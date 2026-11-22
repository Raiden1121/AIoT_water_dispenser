"""FastAPI application factory for the local water-dispenser web service."""
from __future__ import annotations

from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.staticfiles import StaticFiles

from .auth import (
    DEFAULT_SESSION_TTL_SECONDS,
    SESSION_COOKIE_NAME,
    AuthenticatedUser,
    AuthenticationDatabaseError,
    Authenticator,
    InvalidCredentialsError,
    InvalidSessionError,
    get_current_user,
    resolve_session_secret,
)
from .db import CURRENT_SCHEMA_VERSION, DEFAULT_APP_DB_PATH
from .routes import (
    DEFAULT_STATUS_MAX_AGE_SECONDS,
    StatusReader,
    create_api_router,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOGIN_TEMPLATE_DIRECTORY = PROJECT_ROOT / "web" / "templates"
STATIC_DIRECTORY = PROJECT_ROOT / "web" / "static"
AUTH_FAILURE_DETAIL = "帳號或密碼錯誤"
_REQUIRED_USER_COLUMNS = {
    "id",
    "username",
    "display_name",
    "password_hash",
    "role",
    "active",
}
_REQUIRED_V2_TABLES = {"dispense_sessions", "fault_events"}


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=1024)


def _validate_app_database_readonly(database_path: Path) -> None:
    """Require an existing, current app schema without creating or migrating it."""
    if not database_path.is_file():
        raise RuntimeError(f"應用資料庫不存在或不是一般檔案：{database_path}")

    connection: sqlite3.Connection | None = None
    try:
        database_uri = f"{database_path.resolve().as_uri()}?mode=ro"
        connection = sqlite3.connect(database_uri, uri=True, timeout=1.0)
        connection.execute("PRAGMA query_only=ON")
        version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if version != CURRENT_SCHEMA_VERSION:
            raise RuntimeError(
                f"應用資料庫 schema 版本為 {version}；請先使用本機帳號管理命令"
                f"初始化／升級至版本 {CURRENT_SCHEMA_VERSION}。"
            )

        user_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(users)").fetchall()
        }
        if not _REQUIRED_USER_COLUMNS.issubset(user_columns):
            raise RuntimeError("應用資料庫 schema 不相容：users 欄位不完整。")

        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        if not _REQUIRED_V2_TABLES.issubset(tables):
            raise RuntimeError("應用資料庫 schema 不相容：v2 資料表不完整。")
    except sqlite3.Error as exc:
        raise RuntimeError(f"無法唯讀驗證應用資料庫：{database_path}") from exc
    finally:
        if connection is not None:
            connection.close()


def _same_origin(request: Request) -> bool:
    origin = request.headers.get("origin")
    if not origin:
        return False
    try:
        parsed_origin = urlsplit(origin)
        parsed_request = urlsplit(str(request.base_url))
        if (
            parsed_origin.scheme not in ("http", "https")
            or not parsed_origin.hostname
            or parsed_origin.username is not None
            or parsed_origin.password is not None
            or parsed_origin.path not in ("", "/")
            or parsed_origin.query
            or parsed_origin.fragment
        ):
            return False
        origin_port = parsed_origin.port or (443 if parsed_origin.scheme == "https" else 80)
        request_port = parsed_request.port or (443 if parsed_request.scheme == "https" else 80)
        return (
            parsed_origin.scheme == parsed_request.scheme
            and parsed_origin.hostname.casefold() == (parsed_request.hostname or "").casefold()
            and origin_port == request_port
        )
    except ValueError:
        return False


def _require_same_origin(request: Request) -> None:
    if not _same_origin(request):
        raise HTTPException(status_code=403, detail="不允許的來源")


def create_app(
    db_path: str | Path = DEFAULT_APP_DB_PATH,
    *,
    session_secret: str | bytes | None = None,
    session_ttl_seconds: int = DEFAULT_SESSION_TTL_SECONDS,
    cookie_secure: bool = False,
    monotonic_clock: Callable[[], float] | None = None,
    status_reader: StatusReader | None = None,
    status_max_age_seconds: float = DEFAULT_STATUS_MAX_AGE_SECONDS,
) -> FastAPI:
    """Create the read-only API; secrets and a status reader come from local settings."""
    database_path = Path(db_path).expanduser()
    signing_key = resolve_session_secret(session_secret)
    authenticator_options = {"session_ttl_seconds": session_ttl_seconds}
    if monotonic_clock is not None:
        authenticator_options["monotonic_clock"] = monotonic_clock
    authenticator = Authenticator(database_path, signing_key, **authenticator_options)
    templates = Jinja2Templates(directory=str(LOGIN_TEMPLATE_DIRECTORY))

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        _validate_app_database_readonly(database_path)
        yield

    app = FastAPI(title="AIoT 智慧飲水機 API", lifespan=lifespan)
    app.state.authenticator = authenticator
    app.state.cookie_secure = bool(cookie_secure)

    def current_page_user(request: Request) -> AuthenticatedUser | RedirectResponse:
        try:
            return get_current_user(request)
        except HTTPException as exc:
            if exc.status_code == 401:
                return RedirectResponse(
                    url="/login",
                    status_code=303,
                    headers={"Cache-Control": "no-store"},
                )
            raise

    def render_page(template_name: str, request: Request, user: AuthenticatedUser):
        html = templates.get_template(template_name).render(request=request, user=user)
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})

    @app.get("/dashboard", response_class=HTMLResponse, include_in_schema=False)
    def dashboard_page(request: Request):
        user = current_page_user(request)
        if isinstance(user, RedirectResponse):
            return user
        return render_page("dashboard.html", request, user)

    @app.get("/admin", response_class=HTMLResponse, include_in_schema=False)
    def admin_page(request: Request):
        user = current_page_user(request)
        if isinstance(user, RedirectResponse):
            return user
        if user.role != "admin":
            raise HTTPException(
                status_code=403,
                detail="權限不足",
                headers={"Cache-Control": "no-store"},
            )
        return render_page("admin.html", request, user)

    @app.get("/login", response_class=HTMLResponse, include_in_schema=False)
    def login_page(request: Request):
        template = templates.get_template("login.html")
        return HTMLResponse(
            template.render(request=request),
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/login")
    def login(payload: LoginRequest, request: Request, response: Response):
        _require_same_origin(request)
        try:
            user, signed_session_id = authenticator.login(
                payload.username,
                payload.password,
            )
        except InvalidCredentialsError as exc:
            raise HTTPException(status_code=401, detail=AUTH_FAILURE_DETAIL) from exc
        except AuthenticationDatabaseError as exc:
            raise HTTPException(status_code=503, detail="身分服務暫時無法使用") from exc

        response.headers["Cache-Control"] = "no-store"
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=signed_session_id,
            max_age=authenticator.session_ttl_seconds,
            httponly=True,
            secure=app.state.cookie_secure,
            samesite="lax",
            path="/",
        )
        return {"user": user.public_dict()}

    @app.post("/logout", status_code=204)
    def logout(
        request: Request,
        response: Response,
        _user: AuthenticatedUser = Depends(get_current_user),
    ):
        _require_same_origin(request)
        authenticator.revoke(request.cookies.get(SESSION_COOKIE_NAME))
        response.delete_cookie(
            key=SESSION_COOKIE_NAME,
            path="/",
            httponly=True,
            secure=app.state.cookie_secure,
            samesite="lax",
        )
        return None

    @app.get("/api/auth/me")
    def current_session(
        response: Response,
        user: AuthenticatedUser = Depends(get_current_user),
    ):
        response.headers["Cache-Control"] = "no-store"
        return {"user": user.public_dict()}

    app.mount("/static", StaticFiles(directory=str(STATIC_DIRECTORY)), name="static")

    app.include_router(
        create_api_router(
            database_path,
            status_reader=status_reader,
            status_max_age_seconds=status_max_age_seconds,
            monotonic_clock=monotonic_clock,
        )
    )

    return app
