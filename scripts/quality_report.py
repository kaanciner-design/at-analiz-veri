"""Faz 1 veri kalite raporu → reports/veri_kalitesi.md + reports/elle_kontrol_20.md

Önce veri setini kur:  PYTHONPATH=src .venv/bin/python -m horse.dataset.store
Sonra:                 PYTHONPATH=src .venv/bin/python -I scripts/quality_report.py
"""
import json
import random
import sys
from pathlib import Path
from urllib.parse import quote

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from horse import config as C  # noqa: E402
from horse.fetch import tjk_cdn as T  # noqa: E402
from horse.dataset.store import PARSER_VERSION  # noqa: E402

D = ROOT / "data"
races = pd.read_parquet(D / "races.parquet")
run = pd.read_parquet(D / "runners.parquet")
errors = json.loads((D / "parse_errors.json").read_text(encoding="utf-8"))
st = json.loads((D / "index" / "backfill_state.json").read_text(encoding="utf-8"))

races["year"] = races["date"].str[:4]
races["dom"] = races["country"].eq("TR")
run = run.merge(races[["race_id", "dom", "year", "track", "post_time", "date"]], on="race_id")

out = ["# Faz 1 — Veri Kalitesi Raporu", ""]
days = len(st["days"])
pairs = sum(len(v["tracks"]) for v in st["days"].values())
out += [f"Taranan gün: **{days}**, bulunan (gün, hipodrom): **{pairs}**, "
        f"koşu: **{len(races)}** (yurt içi {races.dom.sum()}, yabancı {(~races.dom).sum()}), at satırı: **{len(run)}**", ""]

# 1) Ayrıştırma başarısı (kabul: yurt içi ≥ %98 koşu)
res_err = [e for e in errors if e["file"] == "results" and e["error"] != "sonuç yok"]
merge_err = [e for e in errors if e["file"] == "merge"]
prog_missing = [e for e in errors if e["file"] == "program"]
dom = races[races.dom]
ok = dom[(dom.distance_m.notna()) & (dom.surface.notna()) & (dom.field_size >= 2)]
r_ok = run[run.dom & ~run.scratched & run.status.isna()]
time_ok = r_ok.finish_time_s.notna().mean()
dom_err_files = sum(1 for e in res_err if e["track"] in C.DOMESTIC)
win = run[run.finish_pos == 1][["race_id", "horse_no"]].rename(columns={"horse_no": "winner_no"})
chk = races.merge(win, on="race_id", how="left")
has = chk.payout_winner_nos.notna()
chk_n = int(has.sum()); chk_none = int((~has).sum())
chk_ok = int(sum(str(int(w)) in str(p).split(",") for w, p in zip(chk[has].winner_no.fillna(-1), chk[has].payout_winner_nos)))
out += ["## 1. Ayrıştırma başarısı", "",
        "| Ölçüt | Değer |", "|---|---|",
        f"| Yurt içi koşu: mesafe+zemin+≥2 at dolu | **{len(ok)}/{len(dom)} = %{100*len(ok)/max(1,len(dom)):.2f}** (kabul ≥ %98) |",
        f"| Yurt içi bitiren atlarda derece dolu | %{100*time_ok:.2f} |",
        f"| Ayrıştırılamayan sonuç dosyası | {len(res_err)} (yurt içi {dom_err_files}) |",
        f"| Program dosyası eksik/okunamadı | {len(prog_missing)} |",
        f"| Program ↔ sonuç at adı uyuşmazlığı | {len(merge_err)} |",
        f"| **Bağımsız kontrol** (koşu altındaki GANYAN(n) ödeme satırı = ayrıştırılan birinci) | **{chk_ok}/{chk_n} = %{100*chk_ok/max(1,chk_n):.2f}** · ödeme satırı okunamayan koşu: {chk_none} |", ""]

# 2) Yıl × hipodrom koşu sayıları
pv = races.pivot_table(index="track", columns="year", values="race_id", aggfunc="count", fill_value=0)
pv["toplam"] = pv.sum(axis=1)
pv = pv.sort_values("toplam", ascending=False)
out += ["## 2. Hipodrom × yıl koşu sayısı", "", pv.to_markdown(), ""]

