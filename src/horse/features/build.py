"""Özellikler (SPEC §6.1, §6.2). KURAL: her özellik yalnızca koşu tarihinden ÖNCEKİ veriden hesaplanır.

Adımlar
1. Pist taban süresi (par): her ay için, o aydan önceki yurt içi kazanan dereceleriyle
   log(T) = a[hipodrom] + b·log(mesafe) regresyonu (zemin × ırk grubunda) + mesafe hücresi düzeltmesi (küçültülmüş).
2. Günlük pist farkı (variant): aynı gün/hipodrom/zemindeki kazananların par'dan ortalama sapması.
   (Yalnızca geçmiş koşuların figürünü hesaplamakta kullanılır; tahmin edilen koşunun kendi günü bilinmez.)
3. Hız figürü: fig = -1000·(log T_at − log par − variant)  (pozitif = hızlı; 1 birim ≈ derecenin binde biri)
4. At geçmişi, jokey/antrenör istatistikleri, program alanları, alan içi göreli değerler.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).resolve().parents[3] / "data"
DIST_BUCKETS = [0, 1250, 1650, 2050, 9999]


# ---------------------------------------------------------------- yükleme
def _race_class(c: str) -> tuple[str, float]:
    c = c if isinstance(c, str) else ""
    if re.search(r"\bG\s?([123])\b", c):
        return "GRUP", 10 - int(re.search(r"\bG\s?([123])\b", c).group(1))
    if "Listed" in c:
        return "LISTED", 6.5
    if re.search(r"KV-?\d", c):
        return "KV", 6.0
    m = re.search(r"Handikap\s*(\d+)", c)
    if m:
        return "HANDIKAP", int(m.group(1)) / 4
    m = re.search(r"ŞARTLI\s*(\d)|Şartlı\s*(\d)", c)
    if m:
        return "SARTLI", 2 + int(m.group(1) or m.group(2)) * 0.5
    if "Maiden" in c:
        return "MAIDEN", 1.5
    if "SATIŞ" in c or "Satış" in c:
        return "SATIS", 1.0
    if "Handikap" in c:
        return "HANDIKAP", 4.0
    if "Şartlı" in c:
        return "SARTLI", 3.0
    return "DIGER", np.nan


def load(data_dir: Path = DATA, extra: tuple[pd.DataFrame, pd.DataFrame] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """extra: henüz koşulmamış koşular (races, runners); geçmişin sonuna eklenir, özellikleri aynı kurallarla hesaplanır."""
    from horse.dataset.store import load_tables
    races, run = load_tables(data_dir)
    if extra is not None:
        er, eu = extra
        races = pd.concat([races[~races.race_id.isin(er.race_id)], er], ignore_index=True)
        run = pd.concat([run[~run.race_id.isin(er.race_id)], eu], ignore_index=True)
    for c in ("race_no", "distance_m", "prize_1", "record_time_s", "field_size"):
        races[c] = pd.to_numeric(races[c], errors="coerce")
    for c in ("horse_no", "age", "weight_kg", "draw", "hp", "kgs", "s20", "finish_pos", "finish_time_s", "sp_odds"):
        run[c] = pd.to_numeric(run[c], errors="coerce")
    run["scratched"] = run["scratched"].fillna(False).astype(bool)
    if "parse_ok" in races:  # sayfa geçişinde karışmış koşular (bkz. dataset/store.py) dışarıda
        races = races[races.parse_ok.fillna(True).astype(bool)]
        run = run[run.race_id.isin(races.race_id)]
    races["date"] = pd.to_datetime(races["date"])
    races["dom"] = races["country"].eq("TR")
    races["breed"] = np.where(races["conditions"].fillna("").str.contains("Arap"), "ARAP", "INGILIZ")
    cl = races["conditions"].map(_race_class)
    races["race_class"] = [c for c, _ in cl]
    races["class_level"] = [lv for _, lv in cl]
    ag = races["conditions"].fillna("").str.extract(r"(\d) (?:ve Yukarı )?Yaşlı")[0]
    races["age_group"] = pd.to_numeric(ag, errors="coerce")
    races["prize_log"] = np.log1p(races["prize_1"].fillna(0))
    races["dist_bucket"] = pd.cut(races["distance_m"], DIST_BUCKETS, labels=False)
    run = run.merge(races[["race_id", "date", "track", "dom", "surface", "breed", "distance_m", "dist_bucket",
                           "field_size", "race_class", "class_level", "prize_log", "age_group", "race_no"]],
                    on="race_id", how="left")
    run = run.sort_values(["date", "race_id", "horse_no"]).reset_index(drop=True)
    return races, run


# ---------------------------------------------------------------- par + variant + figür
def _fit_par(train: pd.DataFrame) -> dict:
    """train: yurt içi kazananlar (track, surface, breed, distance_m, t). Grup başına log-log regresyon."""
    models = {}
    for (surf, breed), g in train.groupby(["surface", "breed"]):
        if len(g) < 30:
            continue
        tracks = sorted(g.track.unique())
        X = np.column_stack([(g.track.values == t).astype(float) for t in tracks] + [np.log(g.distance_m.values)])
        y = np.log(g.t.values)
        coef, *_ = np.linalg.lstsq(X, y, rcond=None)
        resid = y - X @ coef
        cell = pd.DataFrame({"track": g.track.values, "d": g.distance_m.values, "r": resid})
        cs = cell.groupby(["track", "d"]).r.agg(["mean", "count"])
        cs["adj"] = cs["mean"] * cs["count"] / (cs["count"] + 5)
        models[(surf, breed)] = {"tracks": {t: coef[i] for i, t in enumerate(tracks)}, "b": coef[-1],
                                 "cell": cs["adj"].to_dict()}
    return models


def _apply_par(models: dict, df: pd.DataFrame) -> np.ndarray:
    out = np.full(len(df), np.nan)
    for i, (tr, s, br, d) in enumerate(zip(df.track.values, df.surface.values, df.breed.values, df.distance_m.values)):
        m = models.get((s, br))
        if m is None or tr not in m["tracks"] or not d:
            continue
        out[i] = m["tracks"][tr] + m["b"] * np.log(d) + m["cell"].get((tr, d), 0.0)
    return out  # log par


def add_par_and_figures(races: pd.DataFrame, run: pd.DataFrame, min_prior: int = 300) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Her ay için yalnızca önceki aylarla par fit edilir (genişleyen pencere)."""
    win = run[(run.finish_pos == 1) & run.dom & run.finish_time_s.notna()][["race_id"]].merge(
        run[run.finish_pos == 1][["race_id", "finish_time_s"]], on="race_id")
    dr = races[races.dom].merge(win, on="race_id", how="left").rename(columns={"finish_time_s": "t"})
    dr["month"] = dr["date"].dt.to_period("M")
    logpar = pd.Series(np.nan, index=dr.index)
    for m in sorted(dr.month.unique()):
        prior = dr[(dr.month < m) & dr.t.notna()]
        if len(prior) < min_prior:
            continue
        models = _fit_par(prior)
        idx = dr.index[dr.month == m]
        logpar.loc[idx] = _apply_par(models, dr.loc[idx])
    dr["log_par"] = logpar
    dr["par_s"] = np.exp(logpar)
    dr["dev"] = np.log(dr["t"]) - dr["log_par"]
    g = dr.groupby(["date", "track", "surface"]).dev
    n = g.transform("count")
    dr["variant"] = (g.transform("mean") * n / (n + 1.5)).fillna(0.0)
    races = races.merge(dr[["race_id", "log_par", "par_s", "variant"]], on="race_id", how="left")
    run = run.merge(races[["race_id", "log_par", "par_s", "variant"]], on="race_id", how="left")
    ok = run.dom & run.finish_time_s.notna() & run.log_par.notna()
    run["fig"] = np.where(ok, -1000 * (np.log(run.finish_time_s.where(ok, 1.0)) - run.log_par - run.variant), np.nan)
    return races, run


