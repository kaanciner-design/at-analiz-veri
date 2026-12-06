"""Kıyas 4 — LLM tahmini (SPEC §6.4).

Backtest döneminden rastgele N koşu seçilir (sabit tohum). Her koşunun YALNIZCA koşu öncesi bilgisi
(program + geçmiş özeti, sonuç ve oran YOK) LLM'e verilir, her at için kazanma yüzdesi istenir (JSON, toplam 100).
Her koşu 2 kez sorulur → tutarlılık. Sonuç backtest tablosuyla aynı ölçütlerle raporlanır.

Maliyet tahmini (çalıştırmadan):  PYTHONPATH=src .venv/bin/python -m horse.evaluate.llm_compare --estimate
Çalıştırma (Kaan onayından sonra): OPENROUTER_API_KEY=… PYTHONPATH=src .venv/bin/python -m horse.evaluate.llm_compare --run
Anahtar yalnızca ortam değişkeninden okunur; koda, loga, rapora yazılmaz.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from horse.evaluate.backtest import REPORTS, metrics
from horse.features.build import DATA

MODEL = "google/gemini-2.5-flash-lite"
PRICE_IN, PRICE_OUT = 0.10, 0.40  # $/1M token (OpenRouter liste fiyatı, 2026-12)
OUT = DATA / "llm_compare.parquet"

SYSTEM = ("Sen at yarışı analistisin. Verilen koşu öncesi bilgilere göre her atın birinci gelme olasılığını "
          "yüzde olarak tahmin et. Yalnızca JSON döndür: {\"<at no>\": yüzde, ...}. Toplam 100 olmalı.")


def _fmt(v, nd=0):
    return "-" if pd.isna(v) else (f"{v:.{nd}f}" if isinstance(v, (float, np.floating)) else str(v))


def race_prompt(g: pd.DataFrame) -> str:
    r = g.iloc[0]
    head = (f"Hipodrom: {r.track}, {r.distance_m} m {r.surface}, {r.breed}, sınıf: {r.race_class}, "
            f"{int(r.field_size)} at.\n"
            "Sütunlar: no | at | yaş | kilo | jokey (son 1 yıl galibiyet %) | antrenör (%) | start | HP | son 6 yarış "
            "(soldan eskiden yeniye, 0=10+) | koşu sayısı | galibiyet % | son hız puanı | en iyi hız puanı | gün arası\n")
    rows = []
    for _, x in g.sort_values("horse_no").iterrows():
        rows.append(" | ".join([
            str(x.horse_no), x.horse_name, _fmt(x.age), _fmt(x.weight_kg, 1),
            f"{x.jockey} ({100 * x.jk_wr:.0f})", f"{x.trainer} ({100 * x.tr_wr:.0f})", _fmt(x.draw), _fmt(x.hp),
            _fmt(x.last6), _fmt(x.h_n), _fmt(100 * x.h_winrate if pd.notna(x.h_winrate) else np.nan),
            _fmt(x.fig_last), _fmt(x.fig_best), _fmt(x.days_since)]))
    return head + "\n".join(rows) + "\n(Hız puanı: yüksek = hızlı, pist farkına göre düzeltilmiş.)"


def sample_races(P: pd.DataFrame, n: int, seed: int = 20261205) -> list[str]:
    ids = sorted(P.race_id.unique())
    rng = np.random.default_rng(seed)
    return list(rng.choice(ids, size=min(n, len(ids)), replace=False))


def estimate(P: pd.DataFrame, n: int, repeats: int = 2) -> dict:
    ids = sample_races(P, n)
    chars = [len(SYSTEM) + len(race_prompt(P[P.race_id == i])) for i in ids]
    tin = sum(chars) / 3.2 * repeats          # Türkçe ≈ 3.2 karakter/token
    tout = len(ids) * 120 * repeats
    return {"koşu": len(ids), "tekrar": repeats, "istek": len(ids) * repeats, "girdi token ≈": int(tin),
            "çıktı token ≈": int(tout), "maliyet $ ≈": round(tin / 1e6 * PRICE_IN + tout / 1e6 * PRICE_OUT, 3), "model": MODEL}


def _ask(prompt: str, key: str) -> dict:
    import httpx
    body = {"model": MODEL, "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
            "temperature": 0.7, "response_format": {"type": "json_object"}, "reasoning": {"enabled": False}}
    for attempt in range(5):
        try:
            r = httpx.post("https://openrouter.ai/api/v1/chat/completions", json=body, timeout=60,
                           headers={"Authorization": f"Bearer {key}"})
            if r.status_code == 200:
                txt = r.json()["choices"][0]["message"]["content"]
                return {str(k): float(v) for k, v in json.loads(txt.strip().strip("`").removeprefix("json")).items()}
        except (httpx.HTTPError, ValueError, KeyError):
            pass
        time.sleep(2 ** attempt)
    return {}


def _key() -> str:
    """Önce ortam değişkeni, yoksa pipeline/.env (git dışı). Değer hiçbir yere yazdırılmaz."""
    if os.environ.get("OPENROUTER_API_KEY"):
        return os.environ["OPENROUTER_API_KEY"]
    env = Path(__file__).resolve().parents[3] / ".env"
    for line in env.read_text(encoding="utf-8").splitlines() if env.exists() else []:
        if line.startswith("OPENROUTER_API_KEY="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("OPENROUTER_API_KEY yok (.env veya ortam değişkeni)")


def run(P: pd.DataFrame, n: int, repeats: int = 2) -> pd.DataFrame:
    key = _key()
    done = pd.read_parquet(OUT) if OUT.exists() else pd.DataFrame(columns=["race_id", "rep", "horse_no", "pct"])
    have = set(zip(done.race_id, done.rep))
    rows = [done]
    for i in sample_races(P, n):
        g = P[P.race_id == i]
        prompt = race_prompt(g)
        for rep in range(repeats):
            if (i, rep) in have:
                continue
            ans = _ask(prompt, key)
            rows.append(pd.DataFrame({"race_id": i, "rep": rep, "horse_no": g.horse_no.values,
                                      "pct": [ans.get(str(h), np.nan) for h in g.horse_no]}))
            pd.concat(rows, ignore_index=True).to_parquet(OUT, index=False)
    return pd.concat(rows, ignore_index=True)


def _blend(D: pd.DataFrame, w: float) -> pd.Series:
    """Log-doğrusal harman: p ∝ p_model^(1-w) · p_llm^w (koşu içinde normalize)."""
    a = np.log(D.p_sim.clip(1e-4)) * (1 - w) + np.log(D.p_llm.clip(1e-4)) * w
    e = np.exp(a - a.groupby(D.race_id).transform("max"))
    return e / e.groupby(D.race_id).transform("sum")


def _race_ll(D: pd.DataFrame, p: pd.Series) -> pd.Series:
    return -np.log(p[D.won == 1].clip(1e-6)).groupby(D.race_id[D.won == 1]).sum()


def blend_test(D: pd.DataFrame, seed: int = 0) -> dict:
    """AI tahmini ETKİLER mi? Ağırlık w koşuların ilk yarısında (tarihe göre) seçilir, ikinci yarıda sınanır.
    Karar kuralı: görülmemiş yarıda log loss iyileşmesinin %95 bootstrap aralığı tamamen 0'ın üstündeyse AI kullanılır."""
    days = np.sort(D.date.unique()); cut = days[len(days) // 2]
    A, B = D[D.date < cut], D[D.date >= cut]
    grid = np.round(np.arange(0, 1.01, 0.05), 2)
    w = float(min(grid, key=lambda g: _race_ll(A, _blend(A, g)).mean()))
    base, mix = _race_ll(B, _blend(B, 0.0)), _race_ll(B, _blend(B, w))
    diff = (base - mix).values  # pozitif = harman daha iyi
    rng = np.random.default_rng(seed)
    boot = [rng.choice(diff, len(diff)).mean() for _ in range(2000)]
    lo, hi = np.percentile(boot, [2.5, 97.5])
    top1 = lambda p, d: ((p.groupby(d.race_id).rank(ascending=False, method="first") == 1) & (d.won == 1)).sum() / d.race_id.nunique()  # noqa: E731
    return {"seçilen w (LLM ağırlığı)": w, "test koşusu": int(B.race_id.nunique()),
            "model log loss": float(base.mean()), "harman log loss": float(mix.mean()),
            "iyileşme": float(diff.mean()), "%95 aralık": [float(lo), float(hi)],
            "model top-1": float(top1(_blend(B, 0.0), B)), "harman top-1": float(top1(_blend(B, w), B)),
            "karar": "AI tahmine eklensin" if lo > 0 and w > 0 else "AI eklenmesin (belirgin katkı yok)"}


def report(P: pd.DataFrame, L: pd.DataFrame) -> str:
    L = L.astype({"pct": float, "rep": int, "horse_no": int})
    w = L.pivot_table(index=["race_id", "horse_no"], columns="rep", values="pct").reset_index()
    w.columns = ["race_id", "horse_no"] + [f"llm{c}" for c in w.columns[2:]]
    D = P.merge(w, on=["race_id", "horse_no"], how="inner")
    D["p_llm"] = D.filter(like="llm").mean(axis=1) / 100
    # LLM'in boş bıraktığı at: 0 kabul, sonra normalize (metrics içinde)
    D["p_llm"] = D.p_llm.fillna(0) + 1e-4
    cols = [("p_sim", "Model (simülasyon)"), ("p_clf", "LGBM sınıflandırıcı"), ("p_llm", f"LLM ({MODEL})"),
            ("p_naive", "Naif"), ("p_uniform", "Rastgele"), ("p_market", "Piyasa (kıyas)")]
    tab = pd.DataFrame({name: metrics(D, c) for c, name in cols}).T
    cons = D[["llm0", "llm1"]].corr().iloc[0, 1] if {"llm0", "llm1"} <= set(D.columns) else np.nan
    fav_same = np.nan
    if {"llm0", "llm1"} <= set(D.columns):
        f = D.dropna(subset=["llm0", "llm1"]).groupby("race_id").apply(lambda g: g.llm0.idxmax() == g.llm1.idxmax(), include_groups=False)
        fav_same = f.mean()
    return "\n".join(["# Kıyas 4 — LLM tahmini", "", f"Aynı {D.race_id.nunique()} koşu, koşu öncesi bilgi (sonuç ve oran yok).", "",
                      tab.to_markdown(floatfmt=".4f"), "",
                      f"Tutarlılık: iki sorgu arasındaki yüzde korelasyonu {cons:.3f}, aynı favori oranı {fav_same:.1%}.", "",
                      "## AI tahmini iyileştiriyor mu? (model + LLM harmanı)", "",
                      "Ağırlık koşuların ilk yarısında seçildi, ikinci yarıda (görülmemiş) sınandı.", "",
                      "```", json.dumps(blend_test(D), ensure_ascii=False, indent=1), "```", "",
                      "Not: LLM'in eğitim verisinde bu koşuların sonuçlarını görmüş olma ihtimali düşük ama sıfır değil."])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=800)
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--run", action="store_true")
    a = ap.parse_args()
    P = pd.read_parquet(DATA / "backtest_domestic.parquet")
    if a.estimate:
        print(json.dumps(estimate(P, a.n), ensure_ascii=False, indent=1))
    if a.run:
        L = run(P, a.n)
        txt = report(P, L)
        (REPORTS / "backtest_llm.md").write_text(txt, encoding="utf-8")
        print(txt)
