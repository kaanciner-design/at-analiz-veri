"""Repo B dosyaları (SPEC §9): site/v1/ altına yazar. Workflow bu klasörü Repo B'ye commit'ler.

days/{tarih}/index.json  : koşu listesi, ücretsiz koşular, açık koşu rozetleri, netleşen koşuların yalnız hipodrom+no listesi
days/{tarih}/free.json   : ücretsiz koşuların (her hipodromun 1. koşusu) tam tahminleri
days/{tarih}/program.json: tüm koşuların at listesi (no, ad, jokey, kilo, son 6, HP; tahmin yok)
days/{tarih}/premium.enc : diğer koşular, AES-256-GCM
results/{tarih}.json     : sonuçlanan günün tüm tahminleri + sonuçlar (şifresiz)
track_record/            : başarı geçmişi (yalnızca canlı yayın tahminleri; backtest karıştırılmaz)
profiles/horses/{id}.json: yayındaki atların son koşuları (analiz katmanı, ücretsiz)
manifest.json            : mevcut günler, aktif anahtar, min uygulama sürümü
Kapanış ganyanı / piyasa favorisi Repo B'ye KONMAZ.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from horse import config as C
from horse.publish.encrypt import encrypt_json
from .jsonsafe import dumps as jdumps

MIN_APP_VERSION = "1.0.0"
KEEP_DAYS = 3  # manifest'te listelenen gelecek/güncel gün sayısı değil; days/ klasöründe tutulacak geçmiş gün


def now_tr() -> str:
    return datetime.now(ZoneInfo(C.TZ)).isoformat(timespec="seconds")


def _w(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(jdumps(obj, separators=(",", ":")), encoding="utf-8")


def free_ids(races: list[dict]) -> set[str]:
    first = {}
    for r in races:
        k = r["track"]
        if k not in first or r["race_no"] < first[k]["race_no"]:
            first[k] = r
    return {r["race_id"] for r in first.values()}


def write_day(site: Path, ds: str, races: list[dict], keys: dict | None) -> dict:
    v1 = site / "v1"
    races = [r | {"track": C.display_track(r["track"], r.get("country"))} for r in races]
    free = free_ids(races)
    tracks: dict[str, dict] = {}
    for r in races:
        t = tracks.setdefault(r["track"], {"track": r["track"], "track_key": r["track_key"], "country": r["country"], "races": []})
        t["races"].append({k: r.get(k) for k in ("race_id", "race_no", "post_time", "distance_m", "surface", "breed",
                                                  "race_type", "field_size", "acik_kosu", "data_quality")}
                          | {"free": r["race_id"] in free})
    idx = {"date": ds, "updated_at": now_tr(),
           "tracks": sorted(tracks.values(), key=lambda t: (t["country"] != "TR", t["track"])),
           "netlesen": [{"track": r["track"], "race_no": r["race_no"]} for r in races if r.get("netlesen")],
           "counts": {"races": len(races), "free": len(free), "netlesen": sum(bool(r.get("netlesen")) for r in races)}}
    _w(v1 / "days" / ds / "index.json", idx)
    _w(v1 / "days" / ds / "free.json", {"date": ds, "races": [r for r in races if r["race_id"] in free]})
    # program (herkese açık, SPEC §10.3): tüm koşuların atları; tahmin/olasılık/faktör YOK
    keep = ("horse_no", "horse_name", "horse_id", "jockey", "trainer", "weight_kg", "last6", "hp", "age", "draw", "scratched")
    _w(v1 / "days" / ds / "program.json", {"date": ds, "races": [
        {"race_id": r["race_id"], "runners": sorted(({k: x.get(k) for k in keep} for x in r["runners"]),
                                                    key=lambda x: x["horse_no"])} for r in races]})
    prem = [r for r in races if r["race_id"] not in free]
    if keys is not None:
        _w(v1 / "days" / ds / "premium.enc", encrypt_json({"date": ds, "races": prem}, keys))
    return idx["counts"]


def write_profiles(site: Path, races: list[dict], hist: pd.DataFrame, hraces: pd.DataFrame, n_last: int = 10) -> int:
    """Yayındaki atlar için son koşular (tarih, hipodrom, mesafe, zemin, sıra, derece, jokey, kilo)."""
    ids = {x["horse_id"] for r in races for x in r["runners"] if x.get("horse_id")}
    h = hist[hist.horse_id.isin(ids)].merge(hraces[["race_id", "date", "track", "distance_m", "surface", "conditions"]],
                                            on="race_id", how="left")
    h = h[h.finish_pos.notna() | h.status.notna()].sort_values("date")
    n = 0
    for hid, g in h.groupby("horse_id"):
        g = g.tail(n_last).iloc[::-1]
        rows = [{"date": str(x.date)[:10], "track": C.display_track(x.track), "distance_m": None if pd.isna(x.distance_m) else int(x.distance_m),
                 "surface": x.surface, "race_type": (x.conditions or "").split(",")[0] or None,
                 "pos": None if pd.isna(x.finish_pos) else int(x.finish_pos), "status": x.status,
                 "time_s": None if pd.isna(x.finish_time_s) else round(float(x.finish_time_s), 2),
                 "jockey": x.jockey, "weight_kg": None if pd.isna(x.weight_kg) else float(x.weight_kg)}
                for x in g.itertuples()]
        _w(site / "v1" / "profiles" / "horses" / f"{hid}.json",
           {"horse_id": hid, "name": g.horse_name.iloc[0], "sire": g.sire.iloc[0], "dam": g.dam.iloc[0], "races": rows})
        n += 1
    return n


def write_manifest(site: Path, keys: dict | None) -> None:
    v1 = site / "v1"
    days = sorted(p.name for p in (v1 / "days").glob("*") if (p / "index.json").exists())
    res = sorted(p.stem for p in (v1 / "results").glob("*.json")) if (v1 / "results").exists() else []
    _w(v1 / "manifest.json", {"version": 1, "updated_at": now_tr(), "days": days, "results": res[-120:],
                              "min_app_version": MIN_APP_VERSION, "key_id": keys["active"] if keys else None})


def prune_days(site: Path, today: str, keep_past: int = KEEP_DAYS) -> None:
    """Sonucu yayınlanmış eski gün klasörlerini siler (tahminleri results/ altında zaten açık)."""
    import shutil
    days = sorted(p for p in (site / "v1" / "days").glob("*") if p.is_dir())
    for p in days:
        if p.name < today and (site / "v1" / "results" / f"{p.name}.json").exists():
            past = [d for d in days if d.name < today]
            if p in past[:-keep_past]:
                shutil.rmtree(p)
