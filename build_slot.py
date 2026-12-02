#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
slot_machines.json から スロット「レア小役カウンター」ページを自動生成する。

出力:
  slot/index.html        カウンター（1ページ。機種はページ内で選ぶ）
  slot/machines-data.js  全機種データ（ページ内の機種切替に使用）
  slot/sitemap.xml       スロット用サイトマップ

2026-12-02：機種ごとのページ（slot/m/<slug>.html）はやめて、1ページにまとめた。
このスクリプトを動かすと、残っている slot/m/ のページは削除する。

slot/style.css と slot/counter.js は固定ファイル（このスクリプトでは触らない）。
使い方:  python build_slot.py
"""
import json
import os
import html
from datetime import date

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "slot_machines.json")
OUT_DIR = os.path.join(ROOT, "slot")
M_DIR = os.path.join(OUT_DIR, "m")

HEAD = """<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<meta name="description" content="__DESC__">
<meta name="robots" content="__ROBOTS__">
<link rel="canonical" href="__CANONICAL__">
<meta property="og:type" content="website">
<meta property="og:title" content="__TITLE__">
<meta property="og:description" content="__DESC__">
<meta property="og:url" content="__CANONICAL__">
<meta name="twitter:card" content="summary">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=DotGothic16&family=Noto+Sans+JP:wght@400;700&family=Reggae+One&display=swap" rel="stylesheet">
<link rel="stylesheet" href="__CSS__">
<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-9907298996043161"
     crossorigin="anonymous"></script>
</head>
<body>
<div class="wrap">
<header class="site">
  <a class="logo" href="__HOME__">PACHI-TOOL</a>
  <nav>
    <a href="__SLOT_HOME__">レア小役カウンター</a>
    <a href="__HOME__">ハマり確率計算機</a>
  </nav>
</header>
"""

FOOT = """
<footer class="site">
  <p class="foot-note">18歳未満の方は遊技できません。遊技は自己資金の範囲内でお楽しみください。</p>
  <a href="__SLOT_HOME__">レア小役カウンター トップ</a>
  <a href="__HOME__">ハマり確率計算機</a>
  <a href="__PRIVACY__">プライバシーポリシー</a>
  <a href="__ABOUT__">運営者情報</a>
  <a href="__CONTACT__">お問い合わせ</a>
</footer>
</div>
__SCRIPTS__
</body>
</html>
"""


def esc(s):
    return html.escape(str(s), quote=True)


def head(title, desc, canonical, css, home, slot_home, robots="index, follow"):
    return (HEAD
            .replace("__ROBOTS__", robots)
            .replace("__TITLE__", esc(title))
            .replace("__DESC__", esc(desc))
            .replace("__CANONICAL__", esc(canonical))
            .replace("__CSS__", css)
            .replace("__HOME__", home)
            .replace("__SLOT_HOME__", slot_home))


def foot(home, slot_home, privacy, scripts):
    return (FOOT
            .replace("__HOME__", home)
            .replace("__SLOT_HOME__", slot_home)
            .replace("__PRIVACY__", privacy)
            .replace("__ABOUT__", privacy.replace("privacy.html", "about.html"))
            .replace("__CONTACT__", privacy.replace("privacy.html", "contact.html"))
            .replace("__SCRIPTS__", scripts))


# ---------------- 部品 ----------------

def theory_text(item):
    """公表されている出現確率の表示（1/○○ もしくは 設定1〜6の範囲）。"""
    if item.get("common"):
        return "1/" + esc(item["common"]), "解析"
    probs = item.get("probs") or {}
    keys = sorted(probs.keys())
    if len(keys) == 1:
        return "1/" + esc(probs[keys[0]]), "設定" + esc(keys[0])
    if len(keys) > 1:
        return ("1/" + esc(probs[keys[0]]) + "〜1/" + esc(probs[keys[-1]]),
                "設定" + esc(keys[0]) + "〜" + esc(keys[-1]))
    return "－", "解析"


def prob_block(item):
    val, label = theory_text(item)
    return (f'<div class="probs">'
            f'<div class="prob-row"><span class="k">{label}</span><span class="v theory">{val}</span></div>'
            f'<div class="prob-row"><span class="k">現在</span><span class="v now">1/－</span></div>'
            f'</div>')


def role_card(role):
    name = esc(role["name"])
    alias = f'<div class="role-alias">＝{esc(role["alias"])}</div>' if role.get("alias") else ""
    return f"""      <li class="role" data-role="{name}">
        <div class="role-name">{name}</div>{alias}
        <button type="button" class="arrow up" aria-label="{name} を1回足す">▲</button>
        <div class="count">0</div>
        <button type="button" class="arrow down" aria-label="{name} を1回減らす">▼</button>
{prob_block(role)}
      </li>
