"""Günlük yarış programı PDF'i (TR, gün + hipodrom) ayrıştırıcısı. Yurt içi ve yabancı aynı düzen.

At bloğu:
  satır 1 (kalın): at no | ad [takılar küçük font] | jokey | antrenör | sahip
  satır 2: (start) yaş renk cinsiyet kilo | orijin | HP(~228) | KGS(~239) | S20(~255) | son6 (~278, sağa yaslı)
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from pathlib import Path

import pdfplumber

from .results import (Race, _bold, _columns, _is_race_header, _is_anchor, _parse_header, tr_float,
                      RE_AGE, RE_WEIGHT)

RE_DRAW = re.compile(r"^\((\d{1,2})\s?\)$")


@dataclass
class Entry:
    horse_no: int
    horse_name: str
    equipment: list[str]
    jockey: str
    trainer: str
    owner: str
    draw: int | None
    age: int | None
    color: str | None
    sex: str | None
    weight_kg: float | None
    origin: str
    sire: str | None
    dam: str | None
    damsire: str | None
    hp: int | None
    kgs: int | None
    s20: int | None
    last6: str | None
    scratched: bool = False


@dataclass
class ProgramRace(Race):
    entries: list[Entry] = field(default_factory=list)


def _parse_entry(ws: list[dict]) -> Entry | None:
    anchor = next(w for w in ws if _is_anchor(w))
    age_w = next((w for w in ws if RE_AGE.match(w["text"]) and 60 <= w["rx"] <= 72), None)
    if age_w is None:
        return None
    r2top = age_w["top"]
    ws = [w for w in ws if w["top"] < r2top + 9.5 and "Times" not in w["fontname"]]
    row1 = [w for w in ws if w["top"] < r2top - 3 and w is not anchor]
    row2 = [w for w in ws if abs(w["top"] - r2top) < 3]
    wrap = [w for w in ws if 4.5 < w["top"] - r2top < 9 and w["rx"] < 215
            and re.fullmatch(r"\([A-ZÇĞİÖŞÜ\s]+\)", w["text"] or "")]
    name, equip, scratched = [], [], False
    for w in sorted([w for w in row1 if 60 <= w["rx"] < 203 and not (6.2 <= w["size"] < 6.75) and (_bold(w) or w["size"] < 6.2)], key=lambda w: w["rx"]):
        if w["text"] in ("(Koşmaz)", "Koşmaz"):
            scratched = True
        elif w["size"] < 6.3:
            equip.append(w["text"])
        else:
            name.append(w["text"])
    jockey = " ".join(w["text"] for w in sorted(row1, key=lambda w: w["rx"]) if 60 <= w["rx"] < 203 and 6.2 <= w["size"] < 6.75 and w["text"] != "AP")
    trainer = " ".join(w["text"] for w in row1 if 190 <= w["rx"] < 246 and not _bold(w))
    owner = " ".join(w["text"] for w in sorted(row1, key=lambda w: (w["top"], w["rx"])) if w["rx"] >= 246 and not _bold(w))
    draw = None
    for w in ws:
        m = RE_DRAW.match(w["text"])
        if m and 45 <= w["rx"] <= 62 and w["top"] >= r2top - 4:
            draw = int(m.group(1))
    seq = sorted([w for w in row2 if w["rx"] >= 62], key=lambda w: w["rx"])
    age = int(seq[0]["text"][:-1]) if seq and RE_AGE.match(seq[0]["text"]) else None
    i = 1 if age is not None else 0
    color = seq[i]["text"] if i < len(seq) else None
    sex = seq[i + 1]["text"] if i + 1 < len(seq) else None
    weight = None
    if i + 2 < len(seq) and RE_WEIGHT.match(seq[i + 2]["text"]):
        weight = tr_float(seq[i + 2]["text"])
    rest = seq[i + 3:]
    origin, hp, kgs, s20, last6 = [], None, None, None, None
    for w in rest:
        t, x = w["text"], w["rx"]
        if x >= 266 and re.fullmatch(r"[0-9\-]{1,9}", t):
            last6 = t
        elif 251 <= x < 266 and t.isdigit():
            s20 = int(t)
        elif 235 <= x < 251 and t.isdigit():
            kgs = int(t)
        elif 218 <= x < 235 and t.isdigit():
            hp = int(t)
        else:
            m = re.fullmatch(r"(.*\))(\d{1,3})", t)  # "(HENRYTHENAVIGATOR)98" yapışık HP
            if m and x < 235:
                origin.append(m.group(1)); hp = int(m.group(2))
            else:
                origin.append(t)
    origin += [w["text"] for w in sorted(wrap, key=lambda w: w["rx"])]
    org = " ".join(origin)
    sire = dam = damsire = None
    if "-" in org:
        sire, rest_o = [x.strip() for x in org.split("-", 1)]
        m = re.match(r"^(.*?)\s*\(([^()]+)\)\s*$", rest_o)
        # yabancıda anne babası parantezde: "INNER SEA (HENRYTHENAVIGATOR)"; ülke kodu (IRE) ile karışmasın
        if m and len(m.group(2)) > 4:
            dam, damsire = m.group(1), m.group(2)
        else:
            dam = rest_o
    return Entry(horse_no=int(anchor["text"]), horse_name=" ".join(name), equipment=equip,
                 jockey=jockey, trainer=trainer, owner=owner, draw=draw, age=age, color=color, sex=sex,
                 weight_kg=weight, origin=org, sire=sire, dam=dam, damsire=damsire,
                 hp=hp, kgs=kgs, s20=s20, last6=last6, scratched=scratched)


def parse_program(path: str | Path) -> list[ProgramRace]:
    races: list[ProgramRace] = []
    tail: list[ProgramRace] = []  # başlığı sütun sonunda kalan koşular (atları sonraki sütunda)
    with pdfplumber.open(path) as pdf:
        for col in _columns(pdf):
            cur = None
            kosu_words = [x for x in col if x["text"].startswith("Koşu") and x["rx"] < 60 and x["size"] > 8.4]
            marks = []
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
                    race = ProgramRace(race_no=int(col[idx]["text"].rstrip(".")))
                    first_anchor = next((m[1] for m in marks[k + 1:] if m[0] == "A"), nxt_top)
                    _parse_header(race, [w for w in col if top - 13 <= w["top"] < top - 6 and _bold(w) and 7.8 <= w["size"] <= 8.3 and w["rx"] >= 60]
                                  + [w for w in col if top - 6 <= w["top"] < first_anchor - 8])
                    races.append(race)
                    cur = race
                elif races:
                    if cur is None:
                        cur = tail.pop(0) if tail else races[-1]
                    lo = top - 8
                    hi = nxt_top - 8 if marks[k + 1:] and marks[k + 1][0] == "A" else nxt_top - 2
                    e = _parse_entry([w for w in col if lo <= w["top"] < hi] + [w for w in col if k > 0 and marks[k - 1][0] == "A" and top - 12.5 <= w["top"] < top - 8 and _bold(w) and w["size"] >= 6.8 and 60 <= w["rx"] < 157])
                    if e:
                        cur.entries.append(e)
            if marks and marks[-1][0] == "H":
                tail.append(races[-1])
    races.sort(key=lambda r: r.race_no)
    return races


if __name__ == "__main__":
    import json, sys
    print(json.dumps([asdict(r) for r in parse_program(sys.argv[1])], ensure_ascii=False, indent=1))