# 3) Eksik alan oranları
fields = ["draw", "hp", "kgs", "s20", "last6", "weight_kg", "jockey", "trainer", "sire", "dam", "sp_odds", "finish_time_s"]
miss = pd.DataFrame({
    "yurt içi %": [100 * run[run.dom][f].isna().mean() if run[f].dtype != object else 100 * (run[run.dom][f].isna() | run[run.dom][f].eq("")).mean() for f in fields],
    "yabancı %": [100 * run[~run.dom][f].isna().mean() if run[f].dtype != object else 100 * (run[~run.dom][f].isna() | run[~run.dom][f].eq("")).mean() for f in fields],
}, index=fields).round(1)
out += ["## 3. Eksik alan oranı (at satırı)", "", "Not: `hp` handikap koşularında PDF'te basılmıyor (kilo HP'den türetiliyor). `finish_time_s` yabancıda hiç yok.", "", miss.to_markdown(), ""]

# 4) Yabancı geç saat sonuç kaybı: programda olup sonuçta olmayan koşular
lost = []
for ds, v in st["days"].items():
    for tr in v["tracks"]:
        if tr in C.DOMESTIC:
            continue
        pj = T.CACHE / "parsed" / PARSER_VERSION / (T.day_path(pd.Timestamp(ds).date(), tr, "GunlukYarisProgrami", "TR").lstrip("/").replace("/", "__") + ".json")
        if not pj.exists():
            continue
        prog = json.loads(pj.read_text(encoding="utf-8"))
        if isinstance(prog, dict):
            continue
        have = set(races[(races.date == ds) & (races.track == tr)].race_no)
        for r in prog:
            lost.append({"date": ds, "track": tr, "race_no": r["race_no"], "post_time": r["post_time"], "has_result": r["race_no"] in have})
if lost:
    L = pd.DataFrame(lost)
    L["hour"] = L.post_time.str[:2]
    tab = L.groupby("hour").has_result.agg(["count", "mean"]).rename(columns={"count": "programdaki koşu", "mean": "sonucu olan oran"})
    out += ["## 4. Yabancı: post saatine göre sonucu bulunan koşu oranı (TR saati)", "",
            "Sonuç PDF'i gece ~02:50'de bir kez üretiliyor. Bu tablo `FOREIGN_LAST_POST` eşiğini belirler.", "",
            tab.round(3).to_markdown(), ""]

# 5) Elle kontrol için rastgele 20 yurt içi koşu
random.seed(20261205)
sample = random.sample(list(dom.race_id), min(20, len(dom)))
lines = ["# Elle kontrol: rastgele 20 yurt içi koşu", "",
         "Her koşu için PDF bağlantısını aç, aşağıdaki ilk 3 at, derece ve ganyanın PDF ile aynı olduğunu kontrol et. Yanlış olanı işaretle.", ""]
for rid in sample:
    r = races[races.race_id == rid].iloc[0]
    d = pd.Timestamp(r.date).date()
    url = T.HOST + quote(T.day_path(d, r.track, "GunlukYarisSonuclari", "TR"), safe="/.-_")
    lines += [f"## {r.date} {r.track} {r.race_no}. koşu — {r.distance_m} m {r.surface}, {r.field_size} at", f"[PDF]({url})", "",
              "| Sıra | No | At | Jokey | Derece | Ganyan | ✓ |", "|---|---|---|---|---|---|---|"]
    top = run[(run.race_id == rid) & run.finish_pos.notna()].sort_values("finish_pos").head(3)
    for _, x in top.iterrows():
        t = x.finish_time_s
        tt = f"{int(t // 60)}.{t % 60:05.2f}" if pd.notna(t) else "-"
        lines.append(f"| {int(x.finish_pos)} | {x.horse_no} | {x.horse_name} | {x.jockey} | {tt} | {x.sp_odds} | ☐ |")
    lines.append("")
(ROOT / "reports" / "elle_kontrol_20.md").write_text("\n".join(lines), encoding="utf-8")

if res_err or merge_err:
    out += ["## 6. Hata örnekleri", ""] + [f"- {e['date']} {e['track']} [{e['file']}] {e['error']}" for e in (res_err + merge_err)[:30]] + [""]
(ROOT / "reports" / "veri_kalitesi.md").write_text("\n".join(out), encoding="utf-8")
print("\n".join(out[:20]))
