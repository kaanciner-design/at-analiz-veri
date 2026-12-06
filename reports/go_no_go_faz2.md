# Faz 2 — GO / NO-GO Raporu (yurt içi)

Tarih: 2026-12-06 · Ayrıntılar: `backtest_domestic.md`, `backtest_llm.md`, `veri_kalitesi.md`

**Yöntem:** 2023-01 → 2026-12, 25.144 yurt içi koşu. Walk-forward: her ay model yalnızca o aydan önceki veriyle
yeniden eğitildi, o ay tahmin edildi. Sızıntı testi (bir günden sonraki veri silinince özellikler değişmiyor) geçti.
Ana model = hız puanı simülasyonu + LightGBM sınıflandırıcı harmanı (ağırlık her ay doğrulama verisinde seçildi).

| | Top-1 (favori kazandı) | Kazanan ilk 3'te | Log loss ↓ | Brier ↓ |
|---|---|---|---|---|
| **Model** | **%31,8** | **%66,7** | **1,842** | **0,794** |
| Yalnız simülasyon (hız puanı) | %30,6 | %63,2 | 1,919 | 0,809 |
| Yalnız sınıflandırıcı | %31,5 | %66,3 | 1,850 | 0,797 |
| Naif (en yüksek HP / son 6) | %21,5 | %47,2 | — | — |
| Rastgele | %15,6 | %42,7 | 2,202 | 0,884 |
| Piyasa (kapanış ganyanı, yalnız kıyas) | %34,4 | %69,1 | 1,797 | 0,779 |
| LLM (gemini-2.5-flash-lite, 797 koşu) | %21,3 | %51,4 | 2,116 | 0,862 |

## SPEC §6.6 soruları

**1. Model naif kuralları belirgin şekilde geçiyor mu?** Evet. Top-1 %31,8'e karşı %21,5 (+10,3 puan, ~1,5 kat),
kazanan ilk 3'te %66,7'ye karşı %47,2. Rastgelenin 2 katı. 2023, 2024, 2025, 2026'nın her birinde ayrı ayrı geçiyor
(yıllık top-1: %30,8 · %32,9 · %31,9 · %31,4).

**2. Top-1 piyasa favorisine göre nerede?** 2,6 puan altında (%31,8'e karşı %34,4). Beklenen durum: piyasa koşu anındaki
tüm bilgiyi (idman, pist, ahır haberleri) içeriyor, model yalnızca koşu öncesi PDF verisini kullanıyor.
Log loss farkı 0,045.

**3. Model B (oranlı) piyasayı geçiyor mu?** Uygulanamaz. Faz 0'da koşu öncesi oran/AGF için izinli kaynak bulunmadı (Model A).

**4. Model kalibre mi?** Evet. Model %10–15 dediğinde gerçekleşen %12,2; %20–30 dediğinde %25,0; %30–40 dediğinde %36,1.
En üst dilimlerde (%40 üstü, atların %1,5'i) model hafif temkinli: %44 dediği atlar %49 kazanıyor.

**5. Derece tahmini:** p10–p90 aralığı gerçek dereceyi **%80,1** oranında kapsıyor (hedef %80, kazananlarda %78).
Ortanca tahminin ortalama mutlak hatası: kazananlarda **2,2 sn**, tüm atlarda 2,6 sn.

**6. Netleşen Koşular:** `T_net = 0,28` (favorinin kazanma olasılığı ≥ %28). Eşik 2023-01 → 2024-12'de seçildi,
modelin görmediği 2024-12 → 2026-12'de sınandı: günde ortalama **8,8 netleşen koşu, isabet %40,6** (hedef ≥ %40 ✓).
Açık koşu (`T_acik = 0,226`): günde ~4,4 koşu, favori isabeti %19,4. Uyarı doğru çalışıyor.

**Ek — AI tahmini iyileştiriyor mu? (Kıyas 4b)** Hayır. Model + LLM harmanı görülmemiş koşularda log loss'u
kötüleştirdi (−0,008; %95 aralık [−0,014, −0,003]). Önceden konan kurala göre **AI günlük akışa girmiyor.**
Test maliyeti ≈ 0,15 $.

## Bilinen sınırlar (süslemeden)

- Piyasanın altındayız; uygulama "piyasayı yener" iddiasında bulunmamalı (bulunmayacak: kazanç vaadi yasak).
- Netleşen koşuların ~%59'unda favori kazanmıyor. Uygulama metinleri bunu açıkça göstermeli ("%41 isabet").
- Handikap koşularında HP PDF'te basılmıyor (yurt içi satırların %75'inde HP yok). Model kilo ve son 6 ile telafi ediyor.
- Pist durumu (ıslak/yumuşak) kaynakta yok. Günlük pist farkı yalnızca derece aralığına belirsizlik olarak giriyor.
- 139 yurt içi koşu (%0,4) sayfa geçişindeki okuma karışıklığı nedeniyle eğitim dışı.
- **Yabancı koşular bu raporda yok:** indirme sürüyor (2024-12 →). Yabancı model (derecesiz, sınıflandırıcı + Plackett-Luce)
  indirme bitince ayrıca test edilip bu rapora eklenecek.

## Öneri

Yurt içi için **GO.** Model istikrarlı, kalibre ve SPEC'teki tüm kabul ölçütlerini karşılıyor.
Karar Kaan'ın.

## Ek (2026-12-06, Faz 3 düzeltmeleri sonrası yeniden backtest)

Değişiklikler: jokey/antrenör oranlarında o gün geçerli koşusu olmayan satırların 0 yazılması hatası düzeltildi (~%1 satır);
at kimliği program PDF'indeki baba/anneden (sonuç PDF'i uzun anne adlarını kesiyordu, %0,4 satır); ilk 3 olasılığı
harmanlanmış p_win'den Plackett-Luce ile. Aynı dönem, aynı yöntem:

| | Önce | Sonra |
|---|---|---|
| Top-1 | %31,78 | %31,86 |
| Kazanan ilk 3'te | %66,68 | %66,66 |
| Log loss | 1,8424 | 1,8431 |
| p_top3 Brier | 0,1742 | 0,1721 |
| Derece p10-p90 kapsama | %80,1 | %80,1 |
| Netleşen (görülmemiş dönem) | 8,8/gün, %40,6 | 8,8/gün, %40,6 |

Fark gürültü düzeyinde; eşikler (T_net 0,28) aynı kaldı. Eski rapor: `backtest_domestic_v1.md`.
