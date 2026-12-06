"""Faz 2 testleri: sızıntı (SPEC §6.4) ve olasılık tutarlılığı.

Sızıntı: rastgele seçilen koşu günleri için, o günden SONRAKİ tüm veri silinip özellikler yeniden
hesaplanır; o günün koşularının özellikleri birebir aynı kalmalı. Aynı kalmıyorsa bir özellik
gelecekten bilgi alıyordur.
"""
import numpy as np
import pandas as pd
import pytest

from horse.features.build import DATA, FEATURES, build_all
from horse.model.sim import simulate_domestic, simulate_pl

HAS_DATA = (DATA / "races.parquet").exists() and (DATA / "runners.parquet").exists()


@pytest.mark.skipif(not HAS_DATA, reason="veri seti yok (önce horse.dataset.store)")
def test_no_leakage(tmp_path):
    races = pd.read_parquet(DATA / "races.parquet")
    run = pd.read_parquet(DATA / "runners.parquet")
    _, full = build_all(DATA, min_prior=40)
    days = sorted(races.date.unique())
    rng = np.random.default_rng(42)
    # Sona yakın günler daha çok geçmiş içerir; orta-son bölümden 5 gün, toplam ≥100 koşu hedefi
    cand = days[len(days) // 3: -1]
    picks = sorted(rng.choice(cand, size=min(5, len(cand)), replace=False))
    checked = 0
    for d in picks:
        keep = races[races.date <= d]
        sub = tmp_path / str(d)
        sub.mkdir()
        keep.to_parquet(sub / "races.parquet", index=False)
        run[run.race_id.isin(keep.race_id)].to_parquet(sub / "runners.parquet", index=False)
        _, cut = build_all(sub, min_prior=40)
        a = full[full.date == pd.Timestamp(d)].set_index(["race_id", "horse_no"])[FEATURES].sort_index()
        b = cut[cut.date == pd.Timestamp(d)].set_index(["race_id", "horse_no"])[FEATURES].sort_index()
        assert a.index.equals(b.index)
        pd.testing.assert_frame_equal(a, b, check_dtype=False, atol=1e-9)
        checked += a.index.get_level_values(0).nunique()
    assert checked >= 20


def test_sim_probabilities_sum():
    rng = np.random.default_rng(0)
    for n in (2, 5, 12, 16):
        mu, sig = rng.normal(0, 30, n), rng.uniform(10, 40, n)
        r = simulate_domestic(mu, sig, par_s=90.0, n_sim=3000)
        assert abs(r["p_win"].sum() - 1) < 1e-9
        assert abs(r["p_top3"].sum() - min(3, n)) < 1e-9
        assert np.allclose(r["pos_dist"].sum(axis=0), 1) and np.allclose(r["pos_dist"].sum(axis=1), 1)
        assert np.all(r["time_p10"] <= r["time_p50"]) and np.all(r["time_p50"] <= r["time_p90"])


def test_sim_order_follows_mu():
    r = simulate_domestic(np.array([50.0, 0.0, -50.0]), np.array([20.0, 20.0, 20.0]), n_sim=20000)
    assert r["p_win"][0] > r["p_win"][1] > r["p_win"][2]


def test_plackett_luce():
    p = np.array([0.5, 0.3, 0.15, 0.05])
    r = simulate_pl(p, n_sim=40000, seed=3)
    emp_win = r["pos_dist"][:, 0]
    assert np.allclose(emp_win, p, atol=0.01)  # Gumbel hilesi: birinci olma frekansı = p
    assert abs(r["p_top3"].sum() - 3) < 1e-9
