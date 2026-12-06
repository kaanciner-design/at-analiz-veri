"""Faktör açıklamaları (SPEC §6.3): μ modelinin SHAP katkıları (LightGBM pred_contrib) faktör gruplarına toplanır.

Birim: figür puanı (≈ derecenin binde biri). Pozitif = atı öne taşıyan etki.
Uygulamada "Neden?" kartı: en büyük 3 olumlu + 2 olumsuz faktör, kısa Türkçe etiketle.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from horse.features.build import FEATURES

GROUPS = {
    "Geçmiş hız figürleri": ["h_nfig", "fig_last", "fig_mean3", "fig_max3", "fig_ewm", "fig_std", "fig_best",
                             "fig_ewm_rel", "fig_ewm_rank", "fig_max3_rel", "fig_max3_rank", "fig_last_rel"],
    "Son yarışlardaki dereceleri": ["l6_mean", "l6_winfrac", "l6_last", "l6_n", "l6_mean_rel", "l6_mean_rank",
                                    "posfrac_mean3", "posfrac_mean3_rel", "posfrac_mean3_rank", "h_winrate", "h_top3rate", "h_n"],
    "Jokey": ["jk_n", "jk_wr", "jk_t3r", "jkt_wr", "jk_wr_rel", "jk_wr_rank"],
    "Jokey–at uyumu": ["jkh_n", "jkh_wr"],
    "Antrenör": ["tr_n", "tr_wr", "tr_t3r", "tr_wr_rel"],
    "Taşıdığı kilo": ["weight_kg", "weight_kg_rel", "weight_kg_rank", "weight_diff_last"],
    "Handikap puanı / KGS / S20": ["hp", "hp_rel", "hp_rank", "kgs", "s20"],
    "Start kutusu": ["draw"],
    "Zemin ve mesafe uyumu": ["fig_surface", "fig_surface_n", "fig_distb", "fig_distb_n", "dist_diff_last"],
    "Dinlenme süresi": ["days_since"],
    "Sınıf değişimi": ["class_diff_last"],
    "Pedigri (baba, zemin)": ["sire_s_wr"],
    "Yaş / cinsiyet / takı": ["age", "sex_code", "equip_n", "blinkers"],
    "Koşu koşulları": ["distance_m", "surface_code", "breed_code", "class_level", "prize_log", "age_group", "field_size"],
}
_missing = set(FEATURES) - {f for v in GROUPS.values() for f in v}
assert not _missing, f"grupsuz özellik: {_missing}"


def contributions(booster, X: pd.DataFrame, features: list[str] = FEATURES) -> pd.DataFrame:
    """Satır × faktör grubu katkı tablosu (+ 'taban' = modelin ortalama beklentisi)."""
    c = booster.predict(X[features], pred_contrib=True)
    df = pd.DataFrame(c[:, :-1], columns=features, index=X.index)
    out = pd.DataFrame({g: df[[f for f in fs if f in df]].sum(axis=1) for g, fs in GROUPS.items()})
    out["taban"] = c[:, -1]
    return out


def relative_to_field(contrib: pd.DataFrame, race_id: pd.Series) -> pd.DataFrame:
    """Koşu içindeki rakiplere göre (alan ortalaması çıkarılmış) katkı: sıralamayı belirleyen fark budur."""
    g = contrib.drop(columns="taban")
    return g - g.groupby(race_id.values).transform("mean")


def top_factors(rel_row: pd.Series, n_pos: int = 3, n_neg: int = 2, min_abs: float = 2.0) -> dict:
    s = rel_row.sort_values()
    pos = [(k, round(float(v), 1)) for k, v in s[::-1].items() if v > min_abs][:n_pos]
    neg = [(k, round(float(v), 1)) for k, v in s.items() if v < -min_abs][:n_neg]
    return {"olumlu": pos, "olumsuz": neg}
