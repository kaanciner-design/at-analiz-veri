# horse-pipeline (at_analiz veri hattı)

Spesifikasyon: `SPEC.md`. Faz raporları: `reports/`.

## Kurulum
```
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

## Komutlar
| İş | Komut |
|---|---|
| Arşiv indirme (kaldığı yerden devam) | `caffeinate -i .venv/bin/python -I scripts/backfill.py` |
| İlerleme | `tail -f reports/backfill.log` |
| Veri seti (parquet) | `PYTHONPATH=src .venv/bin/python -m horse.dataset.store 6` |
| Kalite raporu | `PYTHONPATH=src .venv/bin/python -I scripts/quality_report.py` |
| Testler | `.venv/bin/python -m pytest -q tests` |
| Tek PDF ayrıştır | `.venv/bin/python -I src/horse/parse/results.py <pdf>` |

Kurallar: yalnızca `medya-cdn.tjk.org`, ≤1 istek/sn, `www.tjk.org`'a istek yok. Ham PDF'ler `cache/` altında, git'e girmez.
