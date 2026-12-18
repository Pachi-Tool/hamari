#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
articles_src/ の記事データ（1記事1ファイルの .md）から、解説記事のページを作る。

使い方:  python3 build_articles.py   （build.py より先に動かす）

生成されるもの:
  articles/<slug>.html      記事ページ（公開日が来た記事だけ）
  articles/img/<slug>-*.svg 記事の中のグラフ（計算して自動で描く）
  articles/index.html       記事の一覧（カテゴリ別）
  articles/links.json       機種ページから記事へリンクするための対応表（build.py が読む）
  articles/list.json        公開済みの記事の一覧（build.py がトップの「更新履歴」に使う）
  index.html                トップページの「解説記事」欄（目印の間だけ書き換える）

記事データの書き方（articles_src/<slug>.md）:
  ---
  title: 記事のタイトル
  description: 検索結果に出る説明文
  category: gensaku        （gensaku / shikumi / shindai / kakuritsu）
  date: 2026-12-16         （公開日。この日の朝の自動実行で公開される）
  updated: 2026-12-20      （任意。更新日）
  machines: rezero-onigakari2, lycoris   （任意。関係する機種。機種ページから記事へリンクが付く）
  ---
  最初の段落はリード文になる。

  ## 見出し（ここから1つの枠になる）
  ふつうの段落。**太字**、[リンクの文字](URL) が使える。
  ### 小見出し
  - 箇条書き
  | 表の見出し | 見出し |
  |---|---|
  | 中身 | 中身 |
  > 注意書き（小さい文字）
  {{hamari_chart: 機種; 機種 | 最大回転数}}     ハマり確率のグラフ
  {{hamari_table: 機種; 機種 | 500,1000,2000}}  ハマり確率の表
  {{spec_table: 機種; 機種}}                     スペックと平均連チャン数の表
  {{renchan_chart: 機種; 機種}}                  連チャン数のグラフ
  {{machine_links: 機種; 機種}}                  機種ページへのボタン

  機種は machines.json の slug（例 rezero-onigakari2）か、
  「名前=確率/突入率/継続率」（例 P Re:ゼロ 鬼がかりver.=319.6/55/76.51）で書く。

