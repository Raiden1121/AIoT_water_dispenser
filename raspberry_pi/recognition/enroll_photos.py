"""Register photos for one person: python enroll_photos.py --name A01 --photos photos/A01"""
import argparse
from pathlib import Path

from face_photo_utils import (
    IMAGE_EXTENSIONS, DB_PATH, extract_feature, load_models,
    open_database, read_image, serialize_feature,
)


def main():
    parser = argparse.ArgumentParser(description="用照片註冊 YuNet + SFace 人臉特徵")
    parser.add_argument("--name", required=True, help="人員代號，例如 A01")
    parser.add_argument("--photos", required=True, type=Path, help="這位人員的照片資料夾")
    args = parser.parse_args()
    name = args.name.strip()
    if not name:
        parser.error("--name 不能為空")
    if not args.photos.is_dir():
        parser.error(f"找不到照片資料夾：{args.photos}")

    paths = sorted(p for p in args.photos.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS)
    if not paths:
        parser.error("照片資料夾內沒有 JPG / PNG / WebP 圖片")

    detector, recognizer = load_models()
    successful = []
    for path in paths:
        try:
            img = read_image(path)
            feature = extract_feature(detector, recognizer, img)
            successful.append((path.name, feature))
            print(f"[OK] {path.name}")
        except Exception as exc:
            print(f"[SKIP] {path.name}: {exc}")

    if not successful:
        raise SystemExit("沒有成功擷取任何人臉；資料庫未變更")

    conn = open_database()
    try:
        with conn:
            conn.execute("INSERT OR IGNORE INTO people(name) VALUES (?)", (name,))
            person_id = conn.execute("SELECT id FROM people WHERE name=?", (name,)).fetchone()[0]
            # Re-enrollment of the same name replaces previous samples, avoiding duplicates.
            conn.execute("DELETE FROM face_embeddings WHERE person_id=?", (person_id,))
            conn.executemany(
                "INSERT INTO face_embeddings(person_id, source_name, embedding) VALUES (?, ?, ?)",
                [(person_id, filename, serialize_feature(feat)) for filename, feat in successful],
            )
    finally:
        conn.close()

    print(f"\n註冊完成：{name}（人員 ID={person_id}），有效照片 {len(successful)}/{len(paths)}")
    print(f"人臉資料庫：{DB_PATH}")
    if len(successful) < 5:
        print("提示：建議每人 5～10 張清楚且不同角度的照片")


if __name__ == "__main__":
    main()
