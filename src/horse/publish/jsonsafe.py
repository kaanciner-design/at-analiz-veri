"""Geçerli JSON: NaN/inf → null (Python json.dumps varsayılanı NaN yazar; uygulama tarafı bunu ayrıştıramaz)."""
from __future__ import annotations

import json
import math


def clean(o):
    if isinstance(o, float):
        return None if math.isnan(o) or math.isinf(o) else o
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if hasattr(o, "item") and not isinstance(o, (str, bytes)):  # numpy skaler
        try:
            return clean(o.item())
        except Exception:
            return o
    return o


def dumps(o, **kw) -> str:
    kw.setdefault("ensure_ascii", False)
    return json.dumps(clean(o), allow_nan=False, **kw)