# ---------------------------------------------------------------- yardımcılar
def _last6_stats(s: pd.Series) -> pd.DataFrame:
    def one(x):
        if not isinstance(x, str) or not x:
            return (np.nan, np.nan, np.nan, 0)
        d = [10 if c == "0" else int(c) for c in x if c.isdigit()]
        if not d:
            return (np.nan, np.nan, np.nan, 0)
        return (float(np.mean(d)), sum(v == 1 for v in d) / len(d), float(d[-1]), len(d))
    v = s.map(one)
    return pd.DataFrame(v.tolist(), columns=["l6_mean", "l6_winfrac", "l6_last", "l6_n"], index=s.index)


def _person_rates(run: pd.DataFrame, key: list[str], window: str, prefix: str, k: float = 10.0) -> pd.DataFrame:
    """Kişi (jokey/antrenör/ikili) için [tarih-window, tarih) aralığındaki koşu ve galibiyet, küçültülmüş oran.

    Vektörel: olaylar (kişi kodu, gün) anahtarıyla sıralanır, kümülatif toplam + searchsorted ile pencere toplamı.
    Sonucu henüz belli olmayan (gelecek) koşular için de doğru çalışır.
    """
    W = int(pd.Timedelta(window).days)
    # Eksik anahtar (ör. yabancıda bilinmeyen baba) eskiden olduğu gibi "nan" grubuna düşer; yeni pandas'ta
    # astype(str) string dtype'ta NaN'ı korumuyor ve join hata veriyordu.
    keys = run[key].astype(object).where(run[key].notna(), "nan").astype(str)
    codes = keys.agg("\x1f".join, axis=1) if len(key) > 1 else keys[key[0]]
    code = pd.factorize(codes)[0].astype(np.int64)
    day = (run["date"].values.astype("datetime64[D]").astype(np.int64) + 1_000_000).astype(np.int64)
    valid = (run.status.isna() & ~run.scratched.astype(bool) & run.finish_pos.notna()).values
    ek = code[valid] * 10_000_000 + day[valid]
    order = np.argsort(ek, kind="stable")
    ek = ek[order]
    win = (run.finish_pos.values[valid] == 1).astype(float)[order]
    t3 = (run.finish_pos.values[valid] <= 3).astype(float)[order]
    cw, c3 = np.concatenate([[0.0], np.cumsum(win)]), np.concatenate([[0.0], np.cumsum(t3)])
    q = code * 10_000_000 + day
    hi = np.searchsorted(ek, q, "left")
    lo = np.searchsorted(ek, q - W, "left")
    n = (hi - lo).astype(float)
    wins, top3 = cw[hi] - cw[lo], c3[hi] - c3[lo]
    base = 0.1
    return pd.DataFrame({f"{prefix}_n": n,
                         f"{prefix}_wr": (wins + k * base) / (n + k),
                         f"{prefix}_t3r": (top3 + k * 0.3) / (n + k)}, index=run.index)