外部のライブラリやスクリプトは使わない（標準の Python だけで動く）。
"""

import glob
import json
import math
import os
import re
from datetime import datetime, timedelta, timezone

import build as B   # 計算と表示の関数（hamari_rate・fmt_pct など）を機種ページと共通にする

SITE = "https://pachi-tool.com/"
SRC = "articles_src"
OUT = "articles"
IMG = os.path.join(OUT, "img")
JST = timezone(timedelta(hours=9))
TODAY = os.environ.get("ARTICLES_TODAY") or datetime.now(JST).date().isoformat()   # 確認用に日付を変えられる
GEN_MARK = "<!-- generated: build_articles.py -->"

CATEGORIES = [
    ("gensaku", "元ネタ（原作紹介）",
     "パチンコになった作品の原作・アニメの紹介と、シリーズの機種どうしのスペックの違い。"),
    ("shikumi", "仕組みの解説",
     "突入率・継続率・遊タイムなど、ハマり確率や連チャンの計算に関わる仕組みの解説。"),
    ("shindai", "新台の月まとめ",
     "その月に出たパチンコの新台と、それぞれのハマり確率。"),
    ("kakuritsu", "ハマり確率の解説",
     "ハマり確率の計算方法や、よくある勘違いを数字で確かめる記事。"),
]
CAT_NAME = {k: n for k, n, _ in CATEGORIES}
COLORS = ["#ff2d78", "#25e5ff", "#ffc832", "#7dff6b", "#b48cff"]
FONT = "'Noto Sans JP','Hiragino Sans','Meiryo',sans-serif"

esc = B.esc


# ---------------------------------------------------------------
#  読み込み
# ---------------------------------------------------------------
def load_machines():
    data = json.load(open("machines.json", encoding="utf-8"))
    return {m["slug"]: m for m in data["machines"]}


def parse_md_file(path):
    text = open(path, encoding="utf-8").read().replace("\r\n", "\n")
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not m:
        raise ValueError(f"{path}: 先頭の --- で囲んだ設定がありません")
    meta = {}
    for line in m.group(1).split("\n"):
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    slug = os.path.splitext(os.path.basename(path))[0]
    meta["slug"] = slug
    meta["file"] = slug + ".html"
    meta["machines"] = [s.strip() for s in meta.get("machines", "").split(",") if s.strip()]
    for need in ("title", "description", "category", "date"):
        if not meta.get(need):
            raise ValueError(f"{path}: {need} がありません")
    if meta["category"] not in CAT_NAME:
        raise ValueError(f"{path}: category は {', '.join(CAT_NAME)} のどれかにしてください")
    return meta, m.group(2)


def load_static():
    """手で作った記事（HTMLのまま置いてあるもの）の一覧"""
    path = os.path.join(SRC, "_static.json")
    if not os.path.exists(path):
        return []
    items = json.load(open(path, encoding="utf-8"))
    for it in items:
        it.setdefault("machines", [])
        it["static"] = True
    return items


# ---------------------------------------------------------------
#  機種の指定（slug か「名前=確率/突入率/継続率」）
# ---------------------------------------------------------------
def parse_refs(s, machines):
    parts = [p.strip() for p in (s.split(";") if ";" in s else s.split(",")) if p.strip()]
    out = []
    for p in parts:
        if p in machines:
            mm = machines[p]
            out.append({
                "name": mm["short"], "prob": float(mm["prob"]), "slug": p,
                "rate": float(mm["rush_rate"]) if mm.get("rush_rate") else None,
                "cont": float(mm["rush_cont"]) if mm.get("rush_cont") else None,
                "first": float(mm["rush_cont_first"]) if mm.get("rush_cont_first") else None,
                "page": bool(mm.get("page")) and B.is_published(mm),
            })
        elif "=" in p:
            name, nums = p.rsplit("=", 1)
            v = [float(x) for x in nums.split("/") if x.strip()]
            out.append({"name": name.strip(), "prob": v[0], "slug": None,
                        "rate": v[1] if len(v) > 1 else None,
                        "cont": v[2] if len(v) > 2 else None,
                        "first": v[3] if len(v) > 3 else None, "page": False})
        else:
            raise ValueError(f"機種の指定がわかりません: {p}（machines.json の slug か 名前=確率 で書く）")
    return out


def avg_chain(r):
    """RUSHに入ったときの平均連チャン数（RUSHに入った大当たりを含む）"""
    c = r["cont"] / 100
    c1 = (r["first"] or r["cont"]) / 100
    return 1 + c1 / (1 - c)


# ---------------------------------------------------------------
#  グラフ（SVG ファイルとして書き出し、<img> で表示する）
# ---------------------------------------------------------------
def svg_line_chart(title, series, xmax, xlabel, ylabel, xticks, mark_x=None, step=10, xmin=0):
    """series: [(名前, f(x)→0〜1)]。y は % で描く"""
    W, H = 720, 420
    L, R, T, Bm = 64, 20, 64, 58
    pw, ph = W - L - R, H - T - Bm

    def X(x):
        return L + (x - xmin) / (xmax - xmin) * pw

    def Y(v):
        return T + (1 - v) * ph

    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
         f'font-family="{FONT}">',
         f'<title>{esc(title)}</title>',
         f'<rect width="{W}" height="{H}" rx="14" fill="#171025"/>',
         f'<text x="{L}" y="30" font-size="17" font-weight="700" fill="#ffc832">{esc(title)}</text>']
    for g in (0, 0.25, 0.5, 0.75, 1):
        y = Y(g)
        o.append(f'<line x1="{L}" y1="{y:.1f}" x2="{W - R}" y2="{y:.1f}" stroke="#3a3052" stroke-width="1"/>')
        o.append(f'<text x="{L - 8}" y="{y + 4:.1f}" font-size="12" fill="#9c93b5" text-anchor="end">{int(g * 100)}%</text>')
    for xt in xticks:
        x = X(xt)
        o.append(f'<line x1="{x:.1f}" y1="{T + ph}" x2="{x:.1f}" y2="{T + ph + 5}" stroke="#6b6185"/>')
        o.append(f'<text x="{x:.1f}" y="{T + ph + 20}" font-size="12" fill="#9c93b5" text-anchor="middle">{xt:,}</text>')
    if mark_x is not None:
        x = X(mark_x)
        o.append(f'<line x1="{x:.1f}" y1="{T}" x2="{x:.1f}" y2="{T + ph}" stroke="#9c93b5" '
                 f'stroke-dasharray="4 4" stroke-width="1"/>')
        o.append(f'<text x="{x + 6:.1f}" y="{T + ph - 8}" font-size="12" fill="#9c93b5">{mark_x:,}回転</text>')
    o.append(f'<text x="{L + pw / 2:.1f}" y="{H - 14}" font-size="13" fill="#d8d1e8" text-anchor="middle">{esc(xlabel)}</text>')
    o.append(f'<text x="16" y="{T + ph / 2:.1f}" font-size="13" fill="#d8d1e8" text-anchor="middle" '
             f'transform="rotate(-90 16 {T + ph / 2:.1f})">{esc(ylabel)}</text>')
    # 線
    for i, (name, f) in enumerate(series):
        col = COLORS[i % len(COLORS)]
        pts = []
        x = xmin
        while x <= xmax:
            pts.append(f"{X(x):.1f},{Y(f(x)):.1f}")
            x += step
        o.append(f'<polyline fill="none" stroke="{col}" stroke-width="3" stroke-linejoin="round" '
                 f'points="{" ".join(pts)}"/>')
    # 凡例（右上）
    lx, ly = W - R - 10, T + 14
    for i, (name, _) in enumerate(series):
        col = COLORS[i % len(COLORS)]
        y = ly + i * 22
        o.append(f'<rect x="{lx - 18}" y="{y - 9}" width="14" height="4" rx="2" fill="{col}"/>')
        o.append(f'<text x="{lx - 24}" y="{y - 3}" font-size="13" fill="#f2eefa" text-anchor="end">{esc(name)}</text>')
    o.append("</svg>")
    return "\n".join(o)


class Ctx:
    """1記事を組み立てる間の状態（グラフの番号など）"""

    def __init__(self, slug, machines):
        self.slug = slug
        self.machines = machines
        self.n_img = 0
        self.images = []   # 書き出したグラフのファイル名

    def save_svg(self, svg, alt):
        self.n_img += 1
        fn = f"{self.slug}-{self.n_img}.svg"
        os.makedirs(IMG, exist_ok=True)
        with open(os.path.join(IMG, fn), "w", encoding="utf-8") as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n' + svg + "\n")
        self.images.append(fn)
        return (f'<figure class="chart"><img src="img/{fn}" width="720" height="420" loading="lazy" '
                f'alt="{esc(alt)}"><figcaption>{esc(alt)}</figcaption></figure>')


# ---------------------------------------------------------------
#  {{ }} の部品
# ---------------------------------------------------------------
def d_hamari_chart(args, opt, ctx):
    refs = parse_refs(args, ctx.machines)
    maxp = max(r["prob"] for r in refs)
    xmax = int(opt) if opt else (2000 if maxp >= 200 else 1000 if maxp >= 100 else 500)
    xticks = list(range(0, xmax + 1, 500 if xmax >= 2000 else 250 if xmax >= 1000 else 100))
    series = [(f'{r["name"]}（1/{r["prob"]:g}）', (lambda p: (lambda x: B.hamari_rate(p, x)))(r["prob"]))
              for r in refs]
    names = "・".join(r["name"] for r in refs)
    title = "回転数ごとの「まだ当たっていない確率」"
    svg = svg_line_chart(title, series, xmax, "回転数（通常時）", "まだ当たっていない確率", xticks,
                         mark_x=1000 if xmax >= 1000 else None)
    return ctx.save_svg(svg, f"回転数ごとのハマり確率（その回転数まで1回も当たらない確率）。{names}")


def d_renchan_chart(args, opt, ctx):
    refs = [r for r in parse_refs(args, ctx.machines) if r["cont"]]
    nmax = int(opt) if opt else 15

    def f_of(r):
        c = r["cont"] / 100
        c1 = (r["first"] or r["cont"]) / 100
        return lambda n: 1.0 if n <= 1 else c1 * c ** (n - 2)

    series = [(f'{r["name"]}（継続率{B.num(r["cont"])}%）', f_of(r)) for r in refs]
    title = "RUSHに入ってから「N連以上する確率」"
    svg = svg_line_chart(title, series, nmax, "連チャン数（RUSHに入った大当たりを1連と数える）",
                         "N連以上する確率", list(range(1, nmax + 1, 2)), step=1, xmin=1)
    names = "・".join(r["name"] for r in refs)
    return ctx.save_svg(svg, f"RUSHに入ってから、その連チャン数以上続く確率。{names}")


def d_hamari_table(args, opt, ctx):
    refs = parse_refs(args, ctx.machines)
    spins = [int(x) for x in opt.split(",")] if opt else [500, 1000, 1500, 2000]
    head = "<tr><th>機種</th>" + "".join(f"<th>{s:,}回転</th>" for s in spins) + "</tr>"
    rows = []
    for r in refs:
        cells = "".join(f'<td>{B.fmt_pct(B.hamari_rate(r["prob"], s))}<br>'
                        f'<small>{B.fmt_one_in(B.hamari_rate(r["prob"], s))}</small></td>' for s in spins)
        rows.append(f'<tr><td>{esc(r["name"])}<br><small>1/{r["prob"]:g}</small></td>{cells}</tr>')
    cls = "fit wide" if len(spins) >= 4 else "fit"
    return (f'<div class="table-scroll"><table class="{cls}">' + head + "".join(rows) + "</table></div>"
            '<p class="small">※その回転数まで1回も当たらない確率（ハマり確率）。下の段は初当たり何回に1回のハマりか。</p>')


def d_spec_table(args, opt, ctx):
    refs = parse_refs(args, ctx.machines)
    head = ("<tr><th>機種</th><th>大当たり確率</th><th>RUSH突入率</th><th>継続率</th>"
            "<th>平均連チャン数</th><th>1000回転ハマり</th></tr>")
    rows = []
    for r in refs:
        rate = f'{B.num(r["rate"])}%' if r["rate"] else "—"
        if r["cont"]:
            cont = f'{B.num(r["cont"])}%' if not r["first"] else f'{B.num(r["first"])}%→{B.num(r["cont"])}%'
            chain = f"約{avg_chain(r):.1f}連"
        else:
            cont, chain = "—", "—"
        h = B.hamari_rate(r["prob"], 1000)
        rows.append(f'<tr><td>{esc(r["name"])}</td><td>1/{r["prob"]:g}</td><td>{rate}</td><td>{cont}</td>'
                    f'<td>{chain}</td><td>{B.fmt_pct(h)}</td></tr>')
    return ('<div class="table-scroll"><table class="fit wide">' + head + "".join(rows) + "</table></div>"
            '<p class="small">※平均連チャン数は、RUSHに入った大当たりを含めた平均（継続率からの単純計算）。'
            '1000回転ハマりは、1000回転まで1回も当たらない確率。</p>')


def d_machine_links(args, opt, ctx):
    refs = [r for r in parse_refs(args, ctx.machines) if r["slug"] and r["page"]]
    if not refs:
        return ""
    items = "".join(f'<li><a href="../m/{r["slug"]}.html"><span>{esc(r["name"])}のハマり確率を計算する</span>'
                    f'<span class="p">1/{r["prob"]:g}</span></a></li>' for r in refs)
    return f'<ul class="mlinks">{items}</ul>'


DIRECTIVES = {
    "hamari_chart": d_hamari_chart, "renchan_chart": d_renchan_chart,
    "hamari_table": d_hamari_table, "spec_table": d_spec_table,
    "machine_links": d_machine_links,
}


# ---------------------------------------------------------------
#  本文（Markdown のごく一部）→ HTML
# ---------------------------------------------------------------
def inline(s):
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)

    def link(m):
        text, url = m.group(1), m.group(2)
        if url.startswith("http"):
            return f'<a href="{url}" target="_blank" rel="noopener nofollow">{text}</a>'
        return f'<a href="{url}">{text}</a>'
    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", link, s)


def render_body(body, ctx):
    """戻り値: (リード文のHTML, [(見出し, id, 中身のHTML)])"""
    lead, sections = [], []
    cur = None
    blocks = re.split(r"\n\s*\n", body.strip())
    sec_no = 0
    for blk in blocks:
        lines = [l for l in blk.split("\n")]
        first = lines[0].strip()
        if first.startswith("## "):
            sec_no += 1
            cur = (first[3:].strip(), f"s{sec_no}", [])
            sections.append(cur)
            lines = lines[1:]
            if not lines:
                continue
            blk = "\n".join(lines)
            first = lines[0].strip()
        target = cur[2] if cur else lead
        target.extend(render_block(lines, ctx))
    return "\n".join(lead), [(h, i, "\n".join(c)) for h, i, c in sections]


def render_block(lines, ctx):
    out = []
    buf = []   # 段落の行

    def flush():
        if buf:
            out.append("<p>" + inline("".join(x.strip() for x in buf)) + "</p>")
            buf.clear()

    i = 0
    while i < len(lines):
        l = lines[i].rstrip()
        s = l.strip()
        if s.startswith("### "):
            flush()
            out.append(f"<h3>{inline(s[4:])}</h3>")
        elif s.startswith("{{") and s.endswith("}}"):
            flush()
            m = re.match(r"\{\{\s*(\w+)\s*:\s*(.*?)\s*\}\}$", s)
            if not m or m.group(1) not in DIRECTIVES:
                raise ValueError(f"部品の書き方がわかりません: {s}")
            args, _, opt = m.group(2).partition("|")
            out.append(DIRECTIVES[m.group(1)](args.strip(), opt.strip(), ctx))
        elif s.startswith("- "):
            flush()
            items = []
            while i < len(lines) and lines[i].strip().startswith("- "):
                items.append("<li>" + inline(lines[i].strip()[2:]) + "</li>")
                i += 1
            out.append('<ul class="list">' + "".join(items) + "</ul>")
            continue
        elif s.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            cells = [[c.strip() for c in r.strip("|").split("|")] for r in rows]
            head = cells[0]
            body_rows = [c for c in cells[1:] if not all(re.fullmatch(r":?-{2,}:?", x) for x in c)]
            h = "<tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr>"
            b = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body_rows)
            cls = "fit wide" if len(head) >= 5 else "fit"
            out.append(f'<div class="table-scroll"><table class="{cls}">{h}{b}</table></div>')
            continue
        elif s.startswith("> "):
            flush()
            out.append(f'<p class="small">{inline(s[2:])}</p>')
        elif s:
            buf.append(s)
        i += 1
    flush()
    return out


# ---------------------------------------------------------------
#  ページの組み立て
# ---------------------------------------------------------------
def fmt_date(d):
    return d.replace("-", "/")


def head_html(title, desc, canonical, og_type, ld, image=None):
    og_img = (f'\n<meta property="og:image" content="{image}">\n<meta name="twitter:card" content="summary_large_image">'
              if image else "")
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta name="robots" content="index, follow">
<link rel="canonical" href="{canonical}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="{og_type}">
<meta property="og:url" content="{canonical}">
<meta property="og:site_name" content="ハマり確率計算機">
<meta property="og:locale" content="ja_JP">{og_img}
<link rel="icon" href="../favicon.ico" sizes="any">
<link rel="apple-touch-icon" href="../apple-touch-icon.png">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=DotGothic16&family=Reggae+One&family=Noto+Sans+JP:wght@400;700;900&display=swap" rel="stylesheet">
<link rel="stylesheet" href="./style.css">
<script type="application/ld+json">
{json.dumps(ld, ensure_ascii=False, indent=2)}
</script>
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-9907298996043161"
     crossorigin="anonymous"></script>
</head>
<body>

<!-- サイト共通ヘッダー -->
<div class="site-bar">
  <div class="site-bar-inner">
    <a class="site-logo" href="../">PACHI-TOOL</a>
    <nav class="site-nav">
      <a href="../slot/">レア小役カウンター</a>
      <a href="../">ハマり確率計算機</a>
      <a href="../tools/renchan.html">継続率計算</a>
      <a class="current" href="./">解説記事</a>
    </nav>
  </div>
</div>

<div class="wrap">
"""


