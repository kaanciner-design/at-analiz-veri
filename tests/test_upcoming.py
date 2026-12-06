"""Canlı tahmin = backtest koşulları: bir günün koşuları yalnızca program PDF'inden 'koşulmamış' satır olarak
eklendiğinde özellikleri, aynı koşular sonuçlarıyla geçmişteyken hesaplanan özelliklerle aynı olmalı.
(Tam veri gerekir; veri yoksa atlanır.)"""
import json
from dataclasses import asdict

import numpy as np
import pandas as pd
import pytest

from horse.dataset import store
from horse.features.build import FEATURES, build_all
from horse.fetch import tjk_cdn as T
from horse.model.predict import _fix_ids

DAY = "2026-11-29"


@pytest.mark.skipif(not (store.DATA / "runners.parquet").exists(), reason="veri seti yok")
def test_upcoming_features_match_history():
    from datetime import date
    from horse.parse.program import parse_program
    from horse import config as C
    d = date.fromisoformat(DAY)
    er, eu = [], []
    for tr in C.DOMESTIC:
        f = T.CACHE / T.day_path(d, tr, "GunlukYarisProgrami", "TR").lstrip("/")
        if f.exists():
            o = store.upcoming_day_track(DAY, tr, [asdict(r) for r in parse_program(f)])
            er += o["races"]; eu += o["runners"]
    if not er:
        pytest.skip("o günün programı önbellekte yok")
    er, eu = pd.DataFrame(er), pd.DataFrame(eu)
    _, hist = store.load_tables()
    eu = _fix_ids(eu, hist)
    _, Xa = build_all()
    _, Xb = build_all(extra=(er, eu))
    key = ["race_id", "horse_no"]
    a = Xa[Xa.race_id.isin(er.race_id) & ~Xa.scratched.astype(bool)].set_index(key)
    b = Xb[Xb.race_id.isin(er.race_id) & ~Xb.scratched.astype(bool)].set_index(key)
    common = a.index.intersection(b.index)
    assert len(common) >= 0.97 * len(a)
    a, b = a.loc[common], b.loc[common]
    assert (a.horse_id == b.horse_id).mean() > 0.99
    bad = {}
    for f in FEATURES:
        x, y = a[f].astype(float).values, b[f].astype(float).values
        ok = np.isclose(x, y, equal_nan=True, rtol=1e-6, atol=1e-6)
        if ok.mean() < 0.98:
            bad[f] = round(1 - ok.mean(), 3)
    assert not bad, f"farklı özellikler (oran): {bad}"