def _prev_mean(df: pd.DataFrame, by, col: str) -> tuple[pd.Series, pd.Series]:
    """Grup içinde önceki satırların (NaN hariç) ortalaması ve sayısı (shift(1).expanding().mean() eşdeğeri)."""
    v = df[col]
    nn = v.notna().astype(float)
    g = df.assign(_v=v.fillna(0.0), _n=nn).groupby(by, sort=False)
    cs, cn = g["_v"].cumsum() - v.fillna(0.0), g["_n"].cumsum() - nn
    return (cs / cn.where(cn > 0)), cn


def _grolling(s: pd.Series, by: pd.Series, fn: str, w: int, mp: int) -> pd.Series:
    r = getattr(s.groupby(by.values, sort=False).rolling(w, min_periods=mp), fn)()
    return r.droplevel(0).reindex(s.index)


def _horse_history(run: pd.DataFrame) -> pd.DataFrame:
    """At başına önceki koşulardan özellikler (shift ile: aynı koşu ve sonrası asla görülmez)."""
    h = run[["horse_id", "date", "fig", "finish_pos", "field_size", "distance_m", "dist_bucket", "surface",
             "weight_kg", "prize_log", "status", "scratched"]].copy()
    h["ran"] = (~h.scratched).astype(float)
    h["posfrac"] = np.where(h.finish_pos.notna() & (h.field_size > 1), (h.finish_pos - 1) / (h.field_size - 1), np.nan)
    h["win"] = np.where(h.finish_pos.notna(), (h.finish_pos == 1).astype(float), np.nan)
    h["top3"] = np.where(h.finish_pos.notna(), (h.finish_pos <= 3).astype(float), np.nan)
    h = h.sort_values(["horse_id", "date"], kind="stable")
    g = h.groupby("horse_id", sort=False)
    out = pd.DataFrame(index=h.index)
    prev = lambda col: g[col].shift(1)  # noqa: E731
    out["h_n"] = g["ran"].cumsum() - h["ran"]
    # Figür istatistikleri: yalnızca figürü olan koşulardan, tarihi KESİNLİKLE önce olanlar (merge_asof, exact=False)
    f = h[h.fig.notna()][["horse_id", "date", "fig"]]
    gf = f.groupby("horse_id", sort=False)["fig"]
    f["s_nfig"] = gf.cumcount() + 1
    f["s_last"] = f["fig"]
    f["s_mean3"] = _grolling(f.fig, f.horse_id, "mean", 3, 1)
    f["s_max3"] = _grolling(f.fig, f.horse_id, "max", 3, 1)
    f["s_ewm"] = f.groupby("horse_id", sort=False)["fig"].ewm(alpha=0.35).mean().droplevel(0).reindex(f.index)
    f["s_std"] = _grolling(f.fig, f.horse_id, "std", 8, 2)
    f["s_best"] = gf.cummax()
    left = h[["horse_id", "date"]].reset_index().sort_values("date", kind="stable")
    m = pd.merge_asof(left, f.drop(columns="fig").sort_values("date", kind="stable"), on="date", by="horse_id",
                      allow_exact_matches=False).set_index("index")
    out["h_nfig"] = m["s_nfig"].fillna(0)
    for a, b in [("fig_last", "s_last"), ("fig_mean3", "s_mean3"), ("fig_max3", "s_max3"), ("fig_ewm", "s_ewm"),
                 ("fig_std", "s_std"), ("fig_best", "s_best")]:
        out[a] = m[b]
    out["posfrac_mean3"] = _grolling(prev("posfrac"), h.horse_id, "mean", 3, 1)
    out["h_winrate"], _ = _prev_mean(h, "horse_id", "win")
    out["h_top3rate"], _ = _prev_mean(h, "horse_id", "top3")
    out["days_since"] = (h["date"] - prev("date")).dt.days
    out["weight_diff_last"] = h["weight_kg"] - prev("weight_kg")
    out["class_diff_last"] = h["prize_log"] - prev("prize_log")
    out["dist_diff_last"] = h["distance_m"] - prev("distance_m")
    # zemin ve mesafe uyumu: aynı (at, zemin) / (at, mesafe kovası) içindeki önceki figür ortalaması
    for col, name in [("surface", "fig_surface"), ("dist_bucket", "fig_distb")]:
        out[name], out[name + "_n"] = _prev_mean(h, ["horse_id", col], "fig")
    return out.reindex(run.index)