FOOT = """<footer>
  <p>記事内の数値は、公表されている大当たり確率などをもとにした確率計算の理論値です。実際の遊技結果を保証するものではありません。<br>
     18歳未満の方は遊技できません。遊技は自己資金の範囲内でお楽しみください。</p>
  <p style="margin-top:12px;"><a href="./">解説記事の一覧</a> ／ <a href="../">ハマり確率計算機</a> ／ <a href="../privacy.html">プライバシーポリシー</a> ／ <a href="../about.html">運営者情報</a> ／ <a href="../contact.html">お問い合わせ</a></p>
</footer>

</div>
</body>
</html>
"""


def article_list_html(items, cls="alist"):
    return f'<ul class="{cls}">' + "".join(
        f'<li><a href="./{esc(a["file"])}">{esc(a["title"])}</a></li>' for a in items) + "</ul>"


def build_article(meta, body, machines, all_pub):
    ctx = Ctx(meta["slug"], machines)
    lead, sections = render_body(body, ctx)
    url = f'{SITE}{OUT}/{meta["file"]}'
    cat = meta["category"]
    updated = meta.get("updated") or meta["date"]
    png = os.path.join(IMG, meta["slug"] + ".png")
    img_url = f'{SITE}{OUT}/img/{meta["slug"]}.png' if os.path.exists(png) else None
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Article", "headline": meta["title"], "description": meta["description"],
         "datePublished": meta["date"], "dateModified": updated,
         "author": {"@type": "Person", "name": "han", "url": SITE + "about.html"},
         "publisher": {"@type": "Organization", "name": "PACHI-TOOL", "url": SITE},
         "mainEntityOfPage": url, "inLanguage": "ja",
         **({"image": img_url} if img_url else {})},
        {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "ハマり確率計算機", "item": SITE},
            {"@type": "ListItem", "position": 2, "name": "解説記事", "item": SITE + OUT + "/"},
            {"@type": "ListItem", "position": 3, "name": meta["title"], "item": url}]}]}
    html = [head_html(meta["title"], meta["description"], url, "article", ld, img_url), GEN_MARK]
    html.append(f'<p class="crumb"><a href="../">ハマり確率計算機</a> ／ <a href="./">解説記事</a> ／ '
                f'<a href="./#{cat}">{esc(CAT_NAME[cat])}</a></p>')
    date_txt = f'公開日：{fmt_date(meta["date"])}'
    if updated != meta["date"]:
        date_txt += f'（更新日：{fmt_date(updated)}）'
    h1 = esc(meta.get("h1") or meta["title"]).replace("｜", "<br>")
    html.append(f'<header>\n  <p class="cat-chip"><a href="./#{cat}">{esc(CAT_NAME[cat])}</a></p>\n'
                f'  <h1>{h1}</h1>\n  <p class="date">{date_txt} ／ 運営者：<a href="../about.html">han</a></p>\n</header>')
    if img_url:
        html.append(f'<img class="title-img" src="img/{meta["slug"]}.png" width="1200" height="630" '
                    f'alt="{esc(meta["title"])}">')
    if lead:
        html.append(lead.replace("<p>", '<p class="lead">', 1))
    if len(sections) >= 3:
        toc = "".join(f'<li><a href="#{i}">{inline(h)}</a></li>' for h, i, _ in sections)
        html.append(f'<nav class="toc"><p>この記事の内容</p><ol>{toc}</ol></nav>')
    for h, i, c in sections:
        html.append(f'<section class="panel" id="{i}">\n<h2>{inline(h)}</h2>\n{c}\n</section>')

    # 関係する機種へのボタン
    ms = [machines[s] for s in meta["machines"] if s in machines and B.is_published(machines[s])]
    if ms:
        items = "".join(f'<li><a href="../m/{m["slug"]}.html"><span>{esc(m["short"])}</span>'
                        f'<span class="p">1/{m["prob"]}</span></a></li>' for m in ms)
        html.append(f'<section class="panel try">\n<h2>ハマり確率を計算する</h2>\n'
                    f'<p>この記事の機種は、機種ページの計算機でハマり確率を計算できます。</p>\n'
                    f'<ul class="mlinks">{items}</ul>\n</section>')
    else:
        html.append('<section class="panel try">\n<h2>ハマり確率を計算する</h2>\n'
                    '<p>大当たり確率と回転数を入れると、そのハマりがどのくらい珍しいかを計算できます。</p>\n'
                    '<a class="cta" href="../">ハマり確率計算機を使う</a>\n</section>')

    # 書いた人
    html.append('<section class="author-box">\n<p class="ab-head">この記事を書いた人</p>\n'
                '<p><strong>han</strong>（PACHI-TOOL 運営者）。パチンコのハマり確率計算機と継続率計算ツールを作っています。'
                '記事の中の確率は、計算機と同じ式で計算しています。<a href="../about.html">運営者情報</a></p>\n</section>')

    # 同じカテゴリ・ほかの記事
    same = [a for a in all_pub if a["category"] == cat and a["file"] != meta["file"]][:6]
    others = [a for a in all_pub if a["category"] != cat][:5]
    if same:
        html.append(f'<section class="panel"><h2>{esc(CAT_NAME[cat])}のほかの記事</h2>{article_list_html(same)}</section>')
    if others:
        html.append(f'<section class="panel"><h2>ほかの解説記事</h2>{article_list_html(others)}</section>')
    html.append(FOOT)
    return "\n".join(html), ctx.images


