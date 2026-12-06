"""Koşu simülasyonu (SPEC §6.2).

Yurt içi:  her at için figür ~ N(μ_i, σ_i); büyük figür = hızlı. N simülasyonda sıralama sayılır.
           Derece: T = par · exp(-fig/1000 + v),  v ~ N(0, σ_v) koşunun tamamına ortak pist farkı
           (tahmin anında o günün pisti bilinmez; belirsizliği aralığa girer, sıralamayı değiştirmez).
Yabancı:   derece yok. Galibiyet olasılıkları p_i → Plackett-Luce sıralaması (Gumbel hilesi, kesin örnekleme).

Çıktı her koşu için: p_win, p_top3, pos_dist (at × sıra), derece p10/p50/p90 (yalnız yurt içi).
"""
from __future__ import annotations

import numpy as np


def _rank_stats(score: np.ndarray) -> dict:
    """score: (n_sim, n_at), büyük = önde. Sıra dağılımı ve olasılıklar."""
    n_sim, n = score.shape
    order = np.argsort(-score, axis=1)                       # her simülasyonda önden arkaya at indeksleri
    pos = np.empty_like(order)
    pos[np.arange(n_sim)[:, None], order] = np.arange(n)     # pos[s, i] = i. atın sırası (0 = birinci)
    dist = np.zeros((n, n))
    for k in range(n):
        dist[:, k] = (pos == k).mean(axis=0)
    return {"p_win": dist[:, 0].copy(), "p_top3": dist[:, :min(3, n)].sum(axis=1), "pos_dist": dist}


def simulate_domestic(mu: np.ndarray, sigma: np.ndarray, par_s: float | None = None, sigma_v: float = 0.006,
                      n_sim: int = 10000, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    mu = np.asarray(mu, float); sigma = np.asarray(sigma, float)
    fig = mu[None, :] + sigma[None, :] * rng.standard_normal((n_sim, len(mu)))
    out = _rank_stats(fig)
    if par_s:
        v = sigma_v * rng.standard_normal((n_sim, 1))
        t = par_s * np.exp(-fig / 1000 + v)
        out["time_p10"], out["time_p50"], out["time_p90"] = np.percentile(t, [10, 50, 90], axis=0)
    return out


def simulate_pl(p_win: np.ndarray, n_sim: int = 10000, seed: int = 0) -> dict:
    """Plackett-Luce: log p + Gumbel gürültüsüyle sıralama = PL modelinden kesin örnek."""
    rng = np.random.default_rng(seed)
    p = np.clip(np.asarray(p_win, float), 1e-9, None)
    p = p / p.sum()
    g = -np.log(-np.log(rng.uniform(size=(n_sim, len(p)))))
    out = _rank_stats(np.log(p)[None, :] + g)
    out["p_win"] = p  # birinci olma olasılığı tanım gereği p
    return out


def p_win_analytic_mc(mu: np.ndarray, sigma: np.ndarray, n_sim: int = 4000, seed: int = 0) -> np.ndarray:
    """Kalibrasyon döngüleri için hızlı p_win (yalnız birinci)."""
    rng = np.random.default_rng(seed)
    fig = mu[None, :] + sigma[None, :] * rng.standard_normal((n_sim, len(mu)))
    return np.bincount(fig.argmax(axis=1), minlength=len(mu)) / n_sim
