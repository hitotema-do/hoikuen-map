"""ゴミナビ（gominavi）から、町名と町のページの名前を写してくる（100案の11位）。

園のページの「この園のある町のごみの日」に使う。収集日そのものは写さない（ゴミナビのページで見てもらう）。
ゴミナビのリポジトリがとなりのフォルダにある前提。違う場所なら引数で渡す。年度が替わったら写し直す。

    python scripts/import_gominavi_towns.py [../gominavi]
    python scripts/build_facility_pages.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "gominavi"
W = json.loads((src / "app" / "data" / "wards.json").read_text(encoding="utf-8"))
out = {"year": W["year"], "wards": [{"code": w["code"], "name": w["name"],
                                      "towns": [{"id": t["id"], "n": t["n"]} for t in w["towns"]]} for w in W["wards"]]}
dst = ROOT / "data" / "gominavi_towns.json"
dst.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"{sum(len(w['towns']) for w in out['wards'])} 町を写しました（{dst}）")
