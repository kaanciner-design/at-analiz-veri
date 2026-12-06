"""Fixture'ların beklenen çıktısını üretir (ayrıştırıcıyı bilerek değiştirdikten sonra, farkı inceleyip çalıştır)."""
import json, sys
from dataclasses import asdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from horse.parse.results import parse_results
from horse.parse.program import parse_program
FX = Path(__file__).parent / "fixtures"
for pdf in sorted(FX.glob("*.pdf")):
    fn = parse_results if "Sonuclari" in pdf.name else parse_program
    pdf.with_suffix(".expected.json").write_text(json.dumps([asdict(r) for r in fn(pdf)], ensure_ascii=False, indent=1), encoding="utf-8")
    print("yazıldı", pdf.name)
