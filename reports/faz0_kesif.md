# Faz 0 — Keşif Raporu

Tarih: 2026-12-05 · Kaynak: yalnızca `medya-cdn.tjk.org` (≤1 istek/sn, önbellekli, User-Agent `CinerLabsResearch/1.0`)
Ham tarama çıktısı: `reports/faz0_discovery.json` · Betik: `scripts/discover_tracks.py`

## Özet

| # | Soru | Cevap |
|---|---|---|
| 1 | Klasör listeleme açık mı? | **Hayır.** Klasörler 403. CDN'de robots.txt yok (404) |
| 2 | Hipodrom keşfi nasıl? | Bilinen adlarla `HEAD` (gün + hipodrom). Yabancılar `{Hipodrom}{Ülke}` biçiminde, boşluksuz (`LongchampFransa`, `KeenelandABD`, `ShaTinHongKong`). Ek yöntem: koşu ID'leri gün içinde ardışık, her koşu PDF'inin başlığında hipodrom adı yazıyor (yurt içi için doğrulandı) |
| 3 | Arşiv ne kadar geriye gidiyor? | **2021-08-25'ten bugüne** (~5,3 yıl, ~1.930 gün). 2019, 2020 ve 2021 Ağustos ortasına kadar dosya yok (Ağustos 2021 gün gün tarandı: ilk sonuç ve program 25.08.2021 İstanbul) |
| 4 | TR mi EN mi? | **TR.** İki dilde düzen aynı. Uygulama Türkçe, at/jokey adları zaten Türkçe karakterli |
| 5 | Yıllar arası düzen değişiklikleri | **Değişiklik yok.** 2021-08, 2021-10, 2022, 2023, 2024 (3 gün), 2025 (2 gün), 2026 sonuç PDF'leri aynı ayrıştırıcıyla okundu: 10 gün, 83 koşu, 756 at, 0 sorun. Tek kenar durumu: iki haneli koşu numarasında "Koşu" kelimesi alt satıra kayıyor (düzeltildi) |
| 6 | Koşu öncesi oran/AGF kaynağı | **Uygun kaynak yok.** AGF yalnızca `www.tjk.org/AGFv2/...` adresinde (robots ile kapalı). Üçüncü taraf kopyalar (ör. sporx) var ama Kaan onayı olmadan kullanılmaz (§15.3). → **Model A (oransız)** ile yayın. Kapanış ganyanı sadece değerlendirmede |
| 7 | Program ne zaman yayınlanıyor? | **Yarış gününden en az 1 gün önce.** 2026-12-05 11:49'da 6 Aralık İzmir/Adana programları erişilebilir. Dosyalar gün içinde değişiklik oldukça yeniden üretiliyor (PDF oluşturma saati sürekli güncel). Deklareler 1-2 gün önce ~00:00'da. 08:30 sabah çalışması bugün + yarın için yeterli |
| 8 | Pist durumu ve tüm atların derecesi var mı? | **Derece: yurt içinde her atta var** (bitiremeyen "Derecesiz", koşmayan "Koşmaz" yazılı). **Yabancıda derece yok**, yalnız sıra + ganyan + HP. **Pist durumu hiçbir PDF'te yok** (kış günleri dahil) → günlük pist farkı (track variant) o günün koşularından hesaplanacak |

## Rapor türleri ve içerikleri (doğrulandı)

| Rapor | Yol | İçerik |
|---|---|---|
| Program (gün) | `/PDF/GunlukYarisProgrami/{DD.MM.YYYY}-{Hipodrom}-GunlukYarisProgrami-TR.pdf` | Koşu: no, saat, şartlar (tür, yaş, ırk, kilo), mesafe, pist türü, ikramiyeler, E.İ.D (rekor). At: no, (start/kulvar), ad, takılar, jokey, antrenör, sahip, yaş, renk, cinsiyet, kilo, orijin, HP, KGS (koşmadığı gün), son 20 puanı, son 6, eküri |
| Sonuç (gün) | `/PDF/GunlukYarisSonuclari/...-TR.pdf` | Bitiş sırası, at no, ad, takılar, jokey, antrenör, sahip, yaş/renk/cinsiyet, kilo, orijin, **derece**, **ganyan**, fark (boy), Koşmaz/Derecesiz, eküri; koşu sonunda tüm bahis ödemeleri ve **"Son 800" süresi** (tempo bilgisi) |
| Özet sonuç | `/PDFOzetSonuc/GunlukYarisSonuclari/...-TR.pdf` | Ödemeler özeti |
| Deklare | `/PDF/Deklareler/...-TR.pdf` | Kesin katılım, Koşmaz |
| Koşu bazlı | `/Kosu/{Rapor}/{YYYY-MM-DD}-{KosuID}-{Rapor}-TR.pdf` | Tek koşu program/sonuç (yurt içi). ID'ler gün içinde ardışık, hipodromlar karışık |
| Özet program | `/PDFOzet/GunlukYarisProgrami/...-TR.pdf` | (aramada görüldü, Faz 1'de incelenecek) |

PDF düzeni: A4, iki sütun, koordinatlı okuma ile güvenilir. Takılar küçük fontta (5,8 pt) ve bitişik (`KGDBSK`). Satış koşularında ad önünde Times fontunda "t" işareti var (yok sayılıyor).

## Ayrıştırıcı prototipi

`src/horse/parse/results.py`: 2021-2026 arası 10 yurt içi gün (İstanbul, Ankara, Adana, Elazığ, Diyarbakır), **83 koşu / 756 at (2021-2026, 10 gün), 0 sorun**. Kontroller: tüm bitirenlerde derece sırası monoton, ikramiye/mesafe/zemin/rekor dolu, Koşmaz/Derecesiz işaretli, orijin baba/anne ayrımı temiz, fark değerleri (Boy/Boyun/Baş/Burun/At Başı) doğru.

## Hipodromlar

Tarama: 10 tarih (2021-10 → 2025-10) × 10 yurt içi + 105 yabancı aday ad, 1.095 istek, 0 hata.

**Yurt içi (dosya adı):** `İstanbul`, `Ankara`, `İzmir`, `Adana`, `Bursa`, `Kocaeli`, `Elazığ`, `Diyarbakır`, `Antalya` (2026 web aramasında görüldü). `Şanlıurfa` örnek günlerde çıkmadı. Faz 1 backfill'inde tüm günler tam liste ile taranacak.

**Yabancı (bulunanlar):**

| Dosya adı | Görüldüğü tarihler |
|---|---|
| `ShaTinHongKong` | 7 / 10 tarih |
| `LongchampFransa` | 4 |
| `GulfstreamParkABD` | 4 |
| `SantaAnitaParkABD` | 2 |
| `KeenelandABD` | 2 |
| `BelmontParkABD` | 2 |
| `ChantillyFransa` | 1 |
| `SaratogaABD` | 1 |
| `DüsseldorfAlmanya` | 1 (dikkat: `ü` ile) |
| `RiyadSuudiArabistan` | 1 |

Aday listede olmayan yabancı hipodromlar bulunamaz (klasör listeleme kapalı). Faz 1'de liste genişletilecek (İngiltere/İrlanda/G. Afrika/BAE adları hiç çıkmadı, ya yayınlanmıyor ya ad biçimi farklı). Yabancı koşularda zaten at bazında derece yok. **Öneri: ilk sürümde yabancı = Sha Tin + Fransa + ABD**, "Düşük veri" rozetiyle.

## Backfill tahmini (Faz 1, Mac'te)

~1.930 gün × (≈20 varlık sorgusu + ≈6 indirme) ≈ 50.000 istek → 1 istek/sn ile **~14 saat**. Kaldığı yerden devam eder, önbellek sayesinde tekrar indirmez. Disk: PDF başına ~0,3 MB → ~3-4 GB önbellek (git'e girmez).

## Modele etkileri

- **Derece modeli yurt içinde uygulanabilir:** her atın derecesi var. Pist durumu yok → günlük pist farkı + "Son 800" ile ortak şok tahmini.
- **Yabancı koşular sıra tabanlı:** derece olmadığı için yabancıda figür yerine sıra/fark tabanlı rating (ör. Plackett-Luce) kullanılır. "Düşük veri" rozeti kalır.
- **Model B ertelendi:** uygun koşu öncesi oran kaynağı yok.

## Kaan'ın onayı gereken konular

1. Model A (oransız) ile devam (öneri: evet).
2. Üçüncü taraf AGF kaynağı **kullanılmayacak** (öneri: kullanılmasın, hem şartlar hem uygulamada oran gösterme kuralımız açısından).

## Ek (2026-12-05, Kaan'ın nesine ekran görüntüsü sonrası)

İlk taramada ülke adları yanlış tahmin edilmişti (İngiltere/GüneyAfrika). TJK adları: **`Birleşik Krallık`**, **`Guney Afrika`** (ü yok), `Avustralya`. 05.12.2026 programındaki 11 yabancı hipodromun **tamamı** CDN'de bulundu: ToowoombaAvustralya, ChantillyFransa, KenilworthGuneyAfrika, NewcastleBirleşikKrallık, BelmontParkABD, GulfstreamParkABD, FairGroundsABD, OaklawnParkABD, TurfwayParkABD, CharlesTownABD. `Karma` = yurt içi koşulardan derlenmiş program, atlanacak.

Yabancı program PDF'lerinde resmi rating, atın kendi ülkesindeki son 6 yarışı, KGS, kulvar, kilo, jokey, antrenör var → yabancı model beklenenden güçlü kurulabilir.

**Karar (Kaan):** tüm yabancı koşular kapsamda; "ilk sürümde Sha Tin + Fransa + ABD" önerisi geri çekildi.
