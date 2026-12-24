"""1園ずつのページ（検索の入口）を、web/data.js から作る。

web/en/<番号>.html を施設の数だけ、web/en/index.html（一覧）を1枚作り、web/sitemap.xml にも足す。
番号は data/en_ids.json で園ごとに固定する（園の名前が変わっても、住所が同じなら同じ番号のまま）。
今月の市の資料からなくなった園のページは消さずに残し、「今月の一覧にはありません」と書いて区のページへ案内する。
数字は地図と同じデータだけを使う。待機児童の人数は載せない（合計値を出さない決まりのため）。
update_monthly.py が data.js を作ったあと、区のページより先に呼ぶ（区のページから園のページへリンクするため）。
手で動かすときは：

    python scripts/build_facility_pages.py
"""
import csv
import json
import re
from pathlib import Path
from urllib.parse import quote

from build_ward_pages import BASE, WARDS, TYPES, COUNTER, OFFICIAL, e, load, next_update
from townmatch import find_town

# 数え係のページ名は「en-0008」「en-index」にする（区のページの index と分けるため）
_PAGE_EXPR = 'var page = decodeURIComponent(location.pathname.split("/").pop().replace(/\\.html$/, "")) || "index";'
assert _PAGE_EXPR in COUNTER
COUNTER = COUNTER.replace(_PAGE_EXPR, 'var page = "en-" + (location.pathname.split("/").pop().replace(/\\.html$/, "") || "index");')

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
OUT = WEB / "en"
IDS = ROOT / "data" / "en_ids.json"
WARD_SLUG = dict(WARDS)
AGES = range(6)
GOMINAVI = "https://hitotema-do.github.io/gominavi/"
GOMI_TOWNS = ROOT / "data" / "gominavi_towns.json"  # import_gominavi_towns.py がゴミナビから写す


def gomi_wards():
    """写しは、園のページを作るたびに読む（毎月の更新で、直前に写し直すため）"""
    g = json.loads(GOMI_TOWNS.read_text(encoding="utf-8")) if GOMI_TOWNS.exists() else {"wards": []}
    return {w["name"]: w for w in g["wards"]}


def gomi_html(f, gw):
    """この園のある町のごみの日（ゴミナビ）へのリンク。町を決めきれないときは、ゴミナビの町名の一覧の区のところへ"""
    w = gw.get(f["ward"])
    if not w:
        return ""
    addrs = [f["address"]] + ([f["over3"]["address"]] if f.get("over3") else [])
    towns = []
    for a in addrs:
        t = find_town(a, f["ward"], w["towns"])
        if t and t not in towns:
            towns.append(t)
    if towns:
        links = "".join(f'<li><a href="{GOMINAVI}machi/{w["code"]}-{t["id"]}.html?from=hoikuen">{e(t["n"])}のごみの日</a></li>' for t in towns)
        lead = "この施設のある町の、ごみの収集日の曜日と、祝日・年末年始のお休みが分かります。"
    else:
        links = f'<li><a href="{GOMINAVI}machi/?from=hoikuen#w-{w["code"]}">{e(f["ward"])}の町名から、ごみの日を探す</a></li>'
        lead = "この施設の住所からは町を決めきれなかったため、町名の一覧へご案内します。"
    return f"""  <h2>この施設のある町のごみの日</h2>
  <p class="small">{lead}引っ越しを考えている方にどうぞ（広島市ゴミナビ。非公式・無料）。</p>
  <ul class="links">{links}</ul>"""


def key(f):
    return f"{f['ward']}|{f['name']}"


