"""Identify an unseen photo: python recognize_photo.py --image photos/test/A01_test.jpg"""
import argparse
from pathlib import Path

import cv2

from face_photo_utils import (
    DB_PATH, deserialize_feature, extract_feature, load_models,
    open_database, read_image,
)


def main():
    parser = argparse.ArgumentParser(description="使用 YuNet + SFace 辨識單張照片")
    parser.add_argument("--image", type=Path, required=True, help="未用於註冊的測試照片")
    parser.add_argument("--threshold", type=float, default=0.50,
                        help="Cosine 相似度門檻，預設 0.50，需實測調整")
    args = parser.parse_args()
    if not args.image.is_file():
        parser.error(f"找不到測試照片：{args.image}")
    if not (-1.0 <= args.threshold <= 1.0):
        parser.error("--threshold 必須介於 -1 與 1")
    if not DB_PATH.exists():
        raise SystemExit(f"沒有註冊資料庫：{DB_PATH}。請先執行 enroll_photos.py")

    detector, recognizer = load_models()
    probe = extract_feature(detector, recognizer, read_image(args.image))

    conn = open_database()
    try:
        rows = conn.execute("""
            SELECT p.name, f.embedding FROM people p
            JOIN face_embeddings f ON f.person_id = p.id
        """).fetchall()
    finally:
        conn.close()
    if not rows:
        raise SystemExit("資料庫目前沒有任何已註冊的人臉")

    # Keep the maximum similarity for each enrolled person across their photos.
    # Use a conservative threshold and unknown-person test images to tune it.
    best_by_person = {}
    for name, feature_blob in rows:
        candidate = deserialize_feature(feature_blob)
        score = float(recognizer.match(probe, candidate, cv2.FaceRecognizerSF_FR_COSINE))
        best_by_person[name] = max(score, best_by_person.get(name, float("-inf")))

    ranked = sorted(best_by_person.items(), key=lambda pair: pair[1], reverse=True)
    print("候選結果：")
    for name, score in ranked[:5]:
        print(f"  {name}: 相似度 {score:.3f}")

    top_name, top_score = ranked[0]
    if top_score < args.threshold:
        print(f"\n辨識結果：Unknown（最高相似度 {top_score:.3f} < 門檻 {args.threshold:.2f}）")
    elif len(ranked) > 1 and top_score - ranked[1][1] < 0.05:
        print("\n辨識結果：Unknown（最相似的兩位人員分數太接近，需重新確認）")
    else:
        print(f"\n辨識結果：{top_name}（相似度 {top_score:.3f}）")
    print("注意：相似度不是正確率百分比；門檻需要用已知與陌生人照片測試。")


if __name__ == "__main__":
    main()