def build_index(all_pub):
    title = "解説記事の一覧｜パチンコの元ネタ・仕組み・ハマり確率"
    desc = ("パチンコになった作品の元ネタ（原作・アニメ）の紹介、突入率・継続率などの仕組みの解説、"
            "ハマり確率の計算方法の記事の一覧です。")
    ld = {"@context": "https://schema.org", "@type": "CollectionPage", "name": title,
          "description": desc, "url": SITE + OUT + "/", "inLanguage": "ja"}
    html = [head_html(title, desc, SITE + OUT + "/", "website", ld), GEN_MARK,
            '<p class="crumb"><a href="../">ハマり確率計算機</a> ／ 解説記事</p>',
            "<header>\n  <h1>解説記事</h1>\n</header>",
            '<p class="lead">パチンコになった作品の元ネタや、ハマり確率・連チャンの仕組みを解説しています。'
            '記事の中の確率は、当サイトの<a href="../">ハマり確率計算機</a>と同じ式で計算しています。</p>']
    present = [(k, n, d) for k, n, d in CATEGORIES if any(a["category"] == k for a in all_pub)]
    if len(present) > 1:
        html.append('<nav class="toc"><p>カテゴリ</p><ol>' + "".join(
            f'<li><a href="#{k}">{esc(n)}</a>（{sum(a["category"] == k for a in all_pub)}本）</li>'
            for k, n, _ in present) + "</ol></nav>")
    for k, n, d in present:
        items = [a for a in all_pub if a["category"] == k]
        cards = "".join(
            f'<li><a href="./{esc(a["file"])}"><span class="t">{esc(a["title"])}</span>'
            f'<span class="d">{esc(a["description"])}</span>'
            f'<span class="dt">{fmt_date(a["date"])}</span></a></li>' for a in items)
        html.append(f'<section class="panel" id="{k}">\n<h2>{esc(n)}</h2>\n<p class="small">{esc(d)}</p>\n'
                    f'<ul class="cards">{cards}</ul>\n</section>')
    html.append(FOOT)
    return "\n".join(html)


