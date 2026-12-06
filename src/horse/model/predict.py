"""Günlük tahmin (SPEC §6, §9.1): program PDF'lerinden henüz koşulmamış koşular → yayın nesneleri.

Akış: program satırları geçmişin sonuna eklenir → özellikler (build_all, aynı kurallar) → model → simülasyon
→ faktörler (rakiplere göre katkılar) → şablon yorum.
Yurt içi: harman p_win (figür simülasyonu + sınıflandırıcı); ilk 3 ve sıra dağılımı harmanlanmış p_win'den
Plackett-Luce ile (backtest'te daha isabetli ve sıralamayla tutarlı). Derece aralığı: log T ~ N(log par − μ/1000, s²).
Yabancı: sınıflandırıcı + Plackett-Luce, derece yok.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import norm

from horse import config as C
from horse.features.build import FEATURES, FEATURES_FOREIGN, build_all
from horse.model import explain
from horse.model.sim import simulate_pl
from horse.parse.normalize import horse_base
from horse.publish import commentary as K

CUTS = {"domestic": (2.0, 5.0, 10.0), "foreign": (0.08, 0.2, 0.4)}  # figür puanı / log-odds


def _fix_ids(eu: pd.DataFrame, hist: pd.DataFrame) -> pd.DataFrame:
    """Program kimliği geçmişte yoksa (sonuç PDF'i uzun anne adını kesmiş olabilir) ad + baba ile eşleştir."""
    known = set(hist.horse_id)
    h = hist[["horse_id", "horse_name", "sire"]].copy()
    h["k"] = h.horse_name.map(horse_base) + "|" + h.sire.map(horse_base)
    last = h.drop_duplicates("k", keep="last").set_index("k").horse_id
    eu = eu.copy()
    k = eu.horse_name.map(horse_base) + "|" + eu.sire.map(horse_base)
    miss = ~eu.horse_id.isin(known) & k.isin(last.index)
    eu.loc[miss, "horse_id"] = k[miss].map(last)
    return eu


def _rnd(x, n=3):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), n)


def _race_type(cond: str | None) -> str | None:
    return cond.split(",")[0].strip() if isinstance(cond, str) and cond else None


