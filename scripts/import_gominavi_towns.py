"""ゴミナビ（gominavi）から、町名と町のページの名前を写してくる（100案の11位）。

園のページの「この施設のある町のごみの日」に使う。収集日そのものは写さない（ゴミナビのページで見てもらう）。
となりのフォルダにゴミナビのリポジトリがあればそこから、なければ公開中のゴミナビ（data/wards.json）から読む。
毎月の更新（update_monthly.py）でも、園のページを作る前に呼ぶ（ゴミナビの年度替わりで町が変わってもリンク切れにしないため）。
読めないときや、町の数が急に減ったときは、前の写しのまま使う。

    python scripts/import_gominavi_towns.py [../gominavi]
    python scripts/build_facility_pages.py
"""
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DST = ROOT / "data" / "gominavi_towns.json"
URL = "https://hitotema-do.github.io/gominavi/data/wards.json"


def read_source(src=None):
    src = Path(src) if src else ROOT.parent / "gominavi"
    local = src / "app" / "data" / "wards.json"
    if local.exists():
        return json.loads(local.read_text(encoding="utf-8")), str(local)
    with urllib.request.urlopen(URL, timeout=30) as r:
        return json.loads(r.read().decode("utf-8")), URL


def refresh(src=None):
    """写しを新しくする。うまくいかなくても止めない（前の写しで園のページを作る）"""
    try:
        W, where = read_source(src)
        out = {"year": W["year"], "wards": [{"code": w["code"], "name": w["name"],
                                              "towns": [{"id": t["id"], "n": t["n"]} for t in w["towns"]]} for w in W["wards"]]}
        n = sum(len(w["towns"]) for w in out["wards"])
        if DST.exists():
            old = json.loads(DST.read_text(encoding="utf-8"))
            old_n = sum(len(w["towns"]) for w in old["wards"])
            if n < old_n * 0.8:
                print(f"ゴミナビの町が {old_n} → {n} に減ったので、前の写しのままにします（{where}）")
                return
        DST.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"ゴミナビの町名 {n} 町を写しました（{where}）")
    except Exception as ex:  # noqa: BLE001
        print(f"ゴミナビの町名を読めなかったので、前の写しのままにします：{ex}")


if __name__ == "__main__":
    refresh(sys.argv[1] if len(sys.argv) > 1 else None)
