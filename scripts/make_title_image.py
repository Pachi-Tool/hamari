#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
記事のタイトル画像（articles/img/<slug>.png、1200×630）を作る。
記事ページの上の画像と、Xなどで共有したときの画像（og:image）に使われる。

  python3 scripts/make_title_image.py            まだ画像がない記事だけ作る
  python3 scripts/make_title_image.py --force    全部作り直す

※ Pillow と日本語フォント（Noto Sans CJK）が必要。GitHub の自動実行では使わない
  （画像は作ってからリポジトリに入れる）。
"""

import glob
import math
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SRC = "articles_src"
IMG = os.path.join("articles", "img")
FONT_BLACK = "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc"
FONT_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
CAT = {"gensaku": "元ネタ（原作紹介）", "shikumi": "仕組みの解説",
       "shindai": "新台の月まとめ", "kakuritsu": "ハマり確率の解説"}
CAT_COLOR = {"gensaku": (255, 45, 120), "shikumi": (37, 229, 255),
             "shindai": (255, 200, 50), "kakuritsu": (180, 140, 255)}
W, H = 1200, 630


def meta_of(path):
    t = open(path, encoding="utf-8").read()
    m = re.match(r"---\n(.*?)\n---", t, re.S)
    d = {}
    for line in m.group(1).split("\n"):
        if ":" in line:
            k, v = line.split(":", 1)
            d[k.strip()] = v.strip()
    return d


def wrap(draw, text, font, maxw):
    """1行が maxw を超えないように折り返す（日本語なので1文字ずつ）"""
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=font) > maxw and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


def make(slug, meta):
    cat = meta.get("category", "kakuritsu")
    col = CAT_COLOR.get(cat, (255, 45, 120))
    img = Image.new("RGB", (W, H), (11, 7, 16))
    # 背景の光（ぼかした円）
    glow = Image.new("RGB", (W, H), (0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse((-200, -260, 520, 420), fill=(90, 14, 52))
    g.ellipse((760, -200, 1420, 420), fill=(10, 70, 86))
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    img = Image.blend(img, glow, 0.9)
    d = ImageDraw.Draw(img)
    # うっすらハマり確率の曲線（サイトらしさ）
    for k, (p, c) in enumerate([(349.9, (120, 30, 70)), (199.9, (20, 90, 105)), (99.9, (110, 90, 30))]):
        pts = [(80 + x / 2000 * 1040, 560 - ((1 - 1 / p) ** x) * 380) for x in range(0, 2001, 20)]
        d.line(pts, fill=c, width=5)
    # 枠
    d.rounded_rectangle((24, 24, W - 24, H - 24), radius=28, outline=(70, 60, 95), width=3)
    # カテゴリ
    fc = ImageFont.truetype(FONT_BOLD, 30, index=0)
    label = CAT.get(cat, "")
    tw = d.textlength(label, font=fc)
    d.rounded_rectangle((70, 66, 70 + tw + 44, 66 + 52), radius=26, fill=col)
    d.text((92, 72), label, font=fc, fill=(10, 8, 20))
    # タイトル（h1 の ｜ で改行。長い行は折り返す）
    title = meta.get("h1") or meta["title"]
    parts = [p.strip() for p in title.split("｜")]
    size = 64
    while True:
        ft = ImageFont.truetype(FONT_BLACK, size, index=0)
        lines = []
        for p in parts:
            lines += wrap(d, p, ft, W - 160)
        if len(lines) <= 3 or size <= 44:
            break
        size -= 4
    lh = int(size * 1.32)
    y0 = 150 + (3 - len(lines)) * lh // 2 + 20
    for i, line in enumerate(lines[:4]):
        y = y0 + i * lh
        d.text((84, y + 5), line, font=ft, fill=(122, 11, 57))   # 影
        d.text((80, y), line, font=ft, fill=(255, 255, 255))
    # サイト名
    fs = ImageFont.truetype(FONT_BOLD, 30, index=0)
    d.text((80, H - 96), "PACHI-TOOL ｜ ハマり確率計算機", font=fs, fill=(255, 200, 50))
    os.makedirs(IMG, exist_ok=True)
    out = os.path.join(IMG, slug + ".png")
    img.save(out)
    return out


def main():
    force = "--force" in sys.argv
    for p in sorted(glob.glob(os.path.join(SRC, "*.md"))):
        slug = os.path.splitext(os.path.basename(p))[0]
        out = os.path.join(IMG, slug + ".png")
        if os.path.exists(out) and not force:
            continue
        print("作成:", make(slug, meta_of(p)))


if __name__ == "__main__":
    main()
