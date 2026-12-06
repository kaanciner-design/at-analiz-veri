"""Canlı başarı geçmişi (SPEC §9.2, §9.3). Yalnızca yayınlanmış tahminler; backtest karıştırılmaz.

evaluate_day: data/predictions/{tarih}.json + o günün sonuçları → data/results/{tarih}.json (Repo A, piyasa kıyası dahil)
public_results: Repo B'ye giden sürüm (kapanış ganyanı ve piyasa favorisi çıkarılır)
summary: tüm data/results/*.json → genel / son 30 / son 90 gün, yurt içi / yabancı
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from .. import config as C
from ..publish.jsonsafe import dumps as jdumps

ROOT = Path(__file__).resolve().parents[3]
PRED = ROOT / "data" / "predictions"
RES = ROOT / "data" / "results"


def evaluate_day(ds: str, races: pd.DataFrame, runners: pd.DataFrame) -> dict | None:
    """races/runners: o günün sonuç satırları (store.build_day_track biçimi)."""
    pf = PRED / f"{ds}.json"
    if not pf.exists():
        return None
    pred = json.loads(pf.read_text(encoding="utf-8"))
    out = []
    for p in pred["races"]:
        rr = runners[runners.race_id == p["race_id"]]
        rc = races[races.race_id == p["race_id"]]
        if rr.empty or (rr.finish_pos == 1).sum() != 1:
            continue
        ok_parse = bool(rc.parse_ok.iloc[0]) if len(rc) and "parse_ok" in rc else True
        res = rr.sort_values("finish_pos", na_position="last")
        result = [{"horse_no": int(x.horse_no), "pos": None if pd.isna(x.finish_pos) else int(x.finish_pos),
                   "time_s": None if pd.isna(x.finish_time_s) else round(float(x.finish_time_s), 2),
                   "status": x.status} for x in res.itertuples()]
        winner = int(res.iloc[0].horse_no)
        act = [x for x in p["runners"] if not x.get("scratched")]
        # yayından sonra koşmaz olan at: olasılığı kalanlara dağıtılır (yayın anındaki sıralama korunur)
        late = set(rr[rr.scratched.astype(bool)].horse_no.astype(int))
        act2 = [x for x in act if x["horse_no"] not in late]
        tot = sum(x["p_win"] for x in act2) or 1.0
        pw = {x["horse_no"]: x["p_win"] / tot for x in act2}
        ranks = sorted(pw, key=lambda k: -pw[k])
        wrank = ranks.index(winner) + 1 if winner in ranks else None
        wpred = next((x for x in act if x["horse_no"] == winner), None)
        wt = res.iloc[0].finish_time_s
        in_range = None
        if wpred and wpred.get("time_s") and pd.notna(wt):
            in_range = bool(wpred["time_s"]["p10"] <= wt <= wpred["time_s"]["p90"])
        mk = rr[~rr.scratched.astype(bool)]
        mfav = int(mk.loc[mk.sp_odds.idxmin()].horse_no) if mk.sp_odds.notna().all() and len(mk) else None
        out.append({
            "race_id": p["race_id"], "track": C.display_track(p["track"], p.get("country")), "race_no": p["race_no"], "country": p["country"],
            "scope": "domestic" if p["country"] == "TR" else "foreign",
            "netlesen": p.get("netlesen", False), "acik_kosu": p.get("acik_kosu", False),
            "published_at": p.get("published_at"), "revisions": p.get("revisions", []),
            "prediction": [{"horse_no": x["horse_no"], "horse_name": x["horse_name"], "p_win": x["p_win"],
                            "p_top3": x.get("p_top3"), "rank": x.get("rank"), "time_s": x.get("time_s"),
                            "initial_p_win": (p.get("initial_p") or {}).get(str(x["horse_no"]))} for x in act],
            "late_scratches": sorted(late & {x["horse_no"] for x in act}),
            "result": result, "winner_no": winner, "winner_model_rank": wrank,
            "top1_hit": wrank == 1, "top3_hit": wrank is not None and wrank <= 3,
            "winner_time_in_range": in_range,
            "log_loss": round(float(-np.log(max(pw.get(winner, 1e-4), 1e-4))), 4),
            "parse_ok": ok_parse,
            "_market_fav": mfav,  # yalnız Repo A
        })
    doc = {"date": ds, "races": out}
    RES.mkdir(parents=True, exist_ok=True)
    (RES / f"{ds}.json").write_text(jdumps(doc, indent=0), encoding="utf-8")
    return doc


def public_results(doc: dict) -> dict:
    return {"date": doc["date"], "races": [{k: v for k, v in r.items() if not k.startswith("_")} for r in doc["races"]]}


def _agg(rs: list[dict]) -> dict:
    rs = [r for r in rs if r.get("parse_ok", True)]
    if not rs:
        return {"races": 0}
    tr = [r["winner_time_in_range"] for r in rs if r.get("winner_time_in_range") is not None]
    net = [r for r in rs if r.get("netlesen")]
    return {"races": len(rs), "top1_hit": round(float(np.mean([r["top1_hit"] for r in rs])), 4),
            "top3_hit": round(float(np.mean([r["top3_hit"] for r in rs])), 4),
            "time_in_range": round(float(np.mean(tr)), 4) if tr else None,
            "log_loss": round(float(np.mean([r["log_loss"] for r in rs])), 4),
            "netlesen": {"races": len(net), "top1_hit": round(float(np.mean([r["top1_hit"] for r in net])), 4) if net else None}}


def summary(updated_at: str) -> tuple[dict, dict[str, dict], dict]:
    """(summary.json, {YYYY-MM: aylık döküm}, iç rapor: piyasa favorisi kıyası)."""
    docs = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(RES.glob("*.json"))]
    allr = [(d["date"], r) for d in docs for r in d["races"]]
    if not allr:
        return {"updated_at": updated_at, "scopes": {}, "first_published_date": None}, {}, {}
    last = max(date.fromisoformat(d) for d, _ in allr)
    scopes = {}
    for sc in ("domestic", "foreign"):
        rs = [(d, r) for d, r in allr if r["scope"] == sc]
        scopes[sc] = {name: _agg([r for d, r in rs if days is None or date.fromisoformat(d) > last - timedelta(days)])
                      for name, days in (("all_time", None), ("last_30d", 30), ("last_90d", 90))}
    months: dict[str, dict] = {}
    for d in docs:
        m = d["date"][:7]
        months.setdefault(m, {"month": m, "days": []})["days"].append(
            {"date": d["date"], **{sc: _agg([r for r in d["races"] if r["scope"] == sc]) for sc in ("domestic", "foreign")}})
    mk = [r for _, r in allr if r.get("_market_fav") is not None and r.get("parse_ok", True)]
    internal = {"races_with_market": len(mk),
                "market_fav_top1": round(float(np.mean([r["_market_fav"] == r["winner_no"] for r in mk])), 4) if mk else None,
                "model_top1_same_races": round(float(np.mean([r["top1_hit"] for r in mk])), 4) if mk else None}
    summ = {"updated_at": updated_at, "scopes": scopes, "first_published_date": min(d for d, _ in allr),
            "note": "Yalnızca yayın tarihinden itibaren canlı yayınlanan tahminler. Geçmiş veri testi (backtest) dahil değildir."}
    return summ, months, internal
