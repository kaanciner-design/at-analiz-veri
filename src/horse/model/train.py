"""Model eğitimi (SPEC §6.2).

Yurt içi (derece var):
  1. μ modeli: LightGBM regresyon, hedef = hız figürü (fig). Yalnızca koşu öncesi özellikler.
  2. σ modeli: içteki doğrulama kısmının mutlak artıklarından LightGBM (az geçmişli atın belirsizliği büyük).
  3. k ölçeği: σ_i = k · σ̂_i; doğrulama koşularında simülasyon p_win log loss'unu en aza indiren k.
  Derecesiz/koşmayan at: μ eğitiminde yok, simülasyonda yer almaz (koşmaz) ya da kalan atlar gibi simüle edilir.
Yabancı (derece yok):
  LightGBM ikili sınıflandırıcı (won) → koşu içinde normalize → Plackett-Luce.
Karşılaştırma modeli (yurt içi): aynı özelliklerle ikili sınıflandırıcı (won), koşu içinde normalize.

Zaman sırası: train(df) yalnızca verilen satırları kullanır; son %15 tarih aralığı doğrulama içindir.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import lightgbm as lgb
import numpy as np
import pandas as pd

from horse.features.build import FEATURES, FEATURES_FOREIGN
from horse.model.sim import p_win_analytic_mc

REG_PARAMS = dict(objective="regression", learning_rate=0.03, num_leaves=31, min_data_in_leaf=80,
                  feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=5.0, verbose=-1, seed=7)
SIG_PARAMS = dict(objective="regression", learning_rate=0.05, num_leaves=15, min_data_in_leaf=200,
                  lambda_l2=10.0, verbose=-1, seed=7)
CLF_PARAMS = dict(objective="binary", learning_rate=0.03, num_leaves=31, min_data_in_leaf=80,
                  feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, lambda_l2=5.0, verbose=-1, seed=7)
K_GRID = np.round(np.arange(0.3, 2.01, 0.1), 2)


def _split_by_date(df: pd.DataFrame, frac: float = 0.15) -> tuple[pd.DataFrame, pd.DataFrame]:
    days = np.sort(df["date"].unique())
    cut = days[int(len(days) * (1 - frac))]
    return df[df.date < cut], df[df.date >= cut]


def _fit(params: dict, Xtr, ytr, Xva=None, yva=None, rounds: int = 3000) -> lgb.Booster:
    dtr = lgb.Dataset(Xtr, ytr, free_raw_data=False)
    if Xva is None:
        return lgb.train(params, dtr, num_boost_round=rounds)
    dva = lgb.Dataset(Xva, yva, reference=dtr)
    return lgb.train(params, dtr, num_boost_round=rounds, valid_sets=[dva],
                     callbacks=[lgb.early_stopping(100, verbose=False)])


def race_normalize(df: pd.DataFrame, raw: np.ndarray, col: str = "race_id") -> np.ndarray:
    s = pd.Series(raw, index=df.index)
    return (s / s.groupby(df[col]).transform("sum")).values


def runners_for_prediction(X: pd.DataFrame) -> pd.DataFrame:
    """Tahmin evreni: koşan (koşmaz olmayan) atlar."""
    return X[~X.scratched.astype(bool)]


@dataclass
class DomesticModel:
    mu: lgb.Booster
    sig: lgb.Booster
    clf: lgb.Booster
    k: float
    sigma_floor: float
    sigma_v: float
    time_scale: float = 1.0  # derece aralığı genişlik çarpanı (doğrulamada p10-p90 kapsaması %80'e ayarlanır)
    w_clf: float = 0.0  # son olasılık: p ∝ p_sim^(1-w) · p_clf^w (w doğrulamada seçilir)
    best_iter: dict = field(default_factory=dict)

    def combine(self, X: pd.DataFrame, p_sim: np.ndarray, p_clf: np.ndarray) -> np.ndarray:
        return log_blend(X, p_sim, p_clf, self.w_clf)

    def predict_mu_sigma(self, X: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        F = X[FEATURES]
        mu = self.mu.predict(F)
        sig = np.maximum(self.sig.predict(F), self.sigma_floor) * self.k
        return mu, sig

    def predict_clf(self, X: pd.DataFrame) -> np.ndarray:
        return race_normalize(X, self.clf.predict(X[FEATURES]))

    def predict_pwin(self, X: pd.DataFrame, n_sim: int = 4000) -> np.ndarray:
        mu, sig = self.predict_mu_sigma(X)
        out = np.zeros(len(X))
        for _, idx in X.groupby("race_id", sort=False).indices.items():
            out[idx] = p_win_analytic_mc(mu[idx], sig[idx], n_sim=n_sim)
        return out


def log_blend(X: pd.DataFrame, p_a: np.ndarray, p_b: np.ndarray, w: float) -> np.ndarray:
    a = (1 - w) * np.log(np.clip(p_a, 1e-4, 1)) + w * np.log(np.clip(p_b, 1e-4, 1))
    s = pd.Series(a, index=X.index)
    e = np.exp(s - s.groupby(X.race_id.values).transform("max"))
    return (e / e.groupby(X.race_id.values).transform("sum")).values


def _calibrate_k(va: pd.DataFrame, mu: np.ndarray, sig_raw: np.ndarray) -> tuple[float, dict]:
    groups = list(va.groupby("race_id", sort=False).indices.values())
    won = va["won"].values
    losses = {}
    for k in K_GRID:
        ll = []
        for idx in groups:
            if won[idx].sum() != 1:
                continue
            p = p_win_analytic_mc(mu[idx], sig_raw[idx] * k, n_sim=2000, seed=1)
            p = np.clip(p, 1e-4, 1); p = p / p.sum()
            ll.append(-np.log(p[won[idx] == 1][0]))
        losses[float(k)] = float(np.mean(ll))
    return min(losses, key=losses.get), losses


def train_domestic(X: pd.DataFrame) -> tuple[DomesticModel, dict]:
    """X: yurt içi, eğitime izin verilen (test tarihinden önceki) satırlar."""
    X = runners_for_prediction(X)
    tr, va = _split_by_date(X)
    trf, vaf = tr[tr.fig.notna()], va[va.fig.notna()]
    mu0 = _fit(REG_PARAMS, trf[FEATURES], trf.fig, vaf[FEATURES], vaf.fig)
    n_mu = max(mu0.best_iteration, 50)
    # σ: doğrulamanın ilk yarısında artıklar → mutlak artık modeli (√(π/2)·E|e| = σ, normal varsayımı)
    va1, va2 = _split_by_date(va, 0.5)
    va1f = va1[va1.fig.notna()]
    # Koşu içi artık: aynı koşudaki tüm atları ortak etkileyen sapma (o günün pisti) sıralamayı değiştirmez → çıkarılır
    e = pd.Series(va1f.fig.values - mu0.predict(va1f[FEATURES], num_iteration=n_mu), index=va1f.index)
    g = e.groupby(va1f.race_id.values)
    n = g.transform("count").clip(lower=2)
    res = (np.abs(e - g.transform("mean")) * np.sqrt(n / (n - 1)) * np.sqrt(np.pi / 2)).values
    sig0 = _fit(SIG_PARAMS, va1f[FEATURES], res, rounds=300)
    floor = float(np.percentile(res, 10))
    # k kalibrasyonu: doğrulamanın ikinci yarısı, tüm koşan atlar (derecesizler dahil; onlar da kaybetmiştir)
    va_ok = va2[va2.groupby("race_id").won.transform("sum") == 1]
    mu_va = mu0.predict(va_ok[FEATURES], num_iteration=n_mu)
    sig_va = np.maximum(sig0.predict(va_ok[FEATURES]), floor)
    k, losses = _calibrate_k(va_ok, mu_va, sig_va)
    # sınıflandırıcı: erken durdurma doğrulamanın ilk yarısında (ikinci yarı harman ağırlığı için temiz kalır)
    c0 = _fit(CLF_PARAMS, tr[FEATURES], tr.won, va1[FEATURES], va1.won)
    n_c = max(c0.best_iteration, 50)
    # harman ağırlığı: doğrulamanın ikinci yarısında log loss'u en aza indiren w
    p_sim_va = np.zeros(len(va_ok))
    for idx in va_ok.groupby("race_id", sort=False).indices.values():
        p_sim_va[idx] = p_win_analytic_mc(mu_va[idx], sig_va[idx] * k, n_sim=2000, seed=2)
    p_clf_va = race_normalize(va_ok, c0.predict(va_ok[FEATURES], num_iteration=n_c))
    wl = {}
    for w in np.round(np.arange(0, 1.01, 0.1), 2):
        p = log_blend(va_ok, p_sim_va, p_clf_va, w)
        wl[float(w)] = float(-np.log(np.clip(p[va_ok.won.values == 1], 1e-6, 1)).mean())
    w_clf = min(wl, key=wl.get)
    # derece aralığı: log T ~ N(log par − μ/1000, s²), s² = (kσ/1000)² + σ_v²; s'yi %80 kapsama verecek τ ile ölçekle
    sigma_v0 = float(tr.drop_duplicates(["date", "track", "surface"]).variant.std() or 0.006)
    tv = va_ok[va_ok.finish_time_s.notna() & va_ok.log_par.notna()]
    if len(tv) > 200:
        ii = va_ok.index.get_indexer(tv.index)
        s_t = np.sqrt((sig_va[ii] * k / 1000) ** 2 + sigma_v0 ** 2)
        z = np.abs(np.log(tv.finish_time_s.values) - (tv.log_par.values - mu_va[ii] / 1000)) / s_t
        time_scale = float(np.quantile(z, 0.8) / 1.2816)
    else:
        time_scale = 1.0
    # son modeller: tüm veriyle, erken durdurmada bulunan tur sayısıyla
    allf = X[X.fig.notna()]
    mu = _fit(REG_PARAMS, allf[FEATURES], allf.fig, rounds=n_mu)
    clf = _fit(CLF_PARAMS, X[FEATURES], X.won, rounds=n_c)
    # pist farkı belirsizliği: geçmiş günlük variant'ların std'si
    sigma_v = float(X.drop_duplicates(["date", "track", "surface"]).variant.std() or 0.006)
    m = DomesticModel(mu=mu, sig=sig0, clf=clf, k=k, sigma_floor=floor, sigma_v=sigma_v, w_clf=w_clf, time_scale=time_scale,
                      best_iter={"mu": n_mu, "clf": n_c})
    info = {"n_train": len(tr), "n_valid": len(va), "n_fig_train": len(trf), "k": k, "k_losses": losses, "w_clf": w_clf, "time_scale": time_scale,
            "sigma_floor": floor, "sigma_v": sigma_v, "mu_iter": n_mu, "clf_iter": n_c,
            "mu_rmse_valid": float(np.sqrt(np.mean((vaf.fig.values - mu0.predict(vaf[FEATURES], num_iteration=n_mu)) ** 2)))}
    return m, info


@dataclass
class ForeignModel:
    clf: lgb.Booster

    def predict_pwin(self, X: pd.DataFrame) -> np.ndarray:
        return race_normalize(X, self.clf.predict(X[FEATURES_FOREIGN]))


def train_foreign(X: pd.DataFrame) -> tuple[ForeignModel, dict]:
    X = runners_for_prediction(X)
    tr, va = _split_by_date(X)
    c0 = _fit(CLF_PARAMS, tr[FEATURES_FOREIGN], tr.won, va[FEATURES_FOREIGN], va.won)
    n = max(c0.best_iteration, 50)
    clf = _fit(CLF_PARAMS, X[FEATURES_FOREIGN], X.won, rounds=n)
    return ForeignModel(clf), {"n_train": len(X), "iter": n}