"""


def machine_tags(machine):
    chips = [c for c in [machine.get("maker"), machine.get("type"), machine.get("intro")] if c]
    if not chips:
        return ""
    return "".join(f'<span class="tag">{esc(c)}</span>' for c in chips)


def settei_table(machine, noun="レア小役"):
    """設定差のあるレア小役だけを設定別の表にする。"""
    roles = [r for r in machine["roles"] if r.get("diff") and r.get("probs")]
    if not roles:
        return (f'<p class="note">この機種は、{noun}の出現率に設定差が確認されていません。'
                'カウントは実戦データの記録用としてお使いください。</p>')
    settings = []
    for r in roles:
        for k in r["probs"]:
            if k not in settings:
                settings.append(k)
    settings.sort()
    ths = "".join(f"<th>設定{esc(s)}</th>" for s in settings)
    rows = ""
    for r in roles:
        tds = ""
        for s in settings:
            v = r["probs"].get(s)
            tds += f"<td>{'1/' + esc(v) if v else '－'}</td>"
        rows += f'<tr><td class="rolecell hit">{esc(r["name"])}</td>{tds}</tr>\n'
    return f"""<div class="tablewrap"><table class="ref">
<tr><th>{noun}</th>{ths}</tr>
{rows}</table></div>
<p class="note">設定差が確認されているのはこの{noun}です。ここが伸びているかどうかが設定推測の手がかりになります。</p>"""


def other_table(machine, noun="レア小役"):
    """設定差のない・不明なレア小役の確率一覧。"""
    roles = [r for r in machine["roles"] if not (r.get("diff") and r.get("probs"))]
    if not roles:
        return ""
    rows = ""
    for r in roles:
        if r.get("common"):
            v = f'1/{esc(r["common"])}<span class="cap">全設定共通</span>'
        elif r.get("probs"):
            k0 = sorted(r["probs"].keys())[0]
            v = f'1/{esc(r["probs"][k0])}<span class="cap">設定{esc(k0)}の値</span>'
        else:
            v = '<span class="cap">調査中</span>'
        rows += f'<tr><td class="rolecell">{esc(r["name"])}</td><td>{v}</td></tr>\n'
    return f"""<h3 class="sub-h">そのほかの{noun}</h3>
<div class="tablewrap"><table class="ref">
<tr><th>{noun}</th><th>出現率</th></tr>
{rows}</table></div>"""


def sources_html(machine):
    if not machine.get("sources"):
        return ""
    links = "、".join(
        f'<a href="{esc(u)}" target="_blank" rel="nofollow noopener">{esc(u.split("/")[2])}</a>'
        for u in machine["sources"])
    return f'<p class="note src">確率の出典：{links}</p>'


def group_of(role):
    return role.get("group", "rare")


def totals_html(machine):
    rare = [r for r in machine["roles"] if group_of(r) == "rare"]
    bonus = [r for r in machine["roles"] if group_of(r) == "bonus"]
    out = ""
    if rare:
        theory = ""
        if machine.get("combined"):
            v, lab = theory_text(machine["combined"])
            cap = "解析値" if lab == "解析" else f"解析値（{lab}）"
            theory = f'<div class="total-theory">{cap}：{v}</div>'
        out += f"""  <div class="label" style="margin-top:18px">レア小役合算</div>
  <div class="total" data-group="rare">
    <div class="t-label">レア小役合算</div>
    <div class="t-box"><div class="t-count">0</div><div class="t-cap">回</div></div>
    <div class="t-box"><div class="t-prob">1/－</div><div class="t-cap">現在の確率</div></div>
  </div>
{theory}
"""
    if bonus:
        theory = ""
        if machine.get("bonus_combined"):
            v, lab = theory_text(machine["bonus_combined"])
            cap = "解析値" if lab == "解析" else f"解析値（{lab}）"
            theory = f'<div class="total-theory">{cap}：{v}</div>'
        out += f"""  <div class="label" style="margin-top:18px">ボーナス合算</div>
  <div class="total bonus" data-group="bonus">
    <div class="t-label">ボーナス合算</div>
    <div class="t-box"><div class="b-count">0</div><div class="t-cap">回</div></div>
    <div class="t-box"><div class="b-prob">1/－</div><div class="t-cap">現在の確率</div></div>
  </div>
{theory}
"""
    return out


def machine_select(machines, current_slug):
    at = [m for m in machines if not m["slug"].endswith("general") and m.get("type") != "Aタイプ"]
    atype = [m for m in machines if not m["slug"].endswith("general") and m.get("type") == "Aタイプ"]
    gen = [m for m in machines if m["slug"].endswith("general")]

    def opts(lst):
        out = ""
        for m in lst:
            sel = " selected" if m["slug"] == current_slug else ""
            out += f'    <option value="{esc(m["slug"])}"{sel}>{esc(m["name"])}</option>\n'
        return out
    return f"""  <select id="machine-select" aria-label="機種を選ぶ">
  <optgroup label="スマスロ・AT機">
{opts(at)}  </optgroup>
  <optgroup label="ジャグラー・ハナハナ（Aタイプ）">
{opts(atype)}  </optgroup>
  <optgroup label="機種が一覧にないとき">
{opts(gen)}  </optgroup>
  </select>
