"""TJK medya CDN indirici: adres üretimi, hız sınırı (≤1 istek/sn), yerel önbellek, üstel bekleme.

Kurallar (SPEC §4.5): sadece medya-cdn.tjk.org; www.tjk.org'a asla istek atılmaz.
404 normaldir (o gün o hipodromda yarış yok) ve önbelleğe "yok" olarak yazılır, tekrar sorulmaz.
"""
from __future__ import annotations

import os
import time
from datetime import date
from pathlib import Path
from urllib.parse import quote

import httpx

HOST = "https://medya-cdn.tjk.org"
ROOT = Path(__file__).resolve().parents[3]
CACHE = Path(os.environ.get("TJK_CACHE", ROOT / "cache"))
CONTACT = os.environ.get("TJK_USER_AGENT_CONTACT", "kaanciner@icloud.com")
USER_AGENT = f"CinerLabsResearch/1.0 (+{CONTACT})"
MIN_INTERVAL = 1.05  # saniye

_last = 0.0
_client: httpx.Client | None = None
stats = {"requests": 0, "downloaded": 0, "not_found": 0, "cached": 0, "errors": 0}


def _http() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=60, follow_redirects=False)
    return _client


def day_path(d: date, track: str, report: str, lang: str = "TR", ozet: bool = False) -> str:
    """Kalıp A/B: gün + hipodrom bazlı rapor yolu."""
    folder = "PDFOzetSonuc" if ozet else "PDF"
    name = f"{d:%d.%m.%Y}-{track}-{report}-{lang}.pdf"
    return f"/raporftp/TJKPDF/{d:%Y}/{d:%Y-%m-%d}/{folder}/{report}/{name}"


def race_path(d: date, race_id: int | str, report: str, lang: str = "TR") -> str:
    """Kalıp C: koşu ID bazlı rapor yolu."""
    return f"/raporftp/TJKPDF/{d:%Y}/{d:%Y-%m-%d}/Kosu/{report}/{d:%Y-%m-%d}-{race_id}-{report}-{lang}.pdf"


def _cache_file(path: str) -> Path:
    return CACHE / path.lstrip("/")


def fetch(path: str, *, head_only: bool = False, mark_missing: bool = True, force: bool = False) -> Path | None:
    """Dosyayı indirir (önbellekte varsa indirmez; force=True ise yeniden indirir). Yoksa (404) None döner."""
    global _last
    f = _cache_file(path)
    miss = f.with_name(f.name + ".404")
    if force:
        miss.unlink(missing_ok=True)
    if f.exists() and not head_only and not force:
        stats["cached"] += 1
        return f
    if miss.exists():
        stats["cached"] += 1
        return None
    if head_only and f.exists():
        return f
    url = HOST + quote(path, safe="/.-_")
    delay = 1.0
    for attempt in range(5):
        wait = MIN_INTERVAL - (time.monotonic() - _last)
        if wait > 0:
            time.sleep(wait)
        _last = time.monotonic()
        stats["requests"] += 1
        try:
            r = _http().request("HEAD" if head_only else "GET", url)
        except httpx.HTTPError:
            r = None
        if r is not None and r.status_code in (403, 404):
            # CDN, olmayan dosya için 404 veriyor; klasör/izinsiz yol için 403.
            stats["not_found"] += 1
            if mark_missing:
                miss.parent.mkdir(parents=True, exist_ok=True)
                miss.write_text(str(r.status_code))
            return None
        if r is not None and r.status_code == 200:
            if head_only:
                return f
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_name(f.name + ".part")
            tmp.write_bytes(r.content)
            tmp.rename(f)
            stats["downloaded"] += 1
            return f
        time.sleep(delay)
        delay *= 2
    stats["errors"] += 1
    raise RuntimeError(f"indirilemedi: {url}")
