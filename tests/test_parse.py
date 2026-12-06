"""Ayrıştırıcı regresyon testleri (SPEC §6.5): 16 fixture PDF (2021-2026, yurt içi + yabancı).

- Anlık görüntü: çıktı tests/fixtures/*.expected.json ile birebir aynı olmalı.
- Değişmezler: derece sırası monoton, ikramiye/mesafe dolu, kilo ve ad dolu.
- Elle doğrulanmış değerler: PDF metnindeki ödeme satırlarıyla (GANYAN(n) :x,xx) karşılaştırıldı.
"""
import json
from dataclasses import asdict
from pathlib import Path

import pytest

from horse.parse.program import parse_program
from horse.parse.results import parse_results

FX = Path(__file__).parent / "fixtures"
RESULTS = sorted(FX.glob("*Sonuclari-TR.pdf"))
PROGRAMS = sorted(FX.glob("*Programi-TR.pdf"))


def _get(races, no):
    return next(r for r in races if r.race_no == no)


@pytest.mark.parametrize("pdf", RESULTS + PROGRAMS, ids=lambda p: p.name[:40])
def test_snapshot(pdf):
    fn = parse_results if "Sonuclari" in pdf.name else parse_program
    got = json.loads(json.dumps([asdict(r) for r in fn(pdf)], ensure_ascii=False))
    exp = json.loads(pdf.with_suffix(".expected.json").read_text(encoding="utf-8"))
    assert got == exp


@pytest.mark.parametrize("pdf", RESULTS, ids=lambda p: p.name[:40])
def test_results_invariants(pdf):
    races = parse_results(pdf)
    assert races and [r.race_no for r in races] == list(range(1, len(races) + 1))
    for r in races:
        assert r.distance_m and r.prize_1 and r.surface and len(r.runners) >= 2
        fin = [x.finish_time_s for x in r.runners if x.finish_time_s]
        assert fin == sorted(fin)
        for x in r.runners:
            assert x.horse_name and x.jockey and x.weight_kg
        pos = [x.finish_pos for x in r.runners if x.finish_pos]
        assert pos == list(range(1, len(pos) + 1))
        if r.ganyan_payout:  # bağımsız kontrol: kazanan, koşu altındaki GANYAN(n) satırındaki at
            winner = next(x for x in r.runners if x.finish_pos == 1)
            assert winner.horse_no in {n for n, _ in r.ganyan_payout}


@pytest.mark.parametrize("pdf", PROGRAMS, ids=lambda p: p.name[:40])
def test_program_invariants(pdf):
    for r in parse_program(pdf):
        assert r.distance_m and r.entries
        for e in r.entries:
            assert e.horse_name and e.weight_kg and e.age


def test_manual_ankara_2024_07_18():
    races = parse_results(FX / "18.07.2024-Ankara-GunlukYarisSonuclari-TR.pdf")
    r = _get(races, 1)
    assert (r.distance_m, r.surface, r.prize_1, r.record_time_s, len(r.runners)) == (2100, "Kum", 186500.0, 132.77, 7)
    w = r.runners[0]
    assert (w.finish_pos, w.horse_no, w.horse_name, w.finish_time_s, w.sp_odds) == (1, 4, "SKY SPY", 142.95, 3.30)
    assert w.jockey == "A.KURŞUN" and w.trainer == "B.ŞİMŞEK"


def test_manual_istanbul_2024_12_07():
    races = parse_results(FX / "07.12.2024-İstanbul-GunlukYarisSonuclari-TR.pdf")
    r1 = _get(races, 1)
    assert (r1.runners[0].horse_no, r1.runners[0].horse_name, r1.runners[0].sp_odds) == (2, "EASTERN PILOT", 6.35)
    scr = [x for x in r1.runners if x.scratched]
    assert [(x.horse_no, x.horse_name) for x in scr] == [(3, "GIVE ME BREATH")]
    assert _get(races, 9).runners[0].horse_name == "ROZERYA" and _get(races, 9).runners[0].sp_odds == 2.40


def test_manual_two_digit_race_no():
    races = parse_results(FX / "01.10.2023-Adana-GunlukYarisSonuclari-TR.pdf")
    assert len(races) == 10 and _get(races, 10).distance_m == 1400


def test_manual_foreign_order_without_times():
    r = _get(parse_results(FX / "28.04.2024-LongchampFransa-GunlukYarisSonuclari-TR.pdf"), 1)
    w = r.runners[0]
    assert (w.finish_pos, w.horse_no, w.horse_name, w.sp_odds, w.finish_time_s) == (1, 3, "TRAFALGAR SQUARE", 2.95, None)
    assert r.currency == "€" and r.prize_1 == 27500.0


def test_manual_program_ankara():
    e = _get(parse_program(FX / "18.07.2024-Ankara-GunlukYarisProgrami-TR.pdf"), 1).entries[0]
    assert (e.horse_no, e.horse_name, e.draw, e.age, e.weight_kg, e.kgs, e.s20, e.last6) == \
        (1, "GRANDE OPUS", 4, 3, 59.5, 14, 14, "373476")