def build_features(races: pd.DataFrame, run: pd.DataFrame) -> pd.DataFrame:
    """Koşu öncesi bilinebilecek özelliklerle at satırı tablosu (hedefler: fig, win, finish_pos)."""
    X = run.copy()
    X = X.join(_horse_history(run))
    X = X.join(_last6_stats(run["last6"]))
    X = X.join(_person_rates(run, ["jockey"], "365D", "jk"))
    X = X.join(_person_rates(run, ["trainer"], "365D", "tr"))
    X = X.join(_person_rates(run, ["jockey", "track"], "730D", "jkt"))
    X = X.join(_person_rates(run, ["jockey", "horse_id"], "1460D", "jkh", k=3.0))
    X = X.join(_person_rates(run, ["sire", "surface"], "1460D", "sire_s", k=20.0))
    X["sex_code"] = X["sex"].map({"e": 0, "d": 1, "k": 1, "a": 2, "g": 2}).astype(float)
    X["breed_code"] = (X["breed"] == "ARAP").astype(float)
    X["surface_code"] = X["surface"].map({"Kum": 0, "Çim": 1, "Sentetik": 2, "Tapeta": 2, "Polytrack": 2}).astype(float)
    X["equip_n"] = X["equipment"].fillna("").str.len() / 2
    X["blinkers"] = X["equipment"].fillna("").str.contains("KG").astype(float)
    # Alan içi göreli değerler (koşan atlar arasında)
    act = ~X.scratched
    for col in ["fig_ewm", "fig_max3", "fig_last", "jk_wr", "tr_wr", "weight_kg", "hp", "l6_mean", "posfrac_mean3"]:
        grp = X[act].groupby("race_id")[col]
        X.loc[act, col + "_rel"] = X.loc[act, col] - grp.transform("mean")
        X.loc[act, col + "_rank"] = grp.rank(ascending=col in ("weight_kg", "l6_mean", "posfrac_mean3"), pct=True)
    X["won"] = (X.finish_pos == 1).astype(float)
    return X


