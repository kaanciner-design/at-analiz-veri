"""Walk-forward backtest (SPEC §6.4, §6.6).

Her test ayı M için model YALNIZCA M'den önceki satırlarla eğitilir, M'deki koşular tahmin edilir.
(Özellikler zaten koşu tarihinden önceki veriyle hesaplanıyor; bunu tests/test_leakage.py kanıtlıyor.)

Karşılaştırılanlar (aynı koşular):
  sim     : figür μ/σ + Monte Carlo (ana model)
  clf     : aynı özelliklerle LightGBM sınıflandırıcı (koşu içinde normalize)
  market  : kapanış ganyanının örtük olasılığı (1/oran, normalize). Kazanmak için değil, KIYAS için
            (uygulamada ve Repo B'de oran gösterilmez).
  naive_hp: en yüksek handikap puanı (yoksa son 6 yarış ortalaması en iyi olan)
  uniform : 1/n

Ölçütler: log loss, Brier (çok sınıflı), top-1 isabet, kazananın modelin ilk 3'ünde olması,
p_win kalibrasyon tablosu, p_top3 Brier, derece p10-p90 kapsama ve p50 MAE.

Kullanım:  PYTHONPATH=src .venv/bin/python -m horse.evaluate.backtest [--start 2023-01] [--every 1]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

from horse.features.build import DATA, build_all
from horse.model.sim import simulate_domestic, simulate_pl
from horse.model.train import race_normalize, runners_for_prediction, train_domestic, train_foreign

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / "reports"


def _valid_races(df: pd.DataFrame) -> pd.DataFrame:
    """Değerlendirmeye giren koşular: ≥3 koşan at ve tam olarak bir birinci."""
    g = df.groupby("race_id")
    ok = (g.won.transform("sum") == 1) & (g.horse_no.transform("count") >= 3)
    return df[ok]


def _market(df: pd.DataFrame) -> np.ndarray:
    inv = 1.0 / df.sp_odds.where(df.sp_odds > 1.0)
    full = inv.notna().groupby(df.race_id).transform("all")
    p = race_normalize(df, inv.fillna(0).values)
    return np.where(full, p, np.nan)


def _naive(df: pd.DataFrame) -> np.ndarray:
    score = df.hp.fillna(-1) * 100 - df.l6_mean.fillna(9)
    best = score.groupby(df.race_id).transform("max")
    pick = (score == best).astype(float)
    return race_normalize(df, pick.values)


def predict_month(model, te: pd.DataFrame, dom: bool, seed: int = 0) -> pd.DataFrame:
    te = te.copy()
    if dom:
        mu, sig = model.predict_mu_sigma(te)
        te["mu"], te["sigma"] = mu, sig
        te["p_clf"] = model.predict_clf(te)
        p_sim = np.zeros(len(te)); p_t3 = np.zeros(len(te))
        for _, idx in te.groupby("race_id", sort=False).indices.items():
            r = simulate_domestic(mu[idx], sig[idx], n_sim=4000, seed=seed)
            p_sim[idx], p_t3[idx] = r["p_win"], r["p_top3"]
        te["p_simonly"] = p_sim
        te["p_sim"] = model.combine(te, p_sim, te["p_clf"].values)  # ana model = simülasyon + sınıflandırıcı harmanı
        # ilk 3 olasılığı harmanlanmış p_win'den Plackett-Luce ile (yayındaki yöntem; sıralamalar tutarlı)
        for _, idx in te.groupby("race_id", sort=False).indices.items():
            p_t3[idx] = simulate_pl(te["p_sim"].values[idx], n_sim=4000, seed=seed)["p_top3"]
        te["p_top3"] = p_t3
        # derece aralığı (analitik): log T ~ N(log par − μ/1000, (σ/1000)² + σ_v²)
        s = np.sqrt((sig / 1000) ** 2 + model.sigma_v ** 2) * model.time_scale
        m = te.log_par.values - mu / 1000
        te["t_p10"], te["t_p50"], te["t_p90"] = (np.exp(m + norm.ppf(q) * s) for q in (0.1, 0.5, 0.9))
    else:
        p = model.predict_pwin(te)
        te["p_sim"] = p; te["p_clf"] = p
        p_t3 = np.zeros(len(te))
        for _, idx in te.groupby("race_id", sort=False).indices.items():
            p_t3[idx] = simulate_pl(p[idx], n_sim=4000, seed=seed)["p_top3"]
        te["p_top3"] = p_t3
    te["p_market"] = _market(te)
    te["p_naive"] = _naive(te)
    te["p_uniform"] = 1.0 / te.groupby("race_id").horse_no.transform("count")
    return te


def run(start: str = "2023-01", every: int = 1, dom: bool = True, min_prior: int = 300,
        X: pd.DataFrame | None = None) -> pd.DataFrame:
    if X is None:
        _, X = build_all(min_prior=min_prior)
    X = runners_for_prediction(X[X.dom == dom])
    X["month"] = X.date.dt.to_period("M")
    months = [m for m in sorted(X.month.unique()) if m >= pd.Period(start, "M")]
    preds, infos, model = [], {}, None
    for i, m in enumerate(months):
        if model is None or i % every == 0:
            tr = X[X.month < m]
            model, info = train_domestic(tr) if dom else train_foreign(tr)
            infos[str(m)] = info
            print(m, "eğitildi", {k: v for k, v in info.items() if k != "k_losses"}, flush=True)
        te = _valid_races(X[X.month == m])
        if len(te):
            preds.append(predict_month(model, te, dom, seed=i))
    P = pd.concat(preds, ignore_index=True)
    tag = "domestic" if dom else "foreign"
    P.to_parquet(DATA / f"backtest_{tag}.parquet", index=False)
    (REPORTS / f"backtest_{tag}_train.json").write_text(json.dumps(infos, ensure_ascii=False, indent=1), encoding="utf-8")
    return P


# ---------------------------------------------------------------- ölçütler
def metrics(P: pd.DataFrame, col: str) -> dict:
    d = P[P[col].notna()]
    d = d[d[col].notna().groupby(d.race_id).transform("count") == d.groupby(d.race_id).horse_no.transform("count")]
    if d.empty:
        return {}
    p = d[col].clip(1e-4, 1.0)
    p = p / p.groupby(d.race_id).transform("sum")
    y = d.won
    races = d.race_id.nunique()
    ll = -np.log(p[y == 1]).mean()
    brier = ((p - y) ** 2).groupby(d.race_id).sum().mean()
    rank = p.groupby(d.race_id).rank(ascending=False, method="first")
    top1 = ((rank == 1) & (y == 1)).sum() / races
    in3 = ((rank <= 3) & (y == 1)).sum() / races
    return {"koşu": races, "log loss": ll, "Brier": brier, "top-1 isabet": top1, "kazanan ilk 3'te": in3}


def calibration(P: pd.DataFrame, col: str = "p_sim", bins=(0, .05, .1, .15, .2, .3, .4, .5, .7, 1.0)) -> pd.DataFrame:
    b = pd.cut(P[col], bins, include_lowest=True)
    return P.groupby(b, observed=True).agg(at=("won", "size"), tahmin=(col, "mean"), gerçek=("won", "mean")).round(3)


def time_metrics(P: pd.DataFrame) -> dict:
    d = P[P.finish_time_s.notna() & P.t_p50.notna()]
    if d.empty:
        return {}
    cover = ((d.finish_time_s >= d.t_p10) & (d.finish_time_s <= d.t_p90)).mean()
    mae = (d.finish_time_s - d.t_p50).abs().mean()
    w = d[d.won == 1]
    return {"at": len(d), "p10-p90 kapsama (hedef ≈ %80)": cover, "p50 MAE sn (tüm atlar)": mae,
            "p50 MAE sn (kazananlar)": (w.finish_time_s - w.t_p50).abs().mean()}


def choose_thresholds(P: pd.DataFrame, col: str = "p_sim") -> dict:
    """SPEC §6.2.1: eşik yalnızca seçim penceresinde (backtest'in ilk yarısı) seçilir, ikinci yarıda raporlanır."""
    R = P.loc[P.groupby("race_id")[col].idxmax(), ["race_id", "date", col, "won"]].rename(columns={col: "conf"})
    days = np.sort(R.date.unique())
    cut = days[len(days) // 2]
    sel, rep = R[R.date < cut], R[R.date >= cut]
    best = None
    for t in np.round(np.arange(0.20, 0.71, 0.01), 2):
        s = sel[sel.conf >= t]
        if s.empty:
            continue
        per_day = s.groupby("date").size().reindex(sel.date.unique(), fill_value=0).mean()
        if s.won.mean() >= 0.40 and per_day >= 2:
            best = float(t); break
    t_net = best if best is not None else 0.35
    t_acik = float(sel.conf.quantile(0.25))
    def summ(df):
        n = df[df.conf >= t_net]; a = df[df.conf < t_acik]
        nd = df.date.nunique()
        return {"netleşen koşu/gün": len(n) / max(nd, 1), "netleşen isabet": n.won.mean() if len(n) else None,
                "açık koşu/gün": len(a) / max(nd, 1), "açık koşuda favori isabeti": a.won.mean() if len(a) else None,
                "tüm koşularda favori isabeti": df.won.mean()}
    return {"T_net": t_net, "T_net_bulundu": best is not None, "T_acik": t_acik, "seçim_bitiş": str(pd.Timestamp(cut).date()),
            "seçim penceresi": summ(sel), "rapor penceresi (görülmemiş)": summ(rep)}


def report(P: pd.DataFrame, dom: bool) -> str:
    tag = "Yurt içi" if dom else "Yabancı"
    cols = [("p_sim", "Model (harman: simülasyon + sınıflandırıcı)" if dom else "Model (sınıflandırıcı + PL)")]
    if dom:
        cols += [("p_simonly", "Yalnız simülasyon (hız puanı)"), ("p_clf", "Yalnız LGBM sınıflandırıcı")]
    cols += [("p_naive", "Naif: en yüksek HP / son 6"), ("p_uniform", "Rastgele (1/n)"),
             ("p_market", "Piyasa (kapanış ganyanı, yalnız kıyas)")]
    rows = {name: metrics(P, c) for c, name in cols}
    rows["Naif: en yüksek HP / son 6"]["log loss"] = np.nan  # tek ata %100 verir; log loss anlamsız
    rows["Naif: en yüksek HP / son 6"]["Brier"] = np.nan
    tab = pd.DataFrame(rows).T
    out = [f"# Backtest — {tag}", "",
           f"Dönem: {P.date.min().date()} → {P.date.max().date()} · walk-forward, her ay yalnızca önceki veriyle eğitim.", "",
           "## Karşılaştırma", "", tab.to_markdown(floatfmt=".4f"), "",
           "Log loss ve Brier: küçük daha iyi. Piyasa kıyas içindir; oran uygulamada gösterilmez.", "",
           "## Kalibrasyon (p_win)", "", calibration(P).to_markdown(), ""]
    if dom:
        out += ["## Derece tahmini", "", pd.Series(time_metrics(P)).to_frame("değer").to_markdown(floatfmt=".3f"), ""]
        y3 = (P.finish_pos <= 3).astype(float)
        out += [f"p_top3 Brier: {((P.p_top3 - y3) ** 2).mean():.4f} (temel: {((y3.mean() - y3) ** 2).mean():.4f})", ""]
    th = choose_thresholds(P)
    out += ["## Netleşen / Açık koşu eşikleri (SPEC §6.2.1)", "", "```", json.dumps(th, ensure_ascii=False, indent=1, default=float), "```", ""]
    by_m = P.groupby(P.date.dt.to_period("M")).apply(lambda d: pd.Series(metrics(d, "p_sim")), include_groups=False)
    out += ["## Aylara göre (model)", "", by_m.to_markdown(floatfmt=".3f"), ""]
    return "\n".join(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", default="2023-01")
    ap.add_argument("--every", type=int, default=1)
    ap.add_argument("--foreign", action="store_true")
    ap.add_argument("--min-prior", type=int, default=300)
    a = ap.parse_args()
    dom = not a.foreign
    P = run(a.start, a.every, dom=dom, min_prior=a.min_prior)
    txt = report(P, dom)
    (REPORTS / f"backtest_{'domestic' if dom else 'foreign'}.md").write_text(txt, encoding="utf-8")
    print(txt[:3000])