def assign_ids(fac):
    """園ごとの番号を決める。前に見た園は同じ番号、名前が変わった園は住所で見つけて同じ番号、新しい園は次の番号"""
    reg = json.loads(IDS.read_text(encoding="utf-8")) if IDS.exists() else {"next": 1, "en": {}}
    en = reg["en"]
    now = {key(f) for f in fac}
    order = [w for w, _ in WARDS]
    for f in sorted(fac, key=lambda f: (order.index(f["ward"]), TYPES.index(f["type"]) if f["type"] in TYPES else 9, f["name"])):
        k = key(f)
        if k not in en:
            # 名前が変わっただけの園：今月の資料にない園のうち、区と住所が同じものの番号を引き継ぐ
            old = [ok for ok, v in en.items() if ok not in now and v["ward"] == f["ward"] and v["address"] == f["address"]]
            if len(old) == 1:
                en[k] = en.pop(old[0])
            else:
                en[k] = {"id": reg["next"]}
                reg["next"] += 1
        en[k].update(name=f["name"], ward=f["ward"], type=f["type"], address=f["address"])
    IDS.write_text(json.dumps(reg, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return en


def num(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def previous_month(info):
    """先月の空き人数（区|施設名 → 0〜5歳）と、その日付。今月の data.js と同じ月の CSV の1つ前を使う"""
    m = re.match(r"(\d+)月", info["asOf"])
    csvs = sorted((ROOT / "data").glob("vacancy_*.csv"))
    cur = [p for p in csvs if m and int(p.stem[-2:]) == int(m.group(1))]
    if not cur:
        return {}, None
    i = csvs.index(cur[-1])
    if i == 0:
        return {}, None
    prev = csvs[i - 1]
    rows = csv.DictReader(open(prev, encoding="utf-8-sig"))
    data = {f"{r['区']}|{r['施設名']}": [num(r[f"{a}歳空き"]) for a in AGES] for r in rows}
    return data, f"{int(prev.stem[-2:])}月1日"


def compare(now, before, prev_day):
    if before is None:
        return ""
    changes = []
    for a in AGES:
        n, b = now[a], before[a]
        if n is None or b is None or n == b:
            continue
        changes.append(f"{a}歳 {b}人→{n}人")
    if not changes:
        return f'<p class="small">先月（{prev_day}時点）から、空きの人数は変わっていません。</p>'
    return f'<p class="small">先月（{prev_day}時点）と比べると：{"、".join(changes)}</p>'


def page(title, desc, url, body, noindex=False):
    robots = '\n<meta name="robots" content="noindex">' if noindex else ""
    return f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{url}">{robots}
<meta property="og:type" content="article">
<meta property="og:locale" content="ja_JP">
<meta property="og:site_name" content="広島市 保育園空きマップ">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{BASE}og.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="../icon.svg" type="image/svg+xml">
<link rel="stylesheet" href="../pages.css">
<style>
.crumb {{ font-size: 13px; color: var(--sub); }}
.crumb a {{ color: var(--sub); }}
.asof {{ background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 12px 16px; margin: 0 0 16px; }}
.small {{ font-size: 13px; color: var(--sub); }}
.lead {{ font-size: 15px; }}
.vac table {{ font-size: 15px; }}
.vac th, .vac td {{ text-align: center; padding: 8px 2px; width: auto; }}
.vac th {{ font-size: 13px; color: var(--sub); }}
.vac td.ok {{ font-weight: 700; color: var(--accent); font-size: 20px; }}
.vac td.zero, .vac td.na {{ color: var(--sub); font-size: 18px; }}
.info th {{ width: 6em; font-size: 14px; color: var(--sub); }}
.info td {{ font-size: 15px; }}
.gone {{ background: var(--card); border: 2px solid var(--accent); border-radius: 10px; padding: 12px 16px; margin: 0 0 16px; }}
.links {{ display: flex; flex-wrap: wrap; gap: 6px 14px; list-style: none; padding: 0; }}
.wardlist h2 {{ margin-top: 28px; }}
</style>
{COUNTER}
</head>
<body>
<div class="wrap">
{body}
  <div class="foot">
    <nav aria-label="運営情報">
      <a href="../about.html">このアプリについて</a>
      <a href="../privacy.html">プライバシーポリシー</a>
      <a href="../contact.html">お問い合わせ</a>
      <a href="../hitotema.html">ひとてま堂について</a>
    </nav>
    <p>広島市が毎月公開している<a href="{OFFICIAL}" rel="noopener">保育園等の空き状況</a>をもとに、ひとてま堂が作っています。広島市の公式サービスではありません。空きがあっても入園できるとは限りません。最新の状況は各区の福祉課や施設で確かめてください。</p>
  </div>
</div>
</body>
</html>
"""


def vac_cell(v):
    if v is None:
        return '<td class="na">−</td>'
    return f'<td class="{"ok" if v > 0 else "zero"}">{v}</td>'


def summary(f):
    open_ages = [f"{a}歳" for a in AGES if (f["vacancy"][a] or 0) > 0]
    if open_ages:
        return f"{'・'.join(open_ages)}に空きがあります。"
    return "どの年齢も空きは0人です。"


def facility_body(f, info, when, prev, prev_day, same_ward, ids, gw):
    slug = WARD_SLUG[f["ward"]]
    addr = (f"0〜2歳：{e(f['address'])}<br>3〜5歳：{e(f['over3']['address'])}" if f.get("over3")
            else e(f["address"]))
    hours = e(f["hours"].replace("~", "〜")) + (f"（延長 {e(f['extended'].replace('~', '〜'))}）" if f.get("extended") else "")
    note = f'<p class="small">※{e(f["note"])}</p>' if f.get("note") else ""
    others = [g for g in same_ward if g is not f and any((v or 0) > 0 for v in g["vacancy"])][:12]
    other_html = ('<ul class="links">' + "".join(
        f'<li><a href="{ids[key(g)]["id"]:04d}.html">{e(g["name"])}</a></li>' for g in others) + "</ul>"
        if others else '<p class="small">今月、同じ区で空きのあるほかの施設はありません。</p>')
    return f"""  <p class="crumb"><a href="../">保育園空きマップ</a> ＞ <a href="../ku/">区から探す</a> ＞ <a href="../ku/{slug}.html">{f['ward']}</a> ＞ {e(f['name'])}</p>
  <h1>{e(f['name'])}の空き状況</h1>
  <p class="lead">広島市{f['ward']}の{e(f['type'])}です。{when}では、{summary(f)}</p>
  <p class="asof"><strong>{e(when)}</strong><br>広島市が公開している資料から。{next_update(info)}</p>
  <h2>年齢ごとの空き人数</h2>
  <div class="vac"><table>
    <thead><tr>{''.join(f'<th>{a}歳</th>' for a in AGES)}</tr></thead>
    <tbody><tr>{''.join(vac_cell(v) for v in f['vacancy'])}</tr></tbody>
  </table></div>
  <p class="small">数字は空き人数。「−」はその年齢を受け入れていないことを表します。</p>
  {compare(f['vacancy'], prev.get(key(f)), prev_day)}
  <p><a class="btn" href="../?from=en&amp;en={quote(f['name'])}">地図でこの施設を見る</a></p>
  <p class="small">地図では、まわりの施設の空きも一緒に見られます。無料・登録不要です。</p>
  <h2>施設の情報</h2>
  <table class="info">
    <tr><th>種類</th><td>{e(f['type'])}</td></tr>
    <tr><th>区</th><td><a href="../ku/{slug}.html">{f['ward']}</a></td></tr>
    <tr><th>住所</th><td>{addr}</td></tr>
    <tr><th>電話</th><td><a href="tel:{e(f['tel'])}">{e(f['tel'])}</a></td></tr>
    <tr><th>定員</th><td>{e(str(f['capacity']))}人</td></tr>
    <tr><th>時間</th><td>{hours}</td></tr>
  </table>
  {note}
{gomi_html(f, gw)}
  <h2>{f['ward']}で空きのあるほかの施設</h2>
  {other_html}
  <p><a href="../ku/{slug}.html">{f['ward']}の施設をすべて見る</a> ／ <a href="./">施設の一覧</a></p>"""


def gone_body(v, when):
    slug = WARD_SLUG.get(v["ward"], "")
    return f"""  <p class="crumb"><a href="../">保育園空きマップ</a> ＞ <a href="../ku/">区から探す</a> ＞ <a href="../ku/{slug}.html">{v['ward']}</a> ＞ {e(v['name'])}</p>
  <h1>{e(v['name'])}</h1>
  <p class="gone"><strong>この施設は、今月（{e(when)}）の広島市の空き状況の一覧にはありません。</strong><br>閉園や名前の変更などが考えられます。くわしくは{v['ward']}の福祉課で確かめてください。</p>
  <p><a class="btn" href="../ku/{slug}.html">{v['ward']}の施設の空き状況を見る</a></p>
  <p><a href="./">施設の一覧</a></p>"""


def main():
    info, fac = load()
    when = f"{info['asOf']}時点・{info['entry']}入所分"
    ids = assign_ids(fac)
    gw = gomi_wards()
    prev, prev_day = previous_month(info)
    OUT.mkdir(exist_ok=True)
    for old in OUT.glob("*.html"):
        old.unlink()

    ward_names = [w for w, _ in WARDS]
    by_ward = {w: sorted([f for f in fac if f["ward"] == w],
                         key=lambda f: (TYPES.index(f["type"]) if f["type"] in TYPES else 9, f["name"])) for w in ward_names}
    current = set()
    for w in ward_names:
        for f in by_ward[w]:
            n = ids[key(f)]["id"]
            current.add(n)
            title = f"{f['name']}の空き状況（{info['entry']}入所分）｜広島市{f['ward']} 保育園空きマップ"
            desc = (f"広島市{f['ward']}の{f['type']}「{f['name']}」の空き状況（{when}）。{summary(f)}"
                    f"0〜5歳の空き人数、住所・電話・定員・時間をまとめています（非公式・毎月更新）。")
            (OUT / f"{n:04d}.html").write_text(
                page(title, desc, f"{BASE}en/{n:04d}.html",
                     facility_body(f, info, when, prev, prev_day, by_ward[w], ids, gw)), encoding="utf-8")

    gone = [v for v in ids.values() if v["id"] not in current]
    for v in gone:
        (OUT / f"{v['id']:04d}.html").write_text(
            page(f"{v['name']}｜広島市 保育園空きマップ", f"{v['name']}は、今月の広島市の空き状況の一覧にはありません。",
                 f"{BASE}en/{v['id']:04d}.html", gone_body(v, when), noindex=True), encoding="utf-8")

    # 一覧
    secs = []
    for w in ward_names:
        items = "".join(
            f'<li><a href="{ids[key(f)]["id"]:04d}.html">{e(f["name"])}</a></li>' for f in by_ward[w])
        secs.append(f'  <h2 id="{WARD_SLUG[w]}">{w}（{len(by_ward[w])}）</h2>\n  <ul class="links">{items}</ul>')
    body = f"""  <p class="crumb"><a href="../">保育園空きマップ</a> ＞ 施設の一覧</p>
  <h1>広島市の保育園・こども園 一覧（{len(fac)}施設）</h1>
  <p class="asof"><strong>{e(when)}</strong><br>施設の名前を押すと、年齢ごとの空き人数と住所・電話などが分かります。</p>
  <p class="links">{''.join(f'<a href="#{s}">{w}</a>' for w, s in WARDS)}</p>
  <div class="wardlist">
{chr(10).join(secs)}
  </div>
  <p><a class="btn" href="../?from=enlist">地図で見る</a></p>"""
    (OUT / "index.html").write_text(page(
        f"広島市の保育園・こども園 一覧（{info['entry']}入所分の空き状況）｜広島市 保育園空きマップ",
        f"広島市の保育園・認定こども園・小規模保育など{len(fac)}施設の一覧。施設ごとに、0〜5歳の空き人数（{when}）と住所・電話が分かります（非公式・毎月更新）。",
        f"{BASE}en/", body), encoding="utf-8")

    sm = WEB / "sitemap.xml"
    keep = [u for u in re.findall(r"<loc>(.*?)</loc>", sm.read_text(encoding="utf-8")) if "/en/" not in u]
    urls = keep + [f"{BASE}en/"] + [f"{BASE}en/{n:04d}.html" for n in sorted(current)]
    sm.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                  + "".join(f"  <url>\n    <loc>{u}</loc>\n  </url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
    sm.with_suffix(".txt").write_text("\n".join(re.findall(r"<loc>(.*?)</loc>", sm.read_text(encoding="utf-8"))) + "\n", encoding="utf-8")  # 同じ一覧の文字版（2026-12-15。xml が読まれないため）
    print(f"園のページ {len(current)} 枚（一覧にない園 {len(gone)} 枚）と一覧を作りました（{when}）")
    return ids


if __name__ == "__main__":
    main()
