"""Model dosyaları (models/): LightGBM metin dosyaları + meta.json. Pickle yok (sürüm bağımsız, git'te okunur).

models/domestic/{mu,sig,clf}.txt + meta.json   ·   models/foreign/clf.txt + meta.json
"""
from __future__ import annotations

import json
from dataclasses import asdict, fields
from pathlib import Path

import lightgbm as lgb

from horse.model.train import DomesticModel, ForeignModel

MODELS = Path(__file__).resolve().parents[3] / "models"


def save_domestic(m: DomesticModel, meta: dict, root: Path = MODELS) -> Path:
    d = root / "domestic"
    d.mkdir(parents=True, exist_ok=True)
    for name in ("mu", "sig", "clf"):
        getattr(m, name).save_model(str(d / f"{name}.txt"))
    params = {f.name: getattr(m, f.name) for f in fields(m) if f.name not in ("mu", "sig", "clf")}
    (d / "meta.json").write_text(json.dumps({**meta, "params": params}, ensure_ascii=False, indent=1, default=float),
                                 encoding="utf-8")
    return d


def load_domestic(root: Path = MODELS) -> tuple[DomesticModel, dict] | None:
    d = root / "domestic"
    if not (d / "meta.json").exists():
        return None
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    b = {n: lgb.Booster(model_file=str(d / f"{n}.txt")) for n in ("mu", "sig", "clf")}
    return DomesticModel(**b, **meta["params"]), meta


def save_foreign(m: ForeignModel, meta: dict, root: Path = MODELS) -> Path:
    d = root / "foreign"
    d.mkdir(parents=True, exist_ok=True)
    m.clf.save_model(str(d / "clf.txt"))
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
    return d


def load_foreign(root: Path = MODELS) -> tuple[ForeignModel, dict] | None:
    d = root / "foreign"
    if not (d / "meta.json").exists():
        return None
    return ForeignModel(lgb.Booster(model_file=str(d / "clf.txt"))), json.loads((d / "meta.json").read_text(encoding="utf-8"))
