"""Faz 1 backfill (Mac'te bir kez): TJK CDN arşivini indirir. Kaldığı yerden devam eder.

Kural: ≤1 istek/sn (tjk_cdn), sadece medya-cdn.tjk.org.
- Yurt içi: ARCHIVE_START → dün, her gün tüm yurt içi hipodromlar.
- Yabancı: FOREIGN_BACKFILL_START → dün. Önce 24 örnek günde tüm aday adlar (keşif),
  sonra bilinen adlar; her 14 günde bir tam liste (sezonluk hipodromlar için).
- Bir (gün, hipodrom) için önce sonuç PDF'i denenir; varsa program PDF'i de indirilir.
Durum: data/index/backfill_state.json · Log: reports/backfill.log

Kullanım:  .venv/bin/python -I scripts/backfill.py [--until YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from horse import config as C  # noqa: E402
from horse.fetch import tjk_cdn as T  # noqa: E402

STATE = ROOT / "data" / "index" / "backfill_state.json"
LOG = ROOT / "reports" / "backfill.log"


def load_state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"days": {}, "foreign_known": list(C.FOREIGN_CONFIRMED)}


def save_state(st: dict) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=0), encoding="utf-8")
    tmp.replace(STATE)


def log(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def process_day(d: date, names: list[str]) -> list[str]:
    found = []
    for tr in names:
        if tr in C.SKIP:
            continue
        if T.fetch(T.day_path(d, tr, "GunlukYarisSonuclari", "TR"), mark_missing=False):
            T.fetch(T.day_path(d, tr, "GunlukYarisProgrami", "TR"), mark_missing=False)
            found.append(tr)
    return found


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--until", default=str(date.today() - timedelta(days=1)))
    ap.add_argument("--pass", dest="phase", choices=["dom", "foreign", "all"], default="all",
                    help="dom: tüm günlerin yalnız yurt içi koşuları (hızlı, model için önce bu); "
                         "foreign: dom geçişindeki günlere yabancıları ekler; all: eski tek geçiş")
    args = ap.parse_args()
    if args.phase != "all":
        return two_pass(args.phase, date.fromisoformat(args.until))
    end = date.fromisoformat(args.until)
    st = load_state()

    all_days = [end - timedelta(i) for i in range((end - C.ARCHIVE_START).days + 1)]
    fwin = [d for d in all_days if d >= C.FOREIGN_BACKFILL_START]
    step = max(1, len(fwin) // 24)
    sample = fwin[::step][:24]
    plan = [(d, True) for d in sample] + [(d, False) for d in all_days]

    todo = [(d, full) for d, full in plan if str(d) not in st["days"] or (full and not st["days"][str(d)].get("full"))]
    log(f"başlıyor: plan {len(plan)} gün, kalan {len(todo)}, bilinen yabancı {len(st['foreign_known'])}")
    t0 = time.monotonic()
    req0 = T.stats["requests"]
    for n, (d, full) in enumerate(todo, 1):
        k = str(d)
        if k in st["days"] and not full:
            continue
        foreign_ok = d >= C.FOREIGN_BACKFILL_START
        periodic_full = foreign_ok and (d.toordinal() % 14 == 0)
        do_full = foreign_ok and (full or periodic_full)
        names = list(C.DOMESTIC)
        if foreign_ok:
            names += C.FOREIGN_CANDIDATES if do_full else st["foreign_known"]
            names = list(dict.fromkeys(names))
        found = process_day(d, names)
        new = [t for t in found if t not in C.DOMESTIC and t not in st["foreign_known"]]
        if new:
            st["foreign_known"] += new
            log(f"{k}: yeni yabancı hipodrom {new}")
        st["days"][k] = {"tracks": found, "full": do_full}
        save_state(st)
        el = time.monotonic() - t0
        rate = (T.stats["requests"] - req0) / el if el else 0
        eta_h = (len(todo) - n) * (el / n) / 3600
        log(f"{k} {'TAM ' if do_full else ''}{len(found)} hipodrom {found} | {n}/{len(todo)} "
            f"| {rate:.2f} istek/sn | kalan ~{eta_h:.1f} sa | {T.stats}")
    log("bitti")


def _retry_day(d: date, names: list[str]) -> list[str]:
    """Ağ kesintisi/uyku sonrası çökmek yerine bekleyip aynı günü yeniden dener (1, 2, 4 … en çok 15 dk)."""
    wait = 60
    while True:
        try:
            return process_day(d, names)
        except RuntimeError as e:
            log(f"{d}: ağ hatası ({e}); {wait} sn sonra yeniden denenecek")
            time.sleep(wait)
            wait = min(wait * 2, 900)


def two_pass(phase: str, end: date) -> None:
    """İki geçişli backfill. dom: günü {"dom_only": True} ile işaretler; foreign: o günlere yabancı ekler."""
    st = load_state()
    all_days = [end - timedelta(i) for i in range((end - C.ARCHIVE_START).days + 1)]
    if phase == "dom":
        todo = [d for d in all_days if str(d) not in st["days"]]
    else:
        todo = [d for d in all_days if d >= C.FOREIGN_BACKFILL_START and st["days"].get(str(d), {}).get("dom_only")]
    log(f"geçiş={phase} başlıyor: kalan {len(todo)} gün, bilinen yabancı {len(st['foreign_known'])}")
    t0, req0 = time.monotonic(), T.stats["requests"]
    for n, d in enumerate(todo, 1):
        k = str(d)
        if phase == "dom":
            found = _retry_day(d, list(C.DOMESTIC))
            st["days"][k] = {"tracks": found, "full": False, "dom_only": True}
        else:
            do_full = d.toordinal() % 14 == 0
            names = [t for t in (C.FOREIGN_CANDIDATES if do_full else st["foreign_known"]) if t not in C.DOMESTIC]
            found = _retry_day(d, list(dict.fromkeys(names)))
            new = [t for t in found if t not in st["foreign_known"]]
            if new:
                st["foreign_known"] += new
                log(f"{k}: yeni yabancı hipodrom {new}")
            st["days"][k] = {"tracks": st["days"][k]["tracks"] + found, "full": do_full}
        save_state(st)
        el = time.monotonic() - t0
        log(f"{k} [{phase}] {len(found)} hipodrom {found} | {n}/{len(todo)} | "
            f"{(T.stats['requests'] - req0) / el:.2f} istek/sn | kalan ~{(len(todo) - n) * el / n / 3600:.1f} sa")
    log(f"geçiş={phase} bitti")


if __name__ == "__main__":
    main()