"""


# ---------------- ページ生成 ----------------

def build_index(cfg, machines):
    """カウンターを1ページで出す。機種はプルダウンで切り替える（counter.js）。"""
    base = cfg["base_url"] + cfg["section_path"]
    title = "スロット レア小役カウンター｜機種別のレア小役合算をタップで集計"
    desc = ("パチスロのレア小役（チェリー・スイカ・チャンス目など）を▲▼のタップで1回ずつカウントし、"
            "合算回数と出現率（1/○○）を自動計算できる無料ツールです。機種を選ぶとその機種のレア小役が並びます。")
    at = [m for m in machines if not m["slug"].endswith("general") and m.get("type") != "Aタイプ"]
    atype = [m for m in machines if not m["slug"].endswith("general") and m.get("type") == "Aタイプ"]
    first = (at or machines)[0]   # はじめに表示する機種（前回選んだ機種があれば counter.js がそちらを出す）
    is_a = first.get("type") == "Aタイプ"
    noun = "小役" if is_a else "レア小役"
    has_diff = any(r.get("diff") and r.get("probs") for r in first["roles"])
    ref_heading = f"設定推測に使える{noun}" if has_diff else f"{noun}の出現率"
    cards = "".join(role_card(r) for r in first["roles"])

    def names(lst):
        return "、".join(esc(m["name"]) for m in lst)

    body = f"""<h1>スロット レア小役カウンター</h1>
<p class="lead">レア小役を引くたびに▲をタップするだけ。各レア小役の回数・合算回数と、1/○○の出現率が自動で出ます。機種を選べば、その機種のレア小役（ジャグラー・ハナハナはBIG／REG／ぶどう）がそのまま並びます。</p>

<section class="panel counter" data-slug="{esc(first['slug'])}" data-name="{esc(first['name'])}">
  <div class="label">機種</div>
{machine_select(machines, first["slug"])}
  <h2 class="sub-h" id="machine-title">{esc(first['name'])} {esc(first.get("suffix", "レア小役合算・レア小役カウンター"))}</h2>
  <div class="tagrow" id="machine-tags">{machine_tags(first)}</div>
  <p class="note" id="machine-note">{esc(first.get("note", ""))}</p>

  <div class="label" style="margin-top:16px">総ゲーム数</div>
  <div class="games-row">
    <button type="button" class="step" data-step="-100">−100</button>
    <input id="games" type="number" inputmode="numeric" min="0" step="1" value="0" aria-label="総ゲーム数">
    <button type="button" class="step" data-step="100">＋100</button>
  </div>
  <div class="label" style="margin-top:6px">
    <button type="button" class="step" data-step="-10">−10</button>
    <button type="button" class="step" data-step="10">＋10</button>
    <span class="unit">G</span>
  </div>

  <div class="label" id="count-label" style="margin-top:18px">{noun}カウント（▲で＋1／▼で−1）</div>
  <ul class="roles">
{cards}  </ul>

<div id="totals">
{totals_html(first)}</div>

  <div class="actions">
    <button type="button" class="btn danger" id="reset">リセット</button>
    <button type="button" class="btn share" id="share">Xに投稿する</button>
  </div>
</section>

<aside class="ad-block">
  <span class="ad-label">PR</span>
  <a href="https://px.a8.net/svt/ejp?a8mat=4BECGY+F6JY42+5FAA+5YZ75"
     rel="sponsored nofollow noopener" target="_blank">
    <img class="ad-banner" border="0" width="300" height="250" alt="アニメ・マンガ・ゲームのグッズ専門ショップ FaNeMa"
         loading="lazy"
         src="https://www25.a8.net/svt/bgt?aid=261009826918&amp;wid=001&amp;eno=01&amp;mid=s00000025309001003000&amp;mc=1">
  </a>
  <img border="0" width="1" height="1"
       src="https://www14.a8.net/0.gif?a8mat=4BECGY+F6JY42+5FAA+5YZ75" alt="">
