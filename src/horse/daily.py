"""Günlük pipeline komutları (SPEC §8). GitHub Actions bunları çağırır; yerelde de aynı şekilde çalışır.

  python -m horse.daily program  [--dates 2026-12-07,2026-12-08] [--site site]
      Program PDF'lerini bulur (yeniden indirir), tahmin üretir, data/predictions/'a kaydeder, site/v1'e yayınlar.
      Aynı gün yeniden çalışınca (12:00, 16:00): koşmaz değişen koşular yeniden hesaplanır, sürüm notu düşülür.
      Başlama saati geçmiş koşunun yayınlanmış tahmini ASLA değişmez; hiç yayınlanmamışsa sonradan eklenmez.
  python -m horse.daily results  [--dates 2026-12-06] [--site site] [--full-scan]
      Sonuç PDF'lerini indirir, data/days/'e ekler, tahminleri değerlendirir, başarı geçmişini günceller.
  python -m horse.daily train    Haftalık eğitim + kalite kapısı (son 8 hafta). Kapıdan geçemezse eski model kalır.

Her komut reports/run_log.jsonl'e bir satır ekler.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from dataclasses import asdict
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from horse import config as C
from horse.fetch import discover
from horse.fetch import tjk_cdn as T
from .publish.jsonsafe import dumps as jdumps

ROOT = T.ROOT
PRED = ROOT / "data" / "predictions"
RUN_LOG = ROOT / "reports" / "run_log.jsonl"
TZI = ZoneInfo(C.TZ)


def now() -> datetime:
    return datetime.now(TZI)


def log_run(entry: dict) -> None:
    RUN_LOG.parent.mkdir(parents=True, exist_ok=True)
    with RUN_LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")


def _started(r: dict, t: datetime) -> bool:
    pt = r.get("post_time")
    if not pt or ":" not in str(pt):
        return date.fromisoformat(r["date"]) < t.date()
    hh, mm = str(pt).split(":")[:2]
    start = datetime.fromisoformat(f"{r['date']}T{int(hh):02d}:{int(mm):02d}:00").replace(tzinfo=TZI)
    return t >= start - timedelta(minutes=2)


def merge_predictions(ds: str, new: list[dict], t: datetime) -> tuple[list[dict], dict]:
    """Önceki yayınla birleştir: yeni koşu → ekle; koşmaz değiştiyse → yeniden hesapla + not; başlamışsa → dokunma."""
    pf = PRED / f"{ds}.json"
    old = {r["race_id"]: r for r in json.loads(pf.read_text(encoding="utf-8"))["races"]} if pf.exists() else {}
    stamp = t.isoformat(timespec="seconds")
    stats = {"new": 0, "revised": 0, "locked": 0, "skipped_started": 0, "unchanged": 0}
    out = dict(old)
    for r in new:
        o = old.get(r["race_id"])
        if o is None:
            if _started(r, t):
                stats["skipped_started"] += 1
                continue
            r["published_at"], r["revisions"] = stamp, []
            r["initial_p"] = {str(x["horse_no"]): x["p_win"] for x in r["runners"] if not x.get("scratched")}
            out[r["race_id"]] = r
            stats["new"] += 1
            continue
        if _started(o, t):
            stats["locked"] += 1
            continue
        s_old = {x["horse_no"] for x in o["runners"] if x.get("scratched")}
        s_new = {x["horse_no"] for x in r["runners"] if x.get("scratched")}
        if s_old == s_new:
            stats["unchanged"] += 1
            continue
        added = sorted(s_new - s_old)
        note = (", ".join(map(str, added)) + " numara koşmaz; olasılıklar yeniden hesaplandı") if added else \
            "Koşmaz listesi değişti; olasılıklar yeniden hesaplandı"
        r["published_at"], r["initial_p"] = o["published_at"], o.get("initial_p")
        r["revisions"] = o.get("revisions", []) + [{"at": stamp, "note": note}]
        out[r["race_id"]] = r
        stats["revised"] += 1
    races = sorted(out.values(), key=lambda r: (r["country"] != "TR", r["track"], r["race_no"]))
    PRED.mkdir(parents=True, exist_ok=True)
    pf.write_text(jdumps({"date": ds, "updated_at": stamp, "races": races}, indent=0), encoding="utf-8")
    return races, stats


def cmd_program(dates: list[date], site: Path) -> dict:
    from horse.dataset import store
    from horse.dataset.store import load_tables
    from horse.model.io import load_domestic, load_foreign
    from horse.model.predict import predict_upcoming
    from horse.parse.program import parse_program
    from horse.publish import build_json as B
    from horse.publish.encrypt import load_keys

    t = now()
    names = discover.candidates()
    er, eu, errors, found_all = [], [], [], {}
    for d in dates:
        found = discover.find(d, "GunlukYarisProgrami", names, force=True)
        found_all[str(d)] = sorted(found)
        for tr, f in found.items():
            try:
                prog = [asdict(r) for r in parse_program(f)]
            except Exception as e:  # tek dosya hatası tüm günü durdurmasın
                errors.append(f"{d} {tr}: {type(e).__name__}: {e}")
                continue
            o = store.upcoming_day_track(str(d), tr, prog)
            er += o["races"]; eu += o["runners"]
    info = {"cmd": "program", "at": t.isoformat(timespec="seconds"), "dates": [str(d) for d in dates],
            "tracks": found_all, "errors": errors, "requests": T.stats["requests"]}
    if not er:
        info["races"] = 0
        return info
    dom, fo = load_domestic(), load_foreign()
    if dom is None:
        raise SystemExit("models/domestic yok: önce `python -m horse.daily train`")
    preds = predict_upcoming(pd.DataFrame(er), pd.DataFrame(eu), dom, fo)
    keys = load_keys()
    info["published"] = {}
    all_races = []
    for d in dates:
        ds = str(d)
        races, st = merge_predictions(ds, [r for r in preds if r["date"] == ds], t)
        all_races += races
        counts = B.write_day(site, ds, races, keys) if races else {}
        info["published"][ds] = {**st, **counts}
    races_t, hist = load_tables()
    info["profiles"] = B.write_profiles(site, all_races, hist, races_t)
    B.prune_days(site, str(t.date()))
    B.write_manifest(site, keys)
    info["encrypted"] = keys is not None
    info["races"] = len(preds)
    return info


def _results_complete(ds: str) -> bool:
    pf, rf = PRED / f"{ds}.json", ROOT / "data" / "results" / f"{ds}.json"
    if not (store_day := ROOT / "data" / "days" / f"{ds}_races.parquet").exists():
        return False
    if not pf.exists():
        return True
    if not rf.exists():
        return False
    n_pred = len(json.loads(pf.read_text(encoding="utf-8"))["races"])
    n_res = len(json.loads(rf.read_text(encoding="utf-8"))["races"])
    return n_res >= n_pred


def cmd_results(dates: list[date] | None, site: Path, full_scan: bool = False) -> dict:
    from horse.dataset import store
    from horse.evaluate import track_record as TR
    from horse.publish import build_json as B
    from horse.publish.encrypt import load_keys

    t = now()
    if not dates:
        y = t.date() - timedelta(days=1)
        dates = [y] + [y - timedelta(days=i) for i in (1, 2) if not _results_complete(str(y - timedelta(days=i)))]
    info = {"cmd": "results", "at": t.isoformat(timespec="seconds"), "dates": [str(d) for d in dates], "days": {}}
    for d in dates:
        ds = str(d)
        names = discover.candidates(full=full_scan)
        pf = PRED / f"{ds}.json"
        if pf.exists():  # tahmin yayınlanmış hipodromlar önce
            pt = {r["track"] for r in json.loads(pf.read_text(encoding="utf-8"))["races"]}
            names = [n for n in names if n in pt] + [n for n in names if n not in pt]
        found = discover.find(d, "GunlukYarisSonuclari", names)
        for tr in found:
            T.fetch(T.day_path(d, tr, "GunlukYarisProgrami", "TR"), mark_missing=False)
        new_tracks = discover.remember(sorted(found))
        races, runners, errs = [], [], []
        for tr in sorted(found):
            o = store.build_day_track((ds, tr))
            races += o["races"]; runners += o["runners"]; errs += o["errors"]
        if races:
            store.save_day(ds, races, runners)
        doc = TR.evaluate_day(ds, pd.DataFrame(races), pd.DataFrame(runners)) if races else None
        if doc:
            B._w(site / "v1" / "results" / f"{ds}.json", TR.public_results(doc))
        info["days"][ds] = {"tracks": sorted(found), "new_tracks": new_tracks, "races": len(races),
                            "evaluated": len(doc["races"]) if doc else 0, "errors": errs[:20]}
    summ, months, internal = TR.summary(t.isoformat(timespec="seconds"))
    B._w(site / "v1" / "track_record" / "summary.json", summ)
    for m, v in months.items():
        B._w(site / "v1" / "track_record" / f"{m}.json", v)
    (ROOT / "reports" / "track_record_internal.json").write_text(json.dumps({"summary": summ, "market": internal},
                                                                            ensure_ascii=False, indent=1), encoding="utf-8")
    keys = load_keys()
    B.prune_days(site, str(t.date()))
    B.write_manifest(site, keys)
    info["requests"] = T.stats["requests"]
    return info


# ---------------------------------------------------------------- haftalık eğitim
GATE = {"domestic": {"top1_min": 0.27, "logloss_max": 1.95}, "foreign": {"top1_min": 0.24, "logloss_max": 1.97}}  # yabancı backtest %27,7 / 1,910 → aynı mantıkla pay bırakılmış kapı  # Faz 2: %31,8 / 1,842 → pay bırakılmış "bozulmadı" kapısı


def cmd_train(force: bool = False) -> dict:
    from horse.evaluate.backtest import _valid_races, metrics, predict_month
    from horse.features.build import build_all
    from horse.model.io import load_domestic, save_domestic
    from horse.model.train import runners_for_prediction, train_domestic

    t0 = time.monotonic()
    _, Xall = build_all()
    X = runners_for_prediction(Xall[Xall.dom])
    cut = X.date.max() - pd.Timedelta(days=56)
    tr, ho = X[X.date <= cut], _valid_races(X[X.date > cut])
    cand, _ = train_domestic(tr)
    P = predict_month(cand, ho, dom=True)
    m = metrics(P, "p_sim")
    gate = GATE["domestic"]
    passed = m["top-1 isabet"] >= gate["top1_min"] and m["log loss"] <= gate["logloss_max"]
    info = {"cmd": "train", "holdout_from": str(cut.date() + timedelta(days=1)), "holdout": {k: float(v) for k, v in m.items()},
            "gate": gate, "passed": bool(passed)}
    old = load_domestic()
    if old is not None:
        Po = predict_month(old[0], ho, dom=True)
        info["holdout_old_model"] = {k: float(v) for k, v in metrics(Po, "p_sim").items()}
    if not passed and not force:
        info["deployed"] = False
        info["sec"] = round(time.monotonic() - t0)
        return info
    model, tinfo = train_domestic(X)
    ver = f"{date.today():%Y.%m.%d}-a1"
    save_domestic(model, {"version": ver, "trained_until": str(X.date.max().date()), "n_rows": len(X),
                          "train_info": {k: v for k, v in tinfo.items() if k != "k_losses"}, "holdout": info["holdout"]})
    info.update(deployed=True, version=ver)
    if C.THRESHOLDS.get("foreign") and GATE.get("foreign"):
        info["foreign"] = _train_foreign(Xall)
    info["sec"] = round(time.monotonic() - t0)
    return info


def _train_foreign(Xall: pd.DataFrame) -> dict:
    """Yabancı model: aynı kapı mantığı (son 8 hafta), geçerse kaydedilir; geçmezse eski model kalır."""
    from horse.evaluate.backtest import _valid_races, metrics, predict_month
    from horse.model.io import save_foreign
    from horse.model.train import runners_for_prediction, train_foreign
    X = runners_for_prediction(Xall[~Xall.dom])
    cut = X.date.max() - pd.Timedelta(days=56)
    cand, _ = train_foreign(X[X.date <= cut])
    m = metrics(predict_month(cand, _valid_races(X[X.date > cut]), dom=False), "p_sim")
    g = GATE["foreign"]
    out = {"holdout": {k: float(v) for k, v in m.items()}, "gate": g,
           "passed": bool(m["top-1 isabet"] >= g["top1_min"] and m["log loss"] <= g["logloss_max"])}
    if out["passed"]:
        model, tinfo = train_foreign(X)
        ver = f"{date.today():%Y.%m.%d}-f1"
        save_foreign(model, {"version": ver, "trained_until": str(X.date.max().date()), "train_info": tinfo,
                             "holdout": out["holdout"]})
        out.update(deployed=True, version=ver)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("program"); p.add_argument("--dates"); p.add_argument("--site", default="site")
    r = sub.add_parser("results"); r.add_argument("--dates"); r.add_argument("--site", default="site")
    r.add_argument("--full-scan", action="store_true")
    tr = sub.add_parser("train"); tr.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    t0 = time.monotonic()
    ds = [date.fromisoformat(x) for x in a.dates.split(",")] if getattr(a, "dates", None) else None
    try:
        if a.cmd == "program":
            today = now().date()
            info = cmd_program(ds or [today, today + timedelta(days=1)], Path(a.site))
        elif a.cmd == "results":
            info = cmd_results(ds, Path(a.site), a.full_scan or now().weekday() == 0)
        else:
            info = cmd_train(a.force)
        info["ok"] = not info.get("errors") or a.cmd != "program" or bool(info.get("races"))
        if a.cmd == "train" and not info.get("deployed"):
            info["ok"] = False
    except Exception as e:
        info = {"cmd": a.cmd, "ok": False, "error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-2000:]}
    info["sec"] = round(time.monotonic() - t0)
    log_run(info)
    print(json.dumps({k: v for k, v in info.items() if k != "trace"}, ensure_ascii=False, indent=1, default=str))
    if not info["ok"]:
        print(info.get("trace", ""), file=sys.stderr)
    return 0 if info["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