def update_top(all_pub):
    """トップページの「解説記事」欄を、新しい記事6本で書き換える（目印の間だけ）"""
    path = "index.html"
    if not os.path.exists(path):
        return
    items = "\n".join(f'    <li><a href="./{OUT}/{esc(a["file"])}"><span>{esc(a["title"])}</span></a></li>'
                      for a in all_pub[:6])
    block = ('<!-- ARTICLES_START ここから下は build_articles.py が自動生成します。手で編集しないでください -->\n'
             '  <ul class="machine-links">\n' + items + '\n  </ul>\n  <!-- ARTICLES_END -->')
    html = open(path, encoding="utf-8").read()
    new, n = re.subn(r"<!-- ARTICLES_START.*?ARTICLES_END -->", lambda _: block, html, flags=re.S)
    if n:
        open(path, "w", encoding="utf-8").write(new)
        print("  更新: index.html の解説記事欄")
    else:
        print("  ※ index.html に ARTICLES_START の目印がないため、トップの記事欄は更新しませんでした")


# ---------------------------------------------------------------
#  実行
# ---------------------------------------------------------------
def main():
    machines = load_machines()
    os.makedirs(OUT, exist_ok=True)
    srcs = []
    for p in sorted(glob.glob(os.path.join(SRC, "*.md"))):
        meta, body = parse_md_file(p)
        srcs.append((meta, body))
    pub_gen = [(m, b) for m, b in srcs if m["date"] <= TODAY]
    wait = [m for m, _ in srcs if m["date"] > TODAY]

    statics = [s for s in load_static() if os.path.exists(os.path.join(OUT, s["file"]))]
    all_pub = [m for m, _ in pub_gen] + statics
    all_pub.sort(key=lambda a: (a.get("updated") or a["date"], a["date"]), reverse=True)

    written, images = set(), set()
    for meta, body in pub_gen:
        page, imgs = build_article(meta, body, machines, all_pub)
        with open(os.path.join(OUT, meta["file"]), "w", encoding="utf-8") as f:
            f.write(page)
        written.add(meta["file"])
        images.update(imgs)
        print(f"  生成: {OUT}/{meta['file']}  （{CAT_NAME[meta['category']]}・{meta['date']}）")

    # この仕組みで作ったページのうち、元データが消えた（または公開日前に戻した）ものを消す
    for fn in os.listdir(OUT):
        p = os.path.join(OUT, fn)
        if fn.endswith(".html") and fn != "index.html" and fn not in written:
            if GEN_MARK in open(p, encoding="utf-8").read():
                os.remove(p)
                print(f"  削除: {p}")
    if os.path.isdir(IMG):
        for fn in os.listdir(IMG):
            if fn.endswith(".svg") and fn not in images:
                os.remove(os.path.join(IMG, fn))

    with open(os.path.join(OUT, "index.html"), "w", encoding="utf-8") as f:
        f.write(build_index(all_pub))

    # 機種ページ → 記事 のリンク用（build.py が読む）
    links = {}
    for a in all_pub:
        for s in a.get("machines", []):
            links.setdefault(s, []).append({"file": a["file"], "title": a["title"]})
    with open(os.path.join(OUT, "links.json"), "w", encoding="utf-8") as f:
        json.dump(links, f, ensure_ascii=False, indent=1)

    # 公開済みの記事の一覧（build.py がトップページの「更新履歴」に使う）
    with open(os.path.join(OUT, "list.json"), "w", encoding="utf-8") as f:
        json.dump([{"file": a["file"], "title": a["title"], "date": a["date"],
                    "category": a.get("category", "")} for a in all_pub],
                  f, ensure_ascii=False, indent=1)

    update_top(all_pub)
    print(f"\n完了: 記事 {len(pub_gen)}本を生成（手で作った記事 {len(statics)}本と合わせて一覧に{len(all_pub)}本）")
    for m in wait:
        print(f"  公開待ち: {m['file']}（{m['date']}）")


if __name__ == "__main__":
    main()