</aside>

<h2 id="ref-heading">{ref_heading}</h2>
<div class="panel" id="ref-area">
{settei_table(first, noun)}
{other_table(first, noun)}
{sources_html(first)}
</div>

<h2>使い方</h2>
<div class="panel">
  <p class="note">1. 上の「機種」から打っている機種を選ぶと、その機種のレア小役が並びます。<br>
  2. 打ち始めに「総ゲーム数」を入力します（あとから直しても確率は再計算されます）。<br>
  3. レア小役を引くたびに、その役の <strong>▲</strong> をタップして1回ずつカウントします。押し間違えたら <strong>▼</strong> で戻せます。<br>
  4. 各レア小役の出現率と、全レア小役を足した「レア小役合算」の確率が 1/○○ で自動表示されます。<br>
  5. カウントは機種ごとにこの端末へ自動保存されます。消したいときは「リセット」を2回押してください。</p>
  <p class="note">ジャグラー・ハナハナはBIG／REGとぶどう（ベル）をカウントできます。ボーナス合算とぶどう確率を設定別の解析値と見比べてください。</p>
  <p class="note">※ レア小役は「レア役」「レア子役」と呼ばれることもありますが、どれも同じものを指します。</p>
</div>

<h2>選べる機種</h2>
<div class="panel">
  <p class="note"><strong>スマスロ・AT機：</strong>{names(at)}</p>
  <p class="note"><strong>ジャグラー・ハナハナ（Aタイプ）：</strong>{names(atype)}</p>
  <p class="note">一覧にない機種は、プルダウンの「機種が一覧にないとき」から選んでください。</p>
</div>

<h2>このツールについて</h2>
<div class="panel">
  <p class="note">総ゲーム数とレア小役の回数から、レア小役ごとの出現率と合算確率を計算します。
  カウントは機種ごとに端末のブラウザへ保存されるため、ページを閉じても残ります。<br>
  なお、レア小役の出現率に設定差がある機種は多くありません。設定差が確認されている役は「設定推測に使えるレア小役」の表に出るので、そこを見比べてください。</p>
</div>
"""
    scripts = '<script src="machines-data.js"></script>\n<script src="counter.js"></script>'
    return (head(title, desc, base, "style.css", "../", "./")
            + body
            + foot("../", "./", "../privacy.html", scripts))


def build_data_js(machines):
    slim = []
    for m in machines:
        slim.append({
            "slug": m["slug"], "name": m["name"], "maker": m.get("maker", ""),
            "type": m.get("type", ""), "intro": m.get("intro", ""),
            "note": m.get("note", ""), "sources": m.get("sources", []),
            "combined": m.get("combined"),
            "bonus_combined": m.get("bonus_combined"),
            "suffix": m.get("suffix"),
            "roles": m["roles"],
        })
    return ("/* 自動生成ファイル。編集しないでください（slot_machines.json を直してください） */\n"
            "window.SLOT_MACHINES = " + json.dumps(slim, ensure_ascii=False) + ";\n")


def build_sitemap(cfg, machines):
    base = cfg["base_url"] + cfg["section_path"]
    today = date.today().isoformat()
    urls = [base]
    body = "\n".join(
        f"  <url><loc>{esc(u)}</loc><lastmod>{today}</lastmod></url>" for u in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f'{body}\n</urlset>\n')


def main():
    with open(DATA, encoding="utf-8") as f:
        cfg = json.load(f)
    machines = [m for m in cfg["machines"] if m.get("page", True)]

    # 以前の機種ごとのページ（slot/m/）が残っていれば消す
    removed = 0
    if os.path.isdir(M_DIR):
        for name in os.listdir(M_DIR):
            if name.endswith(".html"):
                os.remove(os.path.join(M_DIR, name))
                removed += 1
        if not os.listdir(M_DIR):
            os.rmdir(M_DIR)

    with open(os.path.join(OUT_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(build_index(cfg, machines))
    with open(os.path.join(OUT_DIR, "machines-data.js"), "w", encoding="utf-8") as f:
        f.write(build_data_js(machines))
    with open(os.path.join(OUT_DIR, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(build_sitemap(cfg, machines))
    print(f"完了: {len(machines)} 機種のカウンター（1ページ）・データ・サイトマップを生成しました"
          f"（古い機種ページを {removed} 件削除）")


if __name__ == "__main__":
    main()
