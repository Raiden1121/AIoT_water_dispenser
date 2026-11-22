"""Read-only adapter for the existing people/face_embeddings database."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sqlite3
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np


DB_PATH = Path(__file__).resolve().parent / "data" / "faces_sface.sqlite3"


@dataclass(frozen=True, slots=True)
class RegisteredPerson:
    """One registered person, keyed by the stable ``people.id`` database ID."""

    person_id: int
    name: str
    features: tuple[np.ndarray, ...]


def registered_person_exists(database_path: Path, person_id: int) -> bool:
    """Check a stable ``people.id`` using a read-only query without loading vectors."""
    if isinstance(person_id, bool) or not isinstance(person_id, int) or person_id <= 0:
        raise ValueError("person_id 必須是正整數 people.id")

    database_path = Path(database_path).expanduser()
    if not database_path.is_file():
        raise FileNotFoundError(f"找不到人臉資料庫：{database_path}")

    connection: sqlite3.Connection | None = None
    try:
        read_only_uri = f"{database_path.resolve().as_uri()}?mode=ro"
        connection = sqlite3.connect(read_only_uri, uri=True)
        connection.execute("PRAGMA query_only=ON")
        row = connection.execute(
            """
            SELECT 1
            FROM people AS p
            JOIN face_embeddings AS f ON f.person_id = p.id
            WHERE p.id = ?
            LIMIT 1
            """,
            (person_id,),
        ).fetchone()
    except sqlite3.Error as exc:
        raise RuntimeError(f"無法唯讀驗證人臉資料庫中的 people.id：{exc}") from exc
    finally:
        if connection is not None:
            connection.close()

    return row is not None


def load_registered_people(
    database_path: Path = DB_PATH,
) -> dict[int, RegisteredPerson]:
    """Load enrolled SFace vectors without creating or changing the source database."""
    if __package__:
        from .face_photo_utils import deserialize_feature
    else:  # Support the existing direct-script CLI invocation.
        from face_photo_utils import deserialize_feature

    database_path = Path(database_path).expanduser()
    if not database_path.is_file():
        raise FileNotFoundError(
            f"找不到人臉資料庫：{database_path}。請先確認資料庫路徑並完成照片註冊。"
        )

    connection: sqlite3.Connection | None = None
    try:
        read_only_uri = f"{database_path.resolve().as_uri()}?mode=ro"
        connection = sqlite3.connect(read_only_uri, uri=True)
        connection.execute("PRAGMA query_only=ON")
        rows = connection.execute(
            """
            SELECT p.id, p.name, f.embedding
            FROM people AS p
            JOIN face_embeddings AS f ON f.person_id = p.id
            ORDER BY p.id, f.id
            """
        ).fetchall()
    except sqlite3.Error as exc:
        raise RuntimeError(f"無法讀取人臉資料庫或資料表結構不符：{exc}") from exc
    finally:
        if connection is not None:
            connection.close()

    features_by_person: dict[int, list[np.ndarray]] = {}
    names_by_person: dict[int, str] = {}
    for raw_person_id, raw_name, feature_blob in rows:
        try:
            person_id = int(raw_person_id)
            if not isinstance(raw_name, str):
                raise ValueError("人員姓名必須是文字")
            name = raw_name
            if person_id <= 0 or not name.strip():
                raise ValueError("人員 ID 或姓名無效")
            feature = deserialize_feature(feature_blob)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"資料庫中的人臉特徵格式異常（人員 ID={raw_person_id}）：{exc}"
            ) from exc
        names_by_person[person_id] = name
        features_by_person.setdefault(person_id, []).append(feature)

    if not features_by_person:
        raise RuntimeError("資料庫目前沒有已註冊的人臉特徵，請先執行 enroll_photos.py。")

    return {
        person_id: RegisteredPerson(
            person_id=person_id,
            name=names_by_person[person_id],
            features=tuple(features),
        )
        for person_id, features in features_by_person.items()
    }
