"""Ad normalizasyonu ve kimlikler (SPEC §5.2)."""
from __future__ import annotations

import hashlib
import re

_TR = str.maketrans({"İ": "I", "I": "I", "ı": "I", "Ş": "S", "ş": "S", "Ğ": "G", "ğ": "G", "Ü": "U", "ü": "U",
                     "Ö": "O", "ö": "O", "Ç": "C", "ç": "C", "Â": "A", "â": "A", "Î": "I", "Û": "U",
                     "É": "E", "é": "E", "È": "E", "è": "E"})
RE_COUNTRY = re.compile(r"\s*\((?:[A-Z]{2,3})\)\s*$")


def ascii_key(s: str | None) -> str:
    """Karşılaştırma anahtarı: Türkçe karakterler ASCII, büyük harf, tek boşluk, noktalama sade."""
    if not isinstance(s, str) or not s:  # None / NaN (yabancıda eksik baba-anne)
        return ""
    s = s.translate(_TR).upper()
    s = re.sub(r"[^A-Z0-9()' ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def horse_base(name: str | None) -> str:
    """Ülke ekini (IRE), (USA)… at: program ve sonuçta tutarsız yazılabiliyor."""
    return RE_COUNTRY.sub("", ascii_key(name))


def horse_id(name: str | None, sire: str | None, dam: str | None) -> str:
    """Aynı adlı atları ayırmak için ad + baba + anne (ülke ekleri ve anne babası çıkarılmış)."""
    s = horse_base(sire)
    d = re.sub(r"\s*\(.*$", "", ascii_key(dam))
    raw = f"{horse_base(name)}|{s}|{d}"
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def person_key(s: str | None) -> str:
    """Jokey/antrenör: 'A.KURŞUN' → 'A.KURSUN'. Sahip kısaltmaları olduğu gibi (ASCII)."""
    if not isinstance(s, str) or not s:
        return ""
    return re.sub(r"\s+", "", s.translate(_TR).upper())


def track_key(track: str) -> str:
    return ascii_key(track).replace(" ", "")
