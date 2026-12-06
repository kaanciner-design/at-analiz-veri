"""Bir gün için hangi hipodromların program/sonuç PDF'i olduğunu bulur (klasör listeleme kapalı: aday adlar denenir).

Adaylar: yurt içi 10 hipodrom + data/index/tracks.json'daki bilinen yabancılar. full=True: config'deki tüm aday
adlar (haftada bir, sezonluk/yeni hipodromları yakalamak için). Kural: ≤1 istek/sn, yalnızca medya-cdn.tjk.org.
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from horse import config as C
from horse.fetch import tjk_cdn as T

TRACKS = T.ROOT / "data" / "index" / "tracks.json"


def known_tracks() -> dict:
    if TRACKS.exists():
        return json.loads(TRACKS.read_text(encoding="utf-8"))
    st = T.ROOT / "data" / "index" / "backfill_state.json"
    fk = json.loads(st.read_text(encoding="utf-8"))["foreign_known"] if st.exists() else list(C.FOREIGN_CONFIRMED)
    return {"foreign_known": fk}


def save_tracks(t: dict) -> None:
    TRACKS.parent.mkdir(parents=True, exist_ok=True)
    TRACKS.write_text(json.dumps(t, ensure_ascii=False, indent=0), encoding="utf-8")


def candidates(full: bool = False) -> list[str]:
    names = list(C.DOMESTIC) + (C.FOREIGN_CANDIDATES if full else known_tracks()["foreign_known"])
    return [n for n in dict.fromkeys(names) if n not in C.SKIP]


def find(d: date, report: str, names: list[str], force: bool = False) -> dict[str, Path]:
    """report: GunlukYarisProgrami | GunlukYarisSonuclari. Bulunan {hipodrom: yerel dosya}."""
    found = {}
    for tr in names:
        f = T.fetch(T.day_path(d, tr, report, "TR"), mark_missing=False, force=force)
        if f:
            found[tr] = f
    return found


def remember(found: list[str]) -> list[str]:
    """Yeni bulunan yabancı hipodromları bilinenler listesine ekler; yenileri döndürür."""
    t = known_tracks()
    new = [x for x in found if x not in C.DOMESTIC and x not in t["foreign_known"]]
    if new:
        t["foreign_known"] += new
        save_tracks(t)
    return new