def predict_upcoming(er: pd.DataFrame, eu: pd.DataFrame, dom_model=None, for_model=None, n_sim: int = 20000) -> list[dict]:
    """er/eu: store.upcoming_day_track çıktıları (DataFrame). Dönüş: koşu nesneleri listesi (SPEC §9.1)."""
    from horse.dataset.store import load_tables
    if er.empty or eu.empty:
        return []
    _, hist = load_tables()
    eu = _fix_ids(eu, hist)
    races, X = build_all(extra=(er, eu))
    X = X[X.race_id.isin(er.race_id)].copy()
    R = races.set_index("race_id")
    out = []
    for scope, model in (("domestic", dom_model), ("foreign", for_model)):
        if model is None:
            continue
        m, meta = model
        Xs = X[X.dom == (scope == "domestic")]
        act = Xs[~Xs.scratched.astype(bool)].copy()
        if act.empty:
            continue
        feats = FEATURES if scope == "domestic" else FEATURES_FOREIGN
        if scope == "domestic":
            mu, sig = m.predict_mu_sigma(act)
            from horse.model.sim import simulate_domestic
            p_sim = np.zeros(len(act))
            for _, idx in act.groupby("race_id", sort=False).indices.items():
                p_sim[idx] = simulate_domestic(mu[idx], sig[idx], n_sim=n_sim, seed=1)["p_win"]
            p = m.combine(act, p_sim, m.predict_clf(act))
            s = np.sqrt((sig / 1000) ** 2 + m.sigma_v ** 2) * m.time_scale
            mm = act.log_par.values - mu / 1000
            act["t10"], act["t50"], act["t90"] = (np.exp(mm + norm.ppf(q) * s) for q in (0.1, 0.5, 0.9))
            act["_m"], act["_s"] = mm, s
            contrib = explain.contributions(m.mu, act, feats)
            act["low"] = act.h_nfig.fillna(0) < 2
        else:
            p = m.predict_pwin(act)
            contrib = explain.contributions(m.clf, act, feats)
            act["low"] = act.h_n.fillna(0) < 2
        act["p_win"] = p
        rel = explain.relative_to_field(contrib, act.race_id)
        th = C.THRESHOLDS.get(scope)
        for rid, g in act.groupby("race_id", sort=False):
            r = R.loc[rid]
            idx = act.index.get_indexer(g.index)
            pl = simulate_pl(g.p_win.values, n_sim=n_sim, seed=2)
            n = len(g)
            order = np.argsort(-g.p_win.values)
            fav = float(g.p_win.max())
            race = {
                "race_id": rid, "date": str(pd.Timestamp(r.date).date()), "track": r.track,
                "track_key": rid.split("_")[1], "country": r.country, "race_no": int(r.race_no),
                "post_time": r.post_time, "breed": "Arap" if r.breed == "ARAP" else "İngiliz",
                "race_type": _race_type(r.conditions), "conditions": r.conditions,
                "distance_m": None if pd.isna(r.distance_m) else int(r.distance_m), "surface": r.surface,
                "field_size": n, "model": {"variant": "A", "version": meta.get("version")},
                "data_quality": "az_veri" if g.low.mean() >= 0.3 else "normal",
                "base_time_s": _rnd(np.exp(r.log_par), 2) if scope == "domestic" and pd.notna(r.get("log_par")) else None,
                "netlesen": bool(th and fav >= th["T_net"]), "acik_kosu": bool(th and fav < th["T_acik"]),
            }
            if scope == "domestic" and g._m.notna().all():
                # pist farkı (σ_v) bütün atlara ORTAK: bireysel kısım + tek ortak sapma
                rng = np.random.default_rng(3)
                sv = m.sigma_v * m.time_scale
                si = np.sqrt(np.maximum(g._s.values ** 2 - sv ** 2, 1e-12))
                lt = (g._m.values[None, :] + si[None, :] * rng.standard_normal((4000, n))
                      + sv * rng.standard_normal((4000, 1)))
                w = np.exp(lt.min(axis=1))
                race["winner_time"] = dict(zip(("p10", "p50", "p90"), (round(float(v), 2) for v in np.percentile(w, [10, 50, 90]))))
            runners = []
            for j, (i, row) in enumerate(g.iterrows()):
                seed = f"{rid}|{row.horse_no}"
                facs = K.factor_items(rel.loc[i].to_dict(), seed, CUTS[scope])
                pd_ = pl["pos_dist"][j]
                runners.append({
                    "horse_no": int(row.horse_no), "horse_name": row.horse_name, "horse_id": row.horse_id,
                    "jockey": row.get("jockey_name") or row.jockey, "trainer": row.get("trainer_name") or row.trainer,
                    "weight_kg": _rnd(row.weight_kg, 1), "last6": row.last6 if isinstance(row.last6, str) else None,
                    "hp": None if pd.isna(row.hp) else int(row.hp), "draw": None if pd.isna(row.draw) else int(row.draw),
                    "age": None if pd.isna(row.age) else int(row.age),
                    "p_win": round(float(row.p_win), 4), "p_top3": round(float(pl["p_top3"][j]), 4),
                    "rank": int(np.where(order == j)[0][0]) + 1,
                    "expected_pos": round(float((pd_ * np.arange(1, n + 1)).sum()), 2),
                    "pos_dist": [round(float(v), 3) for v in pd_],
                    "time_s": ({"p10": _rnd(row.t10, 2), "p50": _rnd(row.t50, 2), "p90": _rnd(row.t90, 2)}
                               if scope == "domestic" else None),
                    "scratched": False, "low_data": bool(row.low), "factors": facs,
                    "note": K.horse_note(facs, bool(row.low), seed),
                })
            runners.sort(key=lambda x: x["rank"])
            for x in Xs[(Xs.race_id == rid) & Xs.scratched.astype(bool)].itertuples():
                runners.append({"horse_no": int(x.horse_no), "horse_name": x.horse_name, "horse_id": x.horse_id,
                                "jockey": getattr(x, "jockey_name", None) or x.jockey, "scratched": True})
            race["runners"] = runners
            race["summary"] = K.race_summary(runners, race)
            out.append(race)
    out.sort(key=lambda r: (r["date"], r["country"] != "TR", r["track"], r["race_no"]))
    return out
