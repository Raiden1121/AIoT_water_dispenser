"""Local-only user administration commands; no web registration endpoint."""
from __future__ import annotations

import argparse
from contextlib import closing
import getpass
from pathlib import Path
import sqlite3
import sys
from typing import Callable, Sequence

from .db import DEFAULT_APP_DB_PATH, open_app_db
from .passwords import hash_password


def _positive_integer(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("必須輸入正整數") from exc
    if parsed <= 0:
        raise argparse.ArgumentTypeError("必須輸入正整數")
    return parsed


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="本機管理應用帳號；密碼會透過 getpass 提示輸入。"
    )
    parser.add_argument(
        "--app-db",
        type=Path,
        default=DEFAULT_APP_DB_PATH,
        help=f"應用 SQLite 路徑（預設：{DEFAULT_APP_DB_PATH}）",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    create = commands.add_parser("create", help="建立一般使用者或管理員帳號")
    create.add_argument("--username", required=True)
    create.add_argument("--display-name", required=True)
    create.add_argument("--role", choices=("user", "admin"), default="user")

    disable = commands.add_parser("disable", help="停用帳號")
    disable.add_argument("--user-id", required=True, type=_positive_integer)

    bind = commands.add_parser("bind", help="將已註冊 people.id 綁定至帳號")
    bind.add_argument("--user-id", required=True, type=_positive_integer)
    bind.add_argument("--person-id", required=True, type=_positive_integer)
    bind.add_argument(
        "--face-db",
        required=True,
        type=Path,
        help="既有人臉 SQLite 路徑；只讀查驗 people.id，不載入特徵",
    )
    return parser


def _create_user(
    app_database: Path,
    username: str,
    display_name: str,
    role: str,
    password_reader: Callable[[str], str],
) -> int:
    username = username.strip()
    display_name = display_name.strip()
    if not username or not display_name:
        raise ValueError("username 與 display_name 不可為空白")

    password = password_reader("新密碼：")
    confirmation = password_reader("再次輸入新密碼：")
    if not password:
        raise ValueError("密碼不可為空")
    if password != confirmation:
        raise ValueError("兩次輸入的密碼不一致")
    encoded_hash = hash_password(password)

    with closing(open_app_db(app_database)) as connection:
        try:
            cursor = connection.execute(
                """
                INSERT INTO users(username, display_name, password_hash, role, active)
                VALUES (?, ?, ?, ?, 1)
                """,
                (username, display_name, encoded_hash, role),
            )
            user_id = int(cursor.lastrowid)
            connection.commit()
        except sqlite3.IntegrityError as exc:
            connection.rollback()
            raise ValueError("帳號已存在或欄位不符合資料庫限制") from exc
    return user_id


def _disable_user(app_database: Path, user_id: int) -> None:
    with closing(open_app_db(app_database)) as connection:
        row = connection.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            raise LookupError(f"找不到 user_id={user_id}")
        connection.execute("UPDATE users SET active = 0 WHERE id = ?", (user_id,))
        connection.commit()


def _ensure_distinct_databases(app_database: Path, face_database: Path) -> None:
    """Reject identical, symlinked, or hard-linked app and face database paths."""
    app_path = Path(app_database).expanduser()
    face_path = Path(face_database).expanduser()
    try:
        if app_path.resolve(strict=False) == face_path.resolve(strict=False):
            raise ValueError("應用資料庫與人臉資料庫必須是不同檔案")
        if app_path.exists() and face_path.exists() and app_path.samefile(face_path):
            raise ValueError("應用資料庫與人臉資料庫必須是不同檔案")
    except OSError as exc:
        raise ValueError("無法確認應用資料庫與人臉資料庫是否為不同檔案") from exc


def _bind_user(
    app_database: Path,
    face_database: Path,
    user_id: int,
    person_id: int,
) -> None:
    from raspberry_pi.recognition.face_store import registered_person_exists

    _ensure_distinct_databases(app_database, face_database)
    if not registered_person_exists(face_database, person_id):
        raise LookupError(f"人臉資料庫中找不到 people.id={person_id}")

    with closing(open_app_db(app_database)) as connection:
        if connection.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone() is None:
            raise LookupError(f"找不到 user_id={user_id}")
        try:
            connection.execute(
                "UPDATE users SET face_person_id = ? WHERE id = ?",
                (person_id, user_id),
            )
            connection.commit()
        except sqlite3.IntegrityError as exc:
            connection.rollback()
            raise ValueError("此 people.id 已綁定其他帳號或資料不符合限制") from exc


def main(
    argv: Sequence[str] | None = None,
    *,
    password_reader: Callable[[str], str] | None = None,
) -> int:
    """Run a local account command and return a shell exit status."""
    args = _build_parser().parse_args(argv)
    if password_reader is None:
        password_reader = getpass.getpass

    try:
        if args.command == "create":
            user_id = _create_user(
                args.app_db,
                args.username,
                args.display_name,
                args.role,
                password_reader,
            )
            print(f"已建立帳號 user_id={user_id}")
        elif args.command == "disable":
            _disable_user(args.app_db, args.user_id)
            print(f"已停用帳號 user_id={args.user_id}")
        elif args.command == "bind":
            _bind_user(args.app_db, args.face_db, args.user_id, args.person_id)
            print(f"已將 people.id={args.person_id} 綁定至 user_id={args.user_id}")
        else:  # pragma: no cover - argparse requires a known subcommand.
            raise ValueError("未知帳號管理命令")
    except (OSError, sqlite3.Error, ValueError, LookupError, RuntimeError, EOFError) as exc:
        print(f"操作失敗：{exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
