"""Önbellekteki PDF'lerden veri seti: data/races.parquet, data/runners.parquet (SPEC §5.1).

Her (gün, hipodrom) için program + sonuç ayrıştırılır, (koşu no, at no) ile birleştirilir.
Ayrıştırma sonuçları cache/parsed/ altında JSON olarak saklanır (PDF değişmedikçe yeniden ayrıştırılmaz).
Günlük akış (GitHub Actions): taban dosyalar sabit kalır, her gün data/days/{tarih}_races|runners.parquet eklenir
(git geçmişi şişmesin diye taban yeniden yazılmaz). load_tables() ikisini birleştirir (aynı koşu → gün dosyası kazanır).
Kullanım: .venv/bin/python -I -m horse.dataset.store   (src/ PYTHONPATH'te)
"""
from __future__ import annotations

import hashlib
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from datetime import date
from pathlib import Path

import pandas as pd

from horse import config as C
from horse.fetch import tjk_cdn as T
from horse.parse.normalize import horse_id, person_key, track_key, horse_base
from horse.parse.program import parse_program
from horse.parse.results import parse_results

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data"
PARSED = T.CACHE / "parsed"
STATE = DATA / "index" / "backfill_state.json"
DAYS = DATA / "days"


def _parser_version() -> str:
    """Ayrıştırıcı kaynak kodunun özeti: kod değişince önbellek geçersiz olur."""
    src = Path(__file__).resolve().parents[1] / "parse"
    h = hashlib.sha1()
    for f in sorted(src.glob("*.py")):
        h.update(f.read_bytes())
    return h.hexdigest()[:8]


PARSER_VERSION = _parser_version()


def _parsed(pdf: Path, kind: str) -> list[dict] | dict:
    out = PARSED / PARSER_VERSION / (pdf.relative_to(T.CACHE).as_posix().replace("/", "__") + ".json")
    if out.exists() and out.stat().st_mtime >= pdf.stat().st_mtime:
        return json.loads(out.read_text(encoding="utf-8"))
    try:
        races = parse_results(pdf) if kind == "results" else parse_program(pdf)
        data = [asdict(r) for r in races]
    except Exception as e:  # ayrıştırılamayan dosya kalite raporuna gider
        data = {"error": f"{type(e).__name__}: {e}"}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def build_day_track(args: tuple[str, str]) -> dict:
    ds, tr = args
    d = date.fromisoformat(ds)
    fr = T.CACHE / T.day_path(d, tr, "GunlukYarisSonuclari", "TR").lstrip("/")
    fp = T.CACHE / T.day_path(d, tr, "GunlukYarisProgrami", "TR").lstrip("/")
    res = _parsed(fr, "results") if fr.exists() else {"error": "sonuç yok"}
    prog = _parsed(fp, "program") if fp.exists() else {"error": "program yok"}
    out = {"date": ds, "track": tr, "races": [], "runners": [], "errors": []}
    if isinstance(res, dict):
        out["errors"].append({"date": ds, "track": tr, "file": "results", "error": res["error"]})
        return out
    if isinstance(prog, dict):
        out["errors"].append({"date": ds, "track": tr, "file": "program", "error": prog["error"]})
        prog = []
    country = C.country_of(tr)
    pmap = {r["race_no"]: r for r in prog}
    for r in res:
        rid = f"{ds}_{track_key(tr)}_{r['race_no']}"
        p = pmap.get(r["race_no"], {})
        entries = {e["horse_no"]: e for e in p.get("entries", [])}
        nos = [x["horse_no"] for x in r["runners"]]
        # Bütünlük: tekrarlanan at no ya da programla farklı at sayısı = sayfa geçişinde karışmış koşu → eğitim dışı
        parse_ok = len(nos) == len(set(nos)) and (not entries or len(entries) == len(nos))
        out["races"].append({
            "race_id": rid, "date": ds, "track": tr, "country": country, "race_no": r["race_no"],
            "post_time": r["post_time"] or p.get("post_time"), "conditions": r["conditions"] or p.get("conditions"),
            "distance_m": r["distance_m"], "surface": r["surface"], "prize_1": r["prize_1"],
            "currency": r["currency"], "record_time_s": r["record_time_s"], "last800": r["last800"],
            "field_size": sum(1 for x in r["runners"] if not x["scratched"]),
            "has_program": bool(p), "parse_ok": parse_ok,
            "payout_winner_nos": ",".join(str(n) for n, _ in r.get("ganyan_payout", [])) or None,
            "payout_ganyan": r["ganyan_payout"][0][1] if r.get("ganyan_payout") else None,
        })
        for x in r["runners"]:
            e = entries.get(x["horse_no"], {})
            if e and horse_base(e["horse_name"]) != horse_base(x["horse_name"]):
                out["errors"].append({"date": ds, "track": tr, "file": "merge",
                                      "error": f"K{r['race_no']} no {x['horse_no']}: {x['horse_name']} ≠ {e['horse_name']}"})
                e = {}
            out["runners"].append({
                "race_id": rid, "horse_no": x["horse_no"],
                # kimlik: program PDF'indeki baba/anne (sonuç PDF'i uzun anne adlarını bazen kesiyor → aynı ata iki kimlik)
                "horse_id": horse_id(x["horse_name"], e.get("sire") or x["sire"], e.get("dam") or x["dam"]),
                "horse_name": x["horse_name"], "age": x["age"], "color": x["color"], "sex": x["sex"],
                "weight_kg": x["weight_kg"] if x["weight_kg"] is not None else e.get("weight_kg"),
                "jockey": person_key(x["jockey"] or e.get("jockey")), "trainer": person_key(x["trainer"] or e.get("trainer")),
                "owner": x["owner"], "sire": x["sire"], "dam": x["dam"], "damsire": e.get("damsire"),
                "equipment": "".join(x["equipment"] or e.get("equipment") or []),
                "draw": e.get("draw"), "hp": e.get("hp") if e.get("hp") is not None else x["hp"],
                "kgs": e.get("kgs"), "s20": e.get("s20"), "last6": e.get("last6"),
                "scratched": x["scratched"], "status": x["status"], "finish_pos": x["finish_pos"],
                "finish_time_s": x["finish_time_s"], "margin": x["margin"], "sp_odds": x["sp_odds"],
            })
    return out


