# Kıyas 4 — LLM tahmini

Aynı 797 koşu, koşu öncesi bilgi (sonuç ve oran yok).

|                                    |     koşu |   log loss |   Brier |   top-1 isabet |   kazanan ilk 3'te |
|:-----------------------------------|---------:|-----------:|--------:|---------------:|-------------------:|
| Model (simülasyon)                 | 797.0000 |     1.8838 |  0.8077 |         0.3149 |             0.6612 |
| LGBM sınıflandırıcı                | 797.0000 |     1.8964 |  0.8108 |         0.3087 |             0.6449 |
| LLM (google/gemini-2.5-flash-lite) | 797.0000 |     2.1164 |  0.8617 |         0.2133 |             0.5144 |
| Naif                               | 797.0000 |     6.8669 |  1.4977 |         0.2083 |             0.4467 |
| Rastgele                           | 797.0000 |     2.2179 |  0.8852 |         0.1343 |             0.3965 |
| Piyasa (kıyas)                     | 794.0000 |     1.8263 |  0.7883 |         0.3476 |             0.6864 |

Tutarlılık: iki sorgu arasındaki yüzde korelasyonu 0.874, aynı favori oranı 63.2%.

## AI tahmini iyileştiriyor mu? (model + LLM harmanı)

Ağırlık koşuların ilk yarısında seçildi, ikinci yarıda (görülmemiş) sınandı.

```
{
 "seçilen w (LLM ağırlığı)": 0.1,
 "test koşusu": 381,
 "model log loss": 1.8505747899041138,
 "harman log loss": 1.8590397286905647,
 "iyileşme": -0.008464938786450672,
 "%95 aralık": [
  -0.01439142645346294,
  -0.002741174124461797
 ],
 "model top-1": 0.33858267716535434,
 "harman top-1": 0.32808398950131235,
 "karar": "AI eklenmesin (belirgin katkı yok)"
}
```

Not: LLM'in eğitim verisinde bu koşuların sonuçlarını görmüş olma ihtimali düşük ama sıfır değil.