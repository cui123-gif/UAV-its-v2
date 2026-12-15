"""用 Hough 方向投票修正 HighRPD 里纵/横裂缝的噪声标签。

背景：HighRPD 只有 line 一类标注，不含纵横区分；build_multiclass 时全部映射成
longitudinal_crack(0)，导致训练标签里混入大量横向样本，纵/横两类互相打架。

本脚本只处理 HighRPD 来源的图片（文件名形如 1x00003_640_04_10.jpg），
对类别 0/1 的框，按框内直线走向重判，方向不明确时保留原标签。
原标签会先备份到 labels_backup/。
"""
import argparse
import glob
import os
import re
import shutil
from collections import Counter

import cv2
import numpy as np

HIGHRPD = re.compile(r"^\d+x\d+_640_\d+_\d+$")


def crack_orientation(img, xyxy, min_votes=2):
    h, w = img.shape[:2]
    x1, y1, x2, y2 = (int(round(v)) for v in xyxy)
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(w, max(x1 + 1, x2)), min(h, max(y1 + 1, y2))
    if x2 - x1 < 3 or y2 - y1 < 3:
        return None
    crop = img[y1:y2, x1:x2]
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray)
    edges = cv2.Canny(gray, 50, 150)
    min_len = max(8, int(min(crop.shape[:2]) * 0.5))
    lines = cv2.HoughLinesP(edges, 1, np.pi / 180, threshold=12,
                            minLineLength=min_len, maxLineGap=6)
    if lines is None:
        return None
    vertical = horizontal = 0
    for line in lines[:, 0]:
        dx = abs(int(line[2]) - int(line[0]))
        dy = abs(int(line[3]) - int(line[1]))
        if max(dx, dy) < 4:
            continue
        if dy >= dx * 1.5:
            vertical += 1
        elif dx >= dy * 1.5:
            horizontal += 1
    if vertical + horizontal < min_votes:
        return None
    if vertical >= horizontal * 2:
        return 0
    if horizontal >= vertical * 2:
        return 1
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=r"C:\Users\Lenovo\Desktop\Software\road-detect0\dataset_multiclass_aerial")
    ap.add_argument("--splits", default="train,val")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    root = args.root
    backup = os.path.join(root, "labels_backup")
    changed = flipped_0_1 = flipped_1_0 = 0
    touched_files = 0
    undecided = 0
    overhead = Counter()

    for split in args.splits.split(","):
        img_dir = os.path.join(root, "images", split)
        lbl_dir = os.path.join(root, "labels", split)
        for lbl in sorted(glob.glob(os.path.join(lbl_dir, "*.txt"))):
            stem = os.path.splitext(os.path.basename(lbl))[0]
            if not HIGHRPD.match(stem):
                continue
            img_path = os.path.join(img_dir, stem + ".jpg")
            if not os.path.exists(img_path):
                continue
            rows = [line.split() for line in open(lbl, encoding="utf-8") if line.strip()]
            if not rows:
                continue
            img = cv2.imdecode(np.fromfile(img_path, dtype=np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                continue
            H, W = img.shape[:2]
            out_rows = []
            file_changed = False
            for row in rows:
                cls = int(float(row[0]))
                if cls in (0, 1):
                    cx, cy, bw, bh = (float(v) for v in row[1:5])
                    xyxy = ((cx - bw / 2) * W, (cy - bh / 2) * H,
                            (cx + bw / 2) * W, (cy + bh / 2) * H)
                    decided = crack_orientation(img, xyxy)
                    if decided is None:
                        undecided += 1
                        overhead["undecided"] += 1
                    elif decided != cls:
                        if cls == 0:
                            flipped_0_1 += 1
                        else:
                            flipped_1_0 += 1
                        row = [str(decided)] + row[1:]
                        file_changed = True
                        changed += 1
                out_rows.append(" ".join(row))
            if file_changed:
                touched_files += 1
                if not args.dry_run:
                    dst = os.path.join(backup, split, os.path.basename(lbl))
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    if not os.path.exists(dst):
                        shutil.copyfile(lbl, dst)
                    with open(lbl, "w", encoding="utf-8") as fo:
                        fo.write("\n".join(out_rows) + "\n")

    print(f"改写框数 {changed}（0→1: {flipped_0_1}，1→0: {flipped_1_0}），"
          f"涉及标签文件 {touched_files}，方向不明保留 {undecided}")
    print("dry-run" if args.dry_run else f"原标签已备份到 {backup}")


if __name__ == "__main__":
    main()
