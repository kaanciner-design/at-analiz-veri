"""Günlük yarış sonuçları PDF'i (TR, gün + hipodrom bazlı) ayrıştırıcısı.

Düzen: A4 dikey, iki sütun. Her sütunda koşular art arda; koşu başlığı ("N. Koşu"),
ardından her at için iki satır:
  satır 1 (kalın): at no | at adı [takılar] | jokey | antrenör | sahip
  satır 2 (normal): yaş renk cinsiyet kilo | orijin | [HP] | derece | ganyan | fark
At satırları bitiş sırasıyla dizilir. Koşu sonunda bahis ödemeleri ve "Son 800" satırı.
Koordinatlar sütun başına göre (rel x) okunur. Bkz. SPEC §5.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from pathlib import Path

import pdfplumber

RIGHT_OFFSET = 266.0  # sağ sütunun sol sütuna göre x kayması

RE_TIME = re.compile(r"^\d{1,2}[.:]\d{2}$")
RE_DERECE = re.compile(r"^\d\.\d{2}\.\d{2}$")
RE_GANYAN = re.compile(r"^\d{1,4},\d{2}$")
RE_AGE = re.compile(r"^\d{1,2}y$")
RE_WEIGHT = re.compile(r"^\d{2}(,\d)?$")
RE_DIST = re.compile(r"^(\d{3,4})m\.?$")
SURFACES = {"Kum", "Çim", "Sentetik", "Tapeta", "Polytrack", "Fibresand", "Toprak", "Dirt"}
TAKI = {"KG", "K", "DB", "SK", "SKG", "GKR", "ÖG", "YP", "KGK", "BB", "AP", "TB", "KK", "KGS", "ÇG", "GK", "BT"}


@dataclass
class Runner:
    finish_pos: int | None
    horse_no: int
    horse_name: str
    equipment: list[str]
    jockey: str
    trainer: str
    owner: str
    age: int | None
    color: str | None
    sex: str | None
    weight_kg: float | None
    origin: str
    sire: str | None
    dam: str | None
    hp: int | None
    finish_time_s: float | None
    sp_odds: float | None
    margin: str | None
    scratched: bool = False
    status: str | None = None  # None | "Koşmaz" | "Derecesiz"


@dataclass
class Race:
    race_no: int
    post_time: str | None = None
    conditions: str = ""
    distance_m: int | None = None
    surface: str | None = None
    prize_1: float | None = None
    currency: str | None = None
    record_time_s: float | None = None
    last800: str | None = None
    ganyan_payout: list = field(default_factory=list)  # [(at no, ödeme)] koşu altındaki "GANYAN(n) :x,xx" satırı (bağımsız kontrol)
    runners: list[Runner] = field(default_factory=list)


def derece_to_s(s: str | None) -> float | None:
    """'2.22.95' → 142.95 ; '1.09.18' → 69.18"""
    if not s or not RE_DERECE.match(s):
        return None
    m, sec, cs = s.split(".")
    return int(m) * 60 + int(sec) + int(cs) / 100


def tr_float(s: str) -> float | None:
    try:
        return float(s.replace(".", "").replace(",", ".")) if "," in s else float(s.replace(".", ""))
    except ValueError:
        return None


def _bold(w) -> bool:
    return "Kal" in w["fontname"] or "Bold" in w["fontname"]


def _columns(pdf) -> list[list[dict]]:
    cols = []
    for pg in pdf.pages:
        mid = pg.width / 2
        words = pg.extract_words(extra_attrs=["size", "fontname"], keep_blank_chars=False)
        for side in (0, 1):
            col = []
            for w in words:
                if (w["x0"] < mid) == (side == 0):
                    w = dict(w)
                    w["rx"] = w["x0"] - (RIGHT_OFFSET if side else 0.0)
                    col.append(w)
            col.sort(key=lambda w: (round(w["top"], 0), w["rx"]))
            cols.append(col)
    return cols


def _is_race_header(w, nxt) -> bool:
    return (_bold(w) and re.match(r"^\d{1,2}\.$", w["text"]) and nxt is not None
            and nxt["text"].startswith("Koşu") and w["rx"] < 50 and w["size"] > 8.4)


def _is_anchor(w) -> bool:
    return _bold(w) and w["text"].isdigit() and 48 <= w["rx"] <= 60 and 7.6 <= w["size"] <= 8.6


def _parse_header(race: Race, ws: list[dict]) -> None:
    cond = [w["text"] for w in ws if _bold(w) and 7.8 <= w["size"] <= 8.3 and w["rx"] >= 60]
    race.conditions = " ".join(cond)
    texts = [w["text"] for w in ws]
    for w in ws:
        t = w["text"]
        if race.post_time is None and RE_TIME.match(t) and w["rx"] < 60:
            race.post_time = t.replace(".", ":")
        m = RE_DIST.match(t)
        if m and race.distance_m is None:
            race.distance_m = int(m.group(1))
        if race.surface is None and (t in SURFACES or (60 <= w["rx"] <= 70 and t.isalpha() and not RE_DIST.match(t)
                                                        and w["size"] < 7.5 and t[0].isupper() and t not in ("Yetiş.Primi:",))):
            race.surface = t
        if RE_DERECE.match(t) and w["rx"] > 260:
            race.record_time_s = derece_to_s(t)
    p1 = next((w for w in ws if w["text"] == "1.)"), None)
    if p1 is not None:
        right = [w for w in ws if w["rx"] > p1["rx"] and abs(w["top"] - p1["top"]) < 2]
        if right:
            v = min(right, key=lambda w: w["rx"])["text"]
            race.currency = re.sub(r"[\d.,]", "", v) or None
            race.prize_1 = tr_float(re.sub(r"[^\d.,]", "", v))


def _parse_runner(ws: list[dict], pos: int) -> Runner | None:
    anchor = next(w for w in ws if _is_anchor(w))
    row2_age = next((w for w in ws if RE_AGE.match(w["text"]) and 60 <= w["rx"] <= 72 and not _bold(w)), None)
    if row2_age is None:
        return None
    r2top = row2_age["top"]
    ws = [w for w in ws if w["top"] < r2top + 9.5 and "Times" not in w["fontname"]]
    row1 = [w for w in ws if w["top"] < r2top - 3 and w is not anchor]
    row2 = [w for w in ws if w["top"] >= r2top - 3]
    name, equip = [], []
    scratched = False
    for w in sorted([w for w in row1 if 60 <= w["rx"] < 203 and not (6.2 <= w["size"] < 6.75) and (_bold(w) or w["size"] < 6.2)], key=lambda w: w["rx"]):
        if w["text"] == "(Koşmaz)":
            scratched = True
        elif w["size"] < 6.3:
            equip.append(w["text"])
        else:
            name.append(w["text"])
    jockey = " ".join(w["text"] for w in sorted(row1, key=lambda w: w["rx"]) if 60 <= w["rx"] < 203 and 6.2 <= w["size"] < 6.75 and w["text"] != "AP")
    trainer = " ".join(w["text"] for w in row1 if 190 <= w["rx"] < 246 and not _bold(w))
    owner = " ".join(w["text"] for w in sorted(row1, key=lambda w: (w["top"], w["rx"])) if w["rx"] >= 246 and not _bold(w))
    r2 = sorted(row2, key=lambda w: (round(w["top"] - r2top) > 5, w["rx"]))
    age = color = sex = None
    weight = None
    origin, hp, derece, ganyan, margin = [], None, None, None, []
    status = "Koşmaz" if scratched else None
    main = [w for w in r2 if abs(w["top"] - r2top) < 2.5 or (w["rx"] >= 215 and -1 < w["top"] - r2top < 5)]
    # orijin taşması: bir alt satırda, solda başlayan, ödeme metni içermeyen kısa parça
    wrap = [w for w in r2 if w not in main and 4.5 < w["top"] - r2top < 9 and w["rx"] < 215
            and ":" not in w["text"] and "(" + w["text"].strip("()") + ")" == w["text"] and not any(c.isdigit() for c in w["text"])]
    seq = sorted(main, key=lambda w: w["rx"])
    i = 0
    if i < len(seq) and RE_AGE.match(seq[i]["text"]):
        age = int(seq[i]["text"][:-1]); i += 1
    if i < len(seq):
        color = seq[i]["text"]; i += 1
    if i < len(seq):
        sex = seq[i]["text"]; i += 1
    if i < len(seq) and RE_WEIGHT.match(seq[i]["text"]):
        weight = tr_float(seq[i]["text"]); i += 1
    for w in seq[i:]:
        t = w["text"]
        if RE_DERECE.match(t) and 215 <= w["rx"] < 245:
            derece = t
        elif re.fullmatch(r"\d{1,3}\d\.\d{2}\.\d{2}", t) and 205 <= w["rx"] < 245:
            hp, derece = int(t[:-7]), t[-7:]  # yapışık "HP+derece": "1001.27.50" → 100, 1.27.50
        elif RE_GANYAN.match(t) and 240 <= w["rx"] < 272:
            ganyan = tr_float(t)
        elif t in ("Koşmaz", "Derecesiz"):
            status = t
        elif w["rx"] >= 262 and not RE_GANYAN.match(t):
            margin.append(t)
        elif t.isdigit() and 200 <= w["rx"] < 240:
            hp = int(t)
        elif re.fullmatch(r".*\)\d{1,3}", t) and w["rx"] < 240:
            m = re.fullmatch(r"(.*\))(\d{1,3})", t)
            origin.append(m.group(1)); hp = int(m.group(2))
        else:
            origin.append(t)
    origin += [w["text"] for w in sorted(wrap, key=lambda w: w["rx"])]
    org = " ".join(origin)
    sire = dam = None
    if "-" in org:
        sire, dam = [x.strip() for x in org.split("-", 1)]
    return Runner(
        finish_pos=pos if derece else None,
        horse_no=int(anchor["text"]), horse_name=" ".join(name), equipment=equip,
        jockey=jockey, trainer=trainer, owner=owner, age=age, color=color, sex=sex,
        weight_kg=weight, origin=org, sire=sire, dam=dam, hp=hp,
        finish_time_s=derece_to_s(derece), sp_odds=ganyan, margin=" ".join(margin) or None,
        scratched=scratched or status == "Koşmaz", status=status,
    )


def parse_results(path: str | Path) -> list[Race]:
    races: list[Race] = []
    tail: list[Race] = []  # başlığı sütunun sonunda kalan, atları sonraki sütuna taşan koşular
    with pdfplumber.open(path) as pdf:
        for col in _columns(pdf):
            races_before = len(races)
            cur = orphan = None
            # başlık ve at çapalarının indeksleri
            marks = []
            kosu_words = [x for x in col if x["text"].startswith("Koşu") and x["rx"] < 60 and x["size"] > 8.4]
            for i, w in enumerate(col):
                nxt = next((x for x in kosu_words if -2 < x["top"] - w["top"] < 10), None)
                if _is_race_header(w, nxt):
                    marks.append(("H", w["top"], i))
                elif _is_anchor(w) and w["top"] > 40:
                    marks.append(("A", w["top"], i))
            marks.sort(key=lambda m: m[1])
            for k, (kind, top, idx) in enumerate(marks):
                nxt_top = marks[k + 1][1] if k + 1 < len(marks) else 1e9
                if kind == "H":
                    race = Race(race_no=int(col[idx]["text"].rstrip(".")))
                    first_anchor = next((m[1] for m in marks[k + 1:] if m[0] == "A"), nxt_top)
                    hdr = [w for w in col if top - 6 <= w["top"] < first_anchor - 8]
                    # 2025+ düzeni: koşul satırı koşu numarasının ~9 pt üstünde (yalnız koşul fontu alınır)
                    hdr = [w for w in col if top - 13 <= w["top"] < top - 6 and _bold(w) and 7.8 <= w["size"] <= 8.3 and w["rx"] >= 60] + hdr
                    _parse_header(race, hdr)
                    races.append(race)
                    cur = race
                else:
                    if not races:
                        continue
                    if cur is None:  # sütunun başındaki sahipsiz atlar
                        cur = orphan = tail.pop(0) if tail else races[-1]
                    lo = top - 8
                    hi = nxt_top - 8 if marks[k + 1:] and marks[k + 1][0] == "A" else nxt_top - 2
                    ws = [w for w in col if lo <= w["top"] < hi] + [w for w in col if k > 0 and marks[k - 1][0] == "A" and top - 12.5 <= w["top"] < top - 8 and _bold(w) and w["size"] >= 6.8 and 60 <= w["rx"] < 157]
                    race = cur
                    r = _parse_runner(ws, len(race.runners) + 1)
                    if r:
                        race.runners.append(r)
            if marks and marks[-1][0] == "H":
                tail.append(races[-1])
            # Ganyan ödeme satırı: "GANYAN(4)" ":3,30" (çoklu bahisler "6'LI GANYAN(4/1/...)" eğik çizgili, eşleşmez)
            for i, w in enumerate(col):
                m = re.fullmatch(r"GANYAN\((\d{1,2})\)(?::([\d.]+,\d{2}))?", w["text"])
                if not m or (i > 0 and col[i - 1]["text"].endswith(("'LI", "'LÜ", "'Lİ", "'LU"))):
                    continue
                val = m.group(2)
                if val is None and i + 1 < len(col):
                    m2 = re.fullmatch(r":([\d.]+,\d{2})", col[i + 1]["text"])
                    val = m2.group(1) if m2 else None
                if val is None:
                    continue
                prev = [m3 for m3 in marks if m3[0] == "H" and m3[1] <= w["top"]]
                target = None
                if prev:
                    rn = int(col[prev[-1][2]]["text"].rstrip("."))
                    target = next((rc for rc in races if rc.race_no == rn), None)
                elif orphan is not None or races_before:
                    target = orphan if orphan is not None else races[races_before - 1]
                if target is not None:
                    target.ganyan_payout.append((int(m.group(1)), tr_float(val)))
            # Son 800 (koşu sonu satırı): sütun metninden yakala, en yakın önceki koşuya yaz
            for i, w in enumerate(col):
                if "800" in w["text"] and i + 1 < len(col):
                    m = re.search(r":?(\d\.\d{2}\.\d{2}(?:-\d\.\d{2}\.\d{2})?)", " ".join(x["text"] for x in col[i:i + 3]))
                    prev = [m2 for m2 in marks if m2[0] == "H" and m2[1] <= w["top"]]
                    if m and prev:
                        rn = int(col[prev[-1][2]]["text"].rstrip("."))
                        for rc in races:
                            if rc.race_no == rn and rc.last800 is None:
                                rc.last800 = m.group(1)
    # Yabancı sonuçlarda derece yok: bitiş sırası satır sırasıdır (koşmaz/derecesiz hariç).
    for rc in races:
        if rc.runners and not any(x.finish_time_s for x in rc.runners):
            pos = 0
            for x in rc.runners:
                if x.status is None and not x.scratched:
                    pos += 1
                    x.finish_pos = pos
    races.sort(key=lambda r: r.race_no)
    return races


if __name__ == "__main__":
    import json, sys
    out = [asdict(r) for r in parse_results(sys.argv[1])]
    print(json.dumps(out, ensure_ascii=False, indent=1))