def upcoming_day_track(ds: str, tr: str, prog: list[dict]) -> dict:
    """Henüz koşulmamış koşular: yalnızca program PDF'inden race/runner satırları (sonuç alanları boş)."""
    country = C.country_of(tr)
    out = {"races": [], "runners": []}
    for p in prog:
        rid = f"{ds}_{track_key(tr)}_{p['race_no']}"
        ents = p.get("entries", [])
        if not ents:
            continue
        out["races"].append({
            "race_id": rid, "date": ds, "track": tr, "country": country, "race_no": p["race_no"],
            "post_time": p.get("post_time"), "conditions": p.get("conditions"), "distance_m": p.get("distance_m"),
            "surface": p.get("surface"), "prize_1": p.get("prize_1"), "currency": p.get("currency"),
            "record_time_s": p.get("record_time_s"), "last800": None,
            "field_size": sum(1 for e in ents if not e["scratched"]), "has_program": True, "parse_ok": True,
            "payout_winner_nos": None, "payout_ganyan": None,
        })
        for e in ents:
            out["runners"].append({
                "race_id": rid, "horse_no": e["horse_no"], "horse_id": horse_id(e["horse_name"], e["sire"], e["dam"]),
                "horse_name": e["horse_name"], "age": e["age"], "color": e["color"], "sex": e["sex"],
                "weight_kg": e["weight_kg"], "jockey": person_key(e["jockey"]), "trainer": person_key(e["trainer"]),
                "owner": e["owner"], "sire": e["sire"], "dam": e["dam"], "damsire": e.get("damsire"),
                "equipment": "".join(e.get("equipment") or []), "draw": e.get("draw"), "hp": e.get("hp"),
                "kgs": e.get("kgs"), "s20": e.get("s20"), "last6": e.get("last6"),
                "scratched": bool(e["scratched"]), "status": None, "finish_pos": None,
                "finish_time_s": None, "margin": None, "sp_odds": None,
                "jockey_name": e["jockey"], "trainer_name": e["trainer"],
            })
    return out


def save_day(ds: str, races: list[dict], runners: list[dict]) -> None:
    """Sonuçlanmış bir günü data/days/ altına yazar (aynı gün varsa üzerine)."""
    DAYS.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(races).to_parquet(DAYS / f"{ds}_races.parquet", index=False)
    pd.DataFrame(runners).to_parquet(DAYS / f"{ds}_runners.parquet", index=False)


def load_tables(data_dir: Path = DATA) -> tuple[pd.DataFrame, pd.DataFrame]:
    races = pd.read_parquet(data_dir / "races.parquet")
    run = pd.read_parquet(data_dir / "runners.parquet")
    days = sorted((data_dir / "days").glob("*_races.parquet"))
    if days:
        dr = pd.concat([pd.read_parquet(f) for f in days], ignore_index=True)
        du = pd.concat([pd.read_parquet(str(f).replace("_races.", "_runners.")) for f in days], ignore_index=True)
        races = pd.concat([races[~races.race_id.isin(dr.race_id)], dr], ignore_index=True)
        run = pd.concat([run[~run.race_id.isin(dr.race_id)], du[du.race_id.isin(dr.race_id)]], ignore_index=True)
    return races, run


def build(workers: int = 6) -> dict:
    jobs = []
    for f in sorted((T.CACHE / "raporftp" / "TJKPDF").glob("*/*/PDF/GunlukYarisSonuclari/*-GunlukYarisSonuclari-TR.pdf")):
        ddmmyyyy, tr = f.name.split("-")[0], f.name.split("-GunlukYarisSonuclari")[0].split("-", 1)[1]
        d, m, y = ddmmyyyy.split(".")
        if tr not in C.SKIP:
            jobs.append((f"{y}-{m}-{d}", tr))
    races, runners, errors = [], [], []
    def _collect(it):
        nonlocal races, runners, errors
        for o in it:
            races += o["races"]; runners += o["runners"]; errors += o["errors"]
    try:
        if workers <= 1:
            raise PermissionError
        with ProcessPoolExecutor(workers) as ex:
            _collect(ex.map(build_day_track, jobs, chunksize=8))
    except PermissionError:  # sandbox semaforları engelliyor → tek işlem
        _collect(map(build_day_track, jobs))
    DATA.mkdir(exist_ok=True)
    rdf = pd.DataFrame(races); udf = pd.DataFrame(runners)
    rdf.to_parquet(DATA / "races.parquet", index=False)
    udf.to_parquet(DATA / "runners.parquet", index=False)
    (DATA / "parse_errors.json").write_text(json.dumps(errors, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"files": len(jobs), "races": len(rdf), "runners": len(udf), "errors": len(errors)}


if __name__ == "__main__":
    print(build(int(sys.argv[1]) if len(sys.argv) > 1 else 6))