FEATURES = [
    "distance_m", "surface_code", "breed_code", "class_level", "prize_log", "age_group", "field_size",
    "age", "sex_code", "weight_kg", "draw", "hp", "kgs", "s20", "equip_n", "blinkers",
    "l6_mean", "l6_winfrac", "l6_last", "l6_n",
    "h_n", "h_nfig", "fig_last", "fig_mean3", "fig_max3", "fig_ewm", "fig_std", "fig_best", "posfrac_mean3",
    "h_winrate", "h_top3rate", "days_since", "weight_diff_last", "class_diff_last", "dist_diff_last",
    "fig_surface", "fig_surface_n", "fig_distb", "fig_distb_n",
    "jk_n", "jk_wr", "jk_t3r", "tr_n", "tr_wr", "tr_t3r", "jkt_wr", "jkh_n", "jkh_wr", "sire_s_wr",
    "fig_ewm_rel", "fig_ewm_rank", "fig_max3_rel", "fig_max3_rank", "fig_last_rel", "jk_wr_rel", "jk_wr_rank",
    "tr_wr_rel", "weight_kg_rel", "weight_kg_rank", "hp_rel", "hp_rank", "l6_mean_rel", "l6_mean_rank",
    "posfrac_mean3_rel", "posfrac_mean3_rank",
]
# Yabancı model: figür yok (derece yok)
FEATURES_FOREIGN = [f for f in FEATURES if not f.startswith("fig") and "fig" not in f]


def build_all(data_dir: Path = DATA, min_prior: int = 300, extra=None) -> tuple[pd.DataFrame, pd.DataFrame]:
    races, run = load(data_dir, extra)
    races, run = add_par_and_figures(races, run, min_prior=min_prior)
    X = build_features(races, run)
    return races, X


if __name__ == "__main__":
    import sys
    races, X = build_all(min_prior=int(sys.argv[1]) if len(sys.argv) > 1 else 300)
    X.to_parquet(DATA / "features.parquet", index=False)
    print(X.shape, "figürlü satır:", X.fig.notna().sum())
