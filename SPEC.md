# At Yarışı Tahmin & Analiz Uygulaması — Proje Spesifikasyonu

> **Bu dosya kimin için?** Antigravity / Claude Code içinde çalışan AI ajanı ve Kaan (Ciner Labs) için tek kaynak.
> **Ajan için kural:** Fazları sırayla uygula. Bir fazın "Kabul kriterleri" sağlanmadan sonrakine geçme. Belirsizlik varsa varsayım yapma, "Açık Sorular" bölümüne ekle ve Kaan'a sor.

- **Sahip:** Kaan Ciner — Ciner Labs (mağaza hesabı: Kaancan Ciner)
- **Durum:** Faz 0 ✓ · Faz 1 sürüyor (arşiv indiriliyor) — 2026-12-05
- **Proje klasörü:** `~/Desktop/Programlar/at_analiz/` (pipeline/ = Repo A, app/ = Repo C)
- **Uygulama adı / bundle id:** TBD (öneri: `com.cinerlabs.<ad>`)
- **Son güncelleme:** 2026-12-05

---

## 1. Ürün Özeti

TJK yurt içi koşuları ve TJK'nın yayınladığı yabancı koşular için her atın **bu jokeyle, bu pistte ve bu zeminde kaç saniyede, kaçıncı bitireceğini** (derece aralığı + sıra dağılımı) ve buradan **kazanma / ilk 3 olasılığını** hesaplayan, bu olasılıkları **gerekçeleriyle** gösteren ve **geçmiş tahminlerin tamamını şeffaf şekilde** yayınlayan bir analiz uygulaması.

- Futbol tahmin uygulamasından **tamamen ayrı** bir uygulama.
- Ana fark: tahminler istatistik modelinden gelir ve ölçülebilir. Yorum metinleri modelin faktörlerinden şablonla üretilir; günlük akışta LLM yok (Kaan kararı, 2026-12-06).
- Platform: Flutter (iOS + Android), arayüz dili Türkçe.

### 1.1 Kesin kurallar (değiştirilemez)

1. **Bahise yönlendirme yok.** TJK/Ekuri/bayi bağlantısı, "kupon oyna" butonu, affiliate yok.
2. **Kupon oluşturucu yok.** Altılı kupon üretmek, maliyet hesaplamak yok. Uygulama koşu bazında olasılık gösterir.
3. **Kazanç vaadi yok.** "Kesin", "banko", "garanti", "kazandırır", "para kazan" gibi ifadeler uygulamada, mağaza metninde ve yorum şablonlarında **yasak**.
4. **Gerçek para akışı yok.** Uygulama içinde ödül, puan karşılığı para vb. yok.
5. **Şeffaflık.** Yayınlanan her tahmin silinmez ve değiştirilmez. Sonuçla birlikte kalıcı olarak gösterilir.
6. **Sadece izin verilen kaynaklar.** `www.tjk.org`, robots.txt ile otomatik erişimi engelliyor, bu yüzden **taranmaz**. Veri `medya-cdn.tjk.org` üzerindeki kamuya açık PDF'lerden alınır (bkz. §4).

---

## 2. Alınmış Kararlar

| Konu | Karar |
|---|---|
| Kapsam | TJK yurt içi + TJK PDF arşivindeki yabancı koşular |
| Maliyet | Sıfır maliyet. Günlük akışta ücretli API yok (AI yorum kaldırıldı, 2026-12-06) |
| Altyapı | **Sadece GitHub**: işleme GitHub Actions'ta, yayınlanan veri JSON olarak GitHub'da |
| Tahmin motoru | **Derece dağılımı + Monte Carlo simülasyonu** (§6.2). Her atın derecesi = pist taban süresi + atın hız figürü + düzeltmeler ± tutarsızlık; koşu 10.000 kez simüle edilir. LightGBM düzeltme katmanı ve kıyas modeli. Koşu öncesi oran (varsa) yalnızca Model B girdisi |
| Yorum | Şablon metin, modelin faktörlerinden (LLM yok) |
| Gelir | Freemium (§10.3): program + analiz katmanı (at/jokey/pist profilleri) herkese açık; model tahmini her hipodromun 1. koşusunda ücretsiz, gerisi premium (RevenueCat). "Günün Netleşen Koşuları" listesi atlar bulanık. **Reklam yok** |
| Push bildirim | **Yok** (Kaan kuralı) |
| Tetikleme | GitHub `schedule` bu hesapta çalışmıyor → **cron-job.org → workflow_dispatch** (futbol/basket ile aynı) |
| AI yorum | **Yok** (Kaan kararı, 2026-12-06). Yorumlar şablon metin. OpenRouter yalnızca Faz 2'deki tek seferlik LLM kıyası için (≈0,08 $) |
| Oran/ganyan | Uygulamada ve Repo B'de **gösterilmez**. "Oran, ganyan, bahis, kupon, iddaa, banko" kelimeleri uygulamada yasak. Piyasa kıyası yalnızca iç raporlarda (Repo A) |
| Tema | Maç Analiz/Pota tarzı (koyu zemin, tek vurgu, premium altın) ama kendi kimliği: **bordo/şarap + fildişi + altın**. Yeşil ve turuncu kullanılmaz (Apple 4.3) |
| Şeffaflık | Tam şeffaf: her günün tahmini + sonucu + isabet istatistikleri herkese açık |
| Yayın yaklaşımı | **MVP yok.** Uygulama tek seferde, tüm özellikleriyle tam sürüm olarak yayınlanır. Veri/model tarafı yine fazlı ilerler ve uygulamadan önce test edilir |

---

## 3. Mimari

```
                    ┌──────────────────────────────────────────┐
                    │  medya-cdn.tjk.org (kamuya açık PDF'ler)  │
                    └───────────────────┬──────────────────────┘
                                        │ HTTPS (en fazla 1 istek/sn)
             ┌──────────────────────────▼───────────────────────────┐
             │  REPO A: at-analiz-veri (ÖZEL / private)               │
             │  • GitHub Actions (cron)                               │
             │  • fetch → parse → dataset → features → predict        │
             │  • results → evaluate → track record                   │
             │  • şablon yorum (faktörlerden)   │
             │  • data/ (parquet), models/ (model dosyaları)          │
             └──────────────────────────┬───────────────────────────┘
                                        │ commit/push (deploy key)
             ┌──────────────────────────▼───────────────────────────┐
             │  REPO B: at-analiz-public (AÇIK) + GitHub Pages     │
             │  • sadece uygulamanın okuduğu JSON dosyaları           │
             │  • premium içerik şifreli (.enc)                       │
             └──────────────────────────┬───────────────────────────┘
                                        │ HTTPS GET (GitHub Pages)
             ┌──────────────────────────▼───────────────────────────┐
             │  Flutter uygulaması (iOS + Android)                   │
             │  • RevenueCat (premium kontrolü)                       │
             │  • premium ise .enc dosyasını uygulama içinde çözer    │
             └──────────────────────────────────────────────────────┘
```

### 3.1 Neden iki repo?

- Ücretsiz planda **GitHub Pages yalnızca açık repolarda** çalışıyor. Kod, ham veri ve model ise açık olmamalı.
- Ücretsiz planda özel repolara **ayda 2.000 dakika** Actions süresi veriliyor (§8.3'te bütçe var).

### 3.2 ⚠️ Bilinen zayıflık: premium koruması

Sadece GitHub kullanıldığında sunucu tarafında kontrol yapılamaz. Premium JSON açık repoda durur. Önlemler:

1. Premium dosyası **AES-256-GCM ile şifrelenir.** Anahtar GitHub Secret'ta durur, uygulamaya `--dart-define` ile gömülür, `flutter build --obfuscate` kullanılır.
2. Bu yöntem çabayı artırır ama **kesin koruma sağlamaz.** Kararlı biri uygulamadan anahtarı çıkarabilir.
3. Anahtar her ay döndürülür, eski dosyalar yeni anahtarla yeniden şifrelenir.
4. **Faz 6 (sonra):** Premium içeriği Cloudflare Workers ücretsiz katmanı üzerinden sun. Worker, RevenueCat aboneliğini doğruladıktan sonra veriyi verir. Sıfır maliyet korunur, koruma gerçek olur.

Not: Geçmiş tahminler (sonucu belli olanlar) zaten herkese açık. Şifrelenen yalnızca **koşusu henüz yapılmamış** premium tahminler.

---

## 4. Veri Kaynakları

### 4.1 Ana kaynak: TJK PDF arşivi

Doğrulanmış örnek adresler (gerçek dosyalar):

```
https://medya-cdn.tjk.org/raporftp/TJKPDF/2024/2024-07-18/PDF/GunlukYarisSonuclari/18.07.2024-Ankara-GunlukYarisSonuclari-EN.pdf
https://medya-cdn.tjk.org/raporftp/TJKPDF/2024/2024-11-14/PDFOzetSonuc/GunlukYarisSonuclari/14.11.2024-İzmir-GunlukYarisSonuclari-EN.pdf
https://medya-cdn.tjk.org/raporftp/TJKPDF/2024/2024-04-28/PDF/GunlukYarisProgrami/28.04.2024-LongchampFransa-GunlukYarisProgrami-TR.pdf
https://medya-cdn.tjk.org/raporftp/TJKPDF/2021/2021-10-24/PDF/Deklareler/24.10.2021-Diyarbakır-Deklareler-TR.pdf
https://medya-cdn.tjk.org/raporftp/TJKPDF/2024/2024-05-17/Kosu/GunlukYarisProgrami/2024-05-17-209790-GunlukYarisProgrami-EN.pdf
https://medya-cdn.tjk.org/resmiprogram/2024\20240510-resmi-program-Bursa.pdf
```

Adres kalıpları:

```
A) Gün + hipodrom bazlı:
   /raporftp/TJKPDF/{YYYY}/{YYYY-MM-DD}/PDF/{RaporTipi}/{DD.MM.YYYY}-{Hipodrom}-{RaporTipi}-{TR|EN}.pdf
B) Özet sonuç (bütün bahis ödemeleri):
   /raporftp/TJKPDF/{YYYY}/{YYYY-MM-DD}/PDFOzetSonuc/GunlukYarisSonuclari/{DD.MM.YYYY}-{Hipodrom}-GunlukYarisSonuclari-{TR|EN}.pdf
C) Koşu bazlı (koşu ID ile):
   /raporftp/TJKPDF/{YYYY}/{YYYY-MM-DD}/Kosu/{RaporTipi}/{YYYY-MM-DD}-{KosuID}-{RaporTipi}-{TR|EN}.pdf
```

| Rapor tipi | İçerik | Kullanım |
|---|---|---|
| `GunlukYarisProgrami` | Koşu öncesi bülten: atlar, jokey, kilo, orijin, HP, son 6, start no | Günlük tahmin girdisi |
| `Deklareler` | Kesinleşen katılım, **"Koşmaz"** bilgisi | Program güncellemesi |
| `GunlukYarisSonuclari` (PDF) | Sıra, derece, **ganyan (kapanış oranı)**, fark (boy), koşu tipi, mesafe, pist, ikramiye | Eğitim verisi + değerlendirme |
| `GunlukYarisSonuclari` (PDFOzetSonuc) | Ganyan, plase, ikili, sıralı ikili, çifte, üçlü, tabela, 3'lü/4'lü/5'li/6'lı ödemeler | Değerlendirme |
| `resmiprogram` | Hipodrom resmi programı | Yedek / kontrol |

**Hipodrom adları:** Türkçe karakterli (`İzmir`, `Diyarbakır`). Yabancılar `{Hipodrom}{Ülke}` şeklinde birleşik yazılıyor (`LongchampFransa`, `ChantillyFransa`). Tam liste Faz 0'da çıkarılacak.

**Dil:** Tek dil seçilip her yerde o kullanılacak. Varsayılan: **TR** (uygulama Türkçe). Ayrıştırıcıyı kolaylaştırıyorsa EN tercih edilebilir, Faz 0'da karar verilecek.

### 4.2 Koşu öncesi oranlar (muhtemeller / AGF) — ⚠️ açık risk

- Arşivde **koşu öncesi** AGF/muhtemel verisinin bulunup bulunmadığı **doğrulanmadı.** Sonuç PDF'lerinde yalnızca kapanış ganyanı var.
- Kapanış ganyanı ancak bahis kapandıktan sonra belli olur. Canlı tahminde kullanılırsa **veri sızıntısı** olur.
- Çözüm iki model (§6.3):
  - **Model A (oransız):** Her zaman çalışır.
  - **Model B (oranlı):** Koşu öncesi oran anlık görüntüsü varsa çalışır.
- Koşu öncesi oran kaynağı Faz 0'da seçilecek. Koşul: robots.txt ve kullanım şartlarına uygun olması. Uygun kaynak yoksa uygulama Model A ile yayınlanır, oran sadece değerlendirmede kullanılır.

### 4.3 Yabancı koşular

- Kaynak aynı: TJK PDF'leri (TJK TV'de yayınlanan yabancı hipodromlar).
- Sınırlama: Yabancı atların geçmişi sadece TJK'nın yayınladığı koşularla sınırlı. Veri yurt içine göre çok daha zayıf.
- Bu yüzden yabancı tahminler **"Düşük veri" rozetiyle** gösterilir. Ayrı model ve ayrı isabet istatistiği tutulur.
- **Kapsam: TJK'nın yayınladığı tüm yabancı koşular** (Kaan, 2026-12-05: "boş geçen gün olmasın"). Örnek gün (05.12.2026): Toowoomba Avustralya, Chantilly Fransa, Kenilworth Guney Afrika, Newcastle Birleşik Krallık, Belmont Park / Gulfstream Park / Fair Grounds / Oaklawn Park / Turfway Park / Charles Town ABD.
- **Dosya adı:** `{Hipodrom}{Ülke}` boşluksuz, TJK'nın Türkçe ülke adıyla: `NewcastleBirleşikKrallık`, `KenilworthGuneyAfrika` (ü yok), `ToowoombaAvustralya`, `CharlesTownABD`. `Karma` = yurt içi koşulardan derlenmiş bahis programı → **atlanır** (çift kayıt).
- **Keşif:** klasör listeleme kapalı olduğu için geniş aday listesi (ABD, Birleşik Krallık, İrlanda, Fransa, Avustralya, Guney Afrika, Hong Kong, BAE, Almanya, Suudi Arabistan… ~250 hipodrom adı) ile `HEAD`. Günlük çalışmada bugün + yarın için tüm liste (~4-5 dk). Backfill'de önce ~60 örnek günde tam liste ile görülen adlar çıkarılır, sonra tüm günler o adlarla taranır.
- **⚠️ Geç saat sonuçları:** TJK yabancı sonuç PDF'ini gece ~02:45-02:57 (TR) arasında bir kez üretiyor, sonra güncellemiyor (04.12.2026 Turfway: 8 koşudan 2'si, Penn National: 6'dan 2'si; origin `last-modified` 02:57, CDN önbelleği değil). → Sonucu alınamayacak koşulara tahmin **yayınlanmaz**: yabancıda post saati > `FOREIGN_LAST_POST` (varsayılan 02:15 TR) olan koşular tahmin dışı. Eşik veri kalite raporunda (Faz 1) gerçek kayıp oranına göre ayarlanır.
- **Yabancı program verisi:** resmi rating (HP sütunu), atın kendi ülkesindeki son 6 yarışı, KGS, kulvar, kilo, jokey, antrenör, orijin. **Sonuçta derece yok** (sıra + ganyan). → Yabancı model: rating + form + kulvar + jokey/antrenör (bizim arşivden) tabanlı sıralama modeli; derece aralığı gösterilmez, sıra dağılımı ve olasılık gösterilir.

### 4.4 Opsiyonel zenginleştirme (sonra)

- The Racing API: İngiltere/İrlanda/Avustralya/ABD, ücretsiz sürümü var (limitleri doğrulanmadı). Yabancı at geçmişini zenginleştirmek için değerlendirilebilir. **Faz 1-5 kapsamı dışında.**

### 4.5 Erişim kuralları (ajan için zorunlu)

- Sadece `medya-cdn.tjk.org`. **`www.tjk.org` taranmaz.**
- En fazla **1 istek/saniye**, hata alınırsa üstel bekleme (1s → 2s → 4s → … en fazla 5 deneme).
- Açıklayıcı `User-Agent` kullanılacak (ör. `CinerLabsResearch/1.0 (+iletişim e-postası)`).
- İndirilen her dosya yerelde önbelleğe alınır. Aynı dosya iki kez indirilmez.
- 404 normal kabul edilir (o gün o hipodromda yarış yok). Hata olarak loglanmaz, sadece sayılır.
- Uygulamada ve mağaza sayfasında **"Veri kaynağı: Türkiye Jokey Kulübü"** ibaresi yer alır.
- Ticari yayından önce TJK'ya veri kullanım izni için yazılı başvuru yapılması önerilir (Kaan'ın görevi, §11).

---

## 5. Veri Modeli

Depolama: `data/` altında Parquet dosyaları (Repo A). Ham PDF'ler **git'e konmaz**. Yerelde önbellekte durur, Actions'ta geçici olarak indirilir.

### 5.1 Tablolar

**`races` (koşular)**
| alan | tip | not |
|---|---|---|
| race_id | str | `{tarih}_{hipodrom}_{kosu_no}` (TJK koşu ID'si bulunursa o da saklanır) |
| date | date | |
| track | str | normalize hipodrom adı |
| country | str | TR veya ülke |
| race_no | int | |
| post_time | time | |
| breed | str | İngiliz / Arap |
| age_group | str | ör. "3 Yaşlı", "4 ve Yukarı" |
| race_type | str | Maiden, Şartlı N, Handikap N, KV, Listed, G1-G3… |
| distance_m | int | |
| surface | str | Çim / Kum / Sentetik |
| prize_1 | float | 1.lik ikramiyesi (TL / € …) |
| currency | str | |
| record_time | str | B.T / E.İ.D |
| field_size | int | koşan at sayısı |

**`runners` (katılımcılar)**
| alan | tip | not |
|---|---|---|
| race_id | str | |
| horse_no | int | |
| horse_id | str | normalize ad + baba + anne hash'i (aynı adlı atları ayırmak için) |
| horse_name | str | |
| age, color, sex | | ör. `3y d e` |
| weight_kg | float | |
| jockey, trainer, owner | str | normalize |
| sire, dam, damsire | str | orijin |
| hp | int? | handikap puanı |
| last6 | str | ham son 6 |
| draw | int? | start no / kulvar |
| scratched | bool | "Koşmaz" |
| finish_pos | int? | sonuç (yoksa null) |
| finish_time_s | float? | derece, saniye cinsinden |
| margin | str? | fark (boy) |
| sp_odds | float? | kapanış ganyanı |

**`payouts`** — race_id, bahis_tipi, kombinasyon, ödeme
**`odds_snapshots`** — race_id, horse_no, zaman, ganyan, agf_yuzde, kaynak (Faz 0'a bağlı)
**`predictions`** — tahmin_id, race_id, horse_no, model_version, p_win, p_top3, rank, olusturma_zamani, free_flag
**`evaluations`** — race_id, model_version, kazanan_rank, top1_hit, top3_hit, log_loss, brier

### 5.2 Normalizasyon kuralları

- Türkçe karakterler korunur, karşılaştırma için ayrıca ASCII + büyük harf anahtar tutulur.
- Jokey/antrenör kısaltmaları (`A.KURŞUN`) tek tipe getirilir.
- Derece `2.22.95` → `142.95` saniye.
- Kilo `55,5` → `55.5`.

---

## 6. Tahmin Motoru

### 6.1 Özellikler (features)

**Kural:** Her özellik **sadece koşu tarihinden önceki** veriden hesaplanır. Sızıntı testi zorunlu (§6.5).

- **At formu:** son N koşu sırası, kazanma/ilk 3 oranı, son koşudan bu yana geçen gün.
- **Hız figürü:** derecenin aynı hipodrom + mesafe + pist ortalamasına göre normalize edilmiş hali, son N figürün ortalaması ve en iyisi.
- **Uygunluk:** atın bu mesafe aralığında ve bu pist tipindeki geçmişi.
- **Sınıf:** koşu tipi/ikramiye seviyesi değişimi (sınıf düştü mü, çıktı mı).
- **Kilo:** kilo, önceki koşuya göre fark, alandaki ortalamaya göre fark.
- **HP:** handikap puanı ve alan içindeki sırası.
- **Jokey / antrenör:** son 90/365 gün kazanma oranı, jokey-antrenör ikilisi, jokey-hipodrom.
- **Orijin:** babanın yavrularının pist ve mesafe eğilimi (az veri varsa küçültülmüş tahmin).
- **Start no:** kulvar etkisi (hipodrom + mesafe bazında).
- **Alan:** at sayısı, rakiplerin ortalama formu.
- **Piyasa (sadece Model B):** koşu öncesi ganyan → normalize edilmiş örtük olasılık, AGF yüzdesi.

### 6.2 Model: derece dağılımı + simülasyon (ana motor)

Soru: "Bu at, bu jokeyle, bu zeminde kaç saniyede, kaçıncı bitirir?"

1. **Pist taban süresi** `base(track, distance, surface, going)`: aynı hipodrom + mesafe + zemin + pist durumundaki derecelerin sağlam ortalaması (medyan/robust regresyon, sınıf düzeltmeli). Pist durumu PDF'te yoksa o günün diğer koşularından "günlük pist farkı" (track variant) tahmin edilir.
2. **Hız figürü:** her geçmiş koşu için `figür = (base − derece) / mesafe_ölçeği`, kilo ve günlük pist farkıyla düzeltilir. Mesafeler arası karşılaştırılabilir olacak şekilde saniye/1000 m cinsinden tutulur.
3. **Atın beklenen figürü:** son koşulara zaman ağırlıklı ortalama + mesafe/zemin uyumu + dinlenme + sınıf değişimi. Az koşulu atlarda orijin (baba/annebaba) ve yaş grubuna doğru küçültülür (hierarchical shrinkage).
4. **Jokey / antrenör / ikili:** karma etkiler modeli (mixed effects): `at etkisi + jokey etkisi + antrenör etkisi + jokey×at ikili etkisi`. İkili etkisi az veride sıfıra çekilir (aşırı güven yok).
5. **Kulvar, kilo, alan:** hipodrom+mesafe bazında kulvar etkisi; kilo farkı; at sayısı.
6. **LightGBM düzeltme katmanı:** 1-5'in artık hatasını (residual) diğer özelliklerle (§6.1) düzeltir. Özellik etkileri aynı zamanda açıklama (faktör) kaynağı.
7. **Tutarsızlık (σ):** her atın figür sapması (az veride popülasyon σ'sına küçültülür) + koşu düzeyi ortak şok (tempo/pist: tüm atları aynı yöne iten bileşen). Böylece mutlak derece aralığı geniş, sıra tahmini tempodan az etkilenir.
8. **Simülasyon:** her koşu 10.000 kez: `derece_i = base + (−figür_i) × ölçek + ortak_şok + ε_i`, sıralanır. Çıktılar: `p_win`, `p_top3`, sıra dağılımı (`pos_dist`), beklenen sıra, derece p10/p50/p90.
9. **Kalibrasyon:** simülasyon olasılıkları isotonic/temperature ile kalibre edilir (walk-forward, test döneminde ayar yok). `sum(p_win)=1`.
10. **Kıyas modelleri (Faz 2):** LightGBM + koşu içi softmax ve `lambdarank`. Simülasyon log loss'ta belirgin kötüyse ana motor değiştirilir, sonuç raporlanır.
- **Açıklama:** her at için en etkili 3-5 faktör (figür bileşenleri + LightGBM `pred_contrib`). Şablon yorumlar bu faktörlerden üretilir.
- **Ayrı modeller:** yurt içi İngiliz, yurt içi Arap, yabancı. Veri yetmezse breed özellik olarak eklenir, model ayrılmaz.

### 6.2.1 Günün Netleşen Koşuları ve Açık Koşu

- **Netleşen koşu:** modelin favorisi belirgin olan koşu. Kural: kalibre `p_win(favori) ≥ T_net`. Sayı sabit değil (gün gün değişir).
- **`T_net` seçimi (Faz 2, sadece eğitim/doğrulama penceresinde, test döneminde değil):** bu gruptaki favorilerin gerçek kazanma oranı ≥ %40 olan **ve** günde ortalama ≥ 2 koşu düşüren en düşük eşik. Bulunamazsa günde ortalama 2 koşu verecek eşik kullanılır ve gerçek isabet raporlanır. Başlangıç değeri 0.35 (yer tutucu). Değer `config` içinde, değişiklikleri rapora yazılır.
- **Açık koşu (sürpriz potansiyeli):** favorinin `p_win` değeri alan büyüklüğüne göre düşük ve ilk 3'ün olasılıkları birbirine yakın (normalize entropi ≥ `T_acik`). Rozet herkese açık. `T_acik` de Faz 2'de seçilir.
- Netleşen koşuların isabeti ayrı tutulur ve Başarı ekranında herkese açık gösterilir.

### 6.3 İki varyant

| | Model A (oransız) | Model B (oranlı) |
|---|---|---|
| Girdi | §6.1'deki her şey, piyasa hariç | A'nın girdileri + koşu öncesi oran |
| Ne zaman | Her zaman, sabah | Oran anlık görüntüsü varsa |
| Eğitim | Tam arşiv | Sadece oran anlık görüntüsü olan koşular (veri biriktikçe) |

Kapanış ganyanı (`sp_odds`) **hiçbir canlı modelin girdisi olamaz.** Sadece değerlendirmede ve "piyasa referansı" olarak kullanılır.

### 6.4 Değerlendirme

- **Zaman bazlı doğrulama (walk-forward):** ör. 2021-2023 eğit → 2024 test, ardından pencere kaydırılır. Rastgele bölme **yasak.**
- **Metrikler:**
  - Log loss ve Brier (koşu bazında)
  - Top-1 isabet: modelin 1. tercihi kazandı mı
  - Top-3 isabet: kazanan, modelin ilk 3'ünde mi
  - **Kıyas 1:** piyasa favorisi (en düşük kapanış ganyanı) top-1 isabeti
  - **Kıyas 2:** piyasa örtük olasılıklarının log loss'u
  - **Kıyas 3:** naif kurallar (rastgele, en iyi son derece, en yüksek HP)
  - **Kıyas 4 — LLM tahmini:** Test döneminden rastgele 300-500 koşu seçilir. Her koşunun koşu öncesi verisi (program bilgisi + atların geçmiş özeti, **sonuç olmadan**) OpenRouter üzerinden bir LLM'e verilir ve her at için kazanma yüzdesi istenir (JSON çıktı, toplam %100). Aynı koşular 2 kez sorulur, tutarlılık ölçülür. LightGBM, piyasa favorisi ve LLM aynı metriklerle tek tabloda karşılaştırılır. Maliyet önceden hesaplanıp Kaan'a bildirilir. Not: LLM'in eğitim verisinde bu koşuların sonucunu görmüş olma ihtimali düşük ama sıfır değil, rapora yazılır.
  - **Kıyas 4b — Harman (Kaan, 2026-12-06: "tahmini etkileyecekse AI kullanalım"):** model ve LLM olasılıkları log-doğrusal harmanlanır, ağırlık koşuların ilk yarısında seçilir, ikinci yarıda sınanır. Görülmemiş yarıda log loss iyileşmesinin %95 bootstrap aralığı 0'ın üstündeyse AI günlük tahmine **girdi olarak** eklenir (yorum için değil). Değilse günlük akışta AI hiç kullanılmaz. 800 koşu ≈ 0,15 $.
  - Kalibrasyon grafiği (tahmin edilen ve gerçekleşen oran)
- Sonuçlar `reports/backtest_{model_version}.md` dosyasına tablo olarak yazılır.

### 6.5 Zorunlu testler

- **Sızıntı testi:** Rastgele seçilen 100 koşu için özelliklerin, koşu tarihinden sonraki veriler silinerek yeniden hesaplanması aynı sonucu vermeli.
- **Olasılık testi:** Her koşuda `sum(p_win) ≈ 1` (±0.001), koşmaz atlar 0.
- **Ayrıştırıcı regresyon testi:** Farklı yıllardan (2021, 2022, 2023, 2024, 2025, 2026) ve yabancı hipodromlardan en az 12 örnek PDF `tests/fixtures/` altında tutulur. Beklenen çıktılar elle doğrulanmış JSON olarak saklanır.

### 6.6 Faz 2 sonunda GO / NO-GO

Kaan'a sunulacak rapor şunları cevaplamalı:
1. Model A naif kuralları belirgin şekilde geçiyor mu? (**Geçemiyorsa NO-GO**: özellikler yeniden ele alınır.)
2. Model A'nın top-1 isabeti piyasa favorisine göre nerede? (Altında kalması beklenir. Fark raporlanır.)
3. Model B (veri varsa) log loss'ta piyasayı geçiyor mu, eşit mi, altında mı?
4. Model kalibre mi? (%20 denen atlar yaklaşık %20 kazanıyor mu?)
5. Derece tahmini: kazananın gerçek derecesi p10-p90 aralığına ne sıklıkla düşüyor (hedef ~%80), ortalama mutlak hata kaç saniye?
6. Netleşen Koşular: seçilen `T_net`, günlük ortalama koşu sayısı ve test dönemindeki gerçek isabet.

Karar Kaan'ındır. Ajan sonuçları süslemeden, olduğu gibi raporlar.

---

## 7. Yorum Katmanı (şablon, LLM yok)

Karar (Kaan, 2026-12-06): günlük akışta yapay zekâ kullanılmaz. Analiz zaten istatistik modelinden gelir; yorum yalnızca modelin faktörlerini Türkçe cümleye döker.

- **Girdi:** koşu bilgisi, olasılıklar, her atın en etkili faktörleri (`model/explain.py`: rakiplere göre katkılar).
- **Çıktı:** koşu başına 1-3 cümle özet + öne çıkan 1-3 at için birer cümle. Faktör adı + yön + büyüklük kademesine göre seçilen hazır cümle kalıpları, birkaç varyantla (tekdüze görünmesin).
  - Örnek: "Son yarışlardaki hız puanları rakiplerinin belirgin şekilde üzerinde." · "Bu mesafede daha önce koşmadı, tahmin belirsizliği yüksek."
- **Belirsizlik:** az geçmişli at, açık koşu, yüksek σ durumlarında belirsizlik cümlesi zorunlu.
- **Yasak kelimeler** (kesin, banko, garanti, kazandırır, kaçmaz, yatırım, para kazan, kupon) şablonlarda bulunmaz; birim testi tüm şablonları tarar.
- **Maliyet:** 0. Sayı/olgu uydurma riski yok.

---

## 8. Günlük Pipeline (GitHub Actions)

### 8.1 İş akışları (saatler Europe/Istanbul. Cron UTC yazılır: TR = UTC+3)

| Workflow | Zaman (TR) | Ne yapar |
|---|---|---|
| `daily_program.yml` | 08:30 | Bugünün ve yarının program + deklare PDF'lerini bulur, ayrıştırır, Model A tahminlerini üretir, şablon yorumları yazar, Repo B'ye yayınlar |
| `odds_snapshot.yml` | Faz 0'a bağlı | Koşu öncesi oranları kaydeder, Model B tahminlerini günceller. Kaynak yoksa devre dışı |
| (`daily_program.yml`, ek tetikler) | 12:00 ve 16:00 | Yalnız bugünün programını yeniden indirir. Koşmaz kümesi değişen koşu yeniden hesaplanır, **sürüm notu düşülür**. Başlama saati geçmiş koşunun tahmini asla değişmez; o ana kadar yayınlanmamış koşu sonradan eklenmez (`daily.merge_predictions`, `tests/test_publish.py`) |
| `daily_results.yml` | 03:30 (ertesi gün; yabancı sonuç PDF'leri ~02:50'de oluşuyor) | Sonuç + özet sonuç PDF'lerini indirir, veri setine ekler, tahminleri değerlendirir, başarı geçmişini günceller, Repo B'ye yayınlar |
| `weekly_retrain.yml` | Pazartesi 04:00 | Modeli yeniden eğitir. Yeni model, eskisinden kötü değilse (son 8 hafta log loss) devreye alınır, değilse eski model kalır |
| `key_rotation.yml` | Ayın 1'i | Premium şifreleme anahtarını döndürür (uygulama tarafı da güncellenmeli, bkz. §9.4) |

### 8.2 GitHub Actions notları

- Cron saatleri garanti değildir, **dakikalarca gecikebilir.** Koşu saatine kritik bağlı iş olmamalı.
- Paylaşılan durum için tek kaynak Repo A `data/` klasörü. Workflow'lar `concurrency` grubu ile aynı anda çalışmaz.
- Her workflow sonunda `reports/run_log.jsonl` dosyasına satır eklenir (süre, indirilen dosya sayısı, ayrıştırılan koşu sayısı, hatalar).
- Hata durumunda workflow kırmızı biter. GitHub, sahibe varsayılan olarak e-posta gönderir. Ayrıca futboldaki `health_check.py` mantığı: sorun varsa "sistem-uyarisi" Issue açılır, düzelince kapanır.
- **Bu GitHub hesabında `schedule` olayları tetiklenmiyor** (futbol + basket repolarında doğrulandı). Tüm workflow'lar `workflow_dispatch` ile cron-job.org'dan tetiklenir; cron satırları sadece yedek olarak kalır.

### 8.3 Dakika bütçesi (özel repo: 2.000 dk/ay)

| İş | Tahmini süre | Sıklık | Aylık |
|---|---|---|---|
| daily_program | ~6 dk | 30 | 180 |
| scratch_update | ~2 dk | 60 | 120 |
| daily_results | ~5 dk | 30 | 150 |
| weekly_retrain | ~20 dk | 4 | 80 |
| odds_snapshot | ~1 dk | belirsiz (ör. 10/gün → 300) | ≤300 |
| **Toplam** | | | **~830 dk** |

- **Geçmiş verinin toplu indirilmesi (backfill) Actions'ta yapılmaz.** Kaan'ın Mac'inde bir kez çalıştırılır (§10, Faz 1).
- Bağımlılıklar `actions/cache` ile önbelleğe alınır.

---

## 9. Yayınlanan JSON Sözleşmesi (Repo B → Uygulama)

Temel adres: `https://kaanciner-design.github.io/at-analiz-public/v1/`

```
v1/
├── manifest.json                    # sürüm, son güncelleme, mevcut günler, min_app_version, aktif key_id
├── profiles/                        # analiz katmanı (herkese açık): horses/{horse_id}.json, jockeys/, tracks/
├── days/
│   └── 2026-12-05/
│       ├── program.json             # tüm koşuların at listesi (tahminsiz, herkese açık)
│       ├── index.json               # hipodromlar, koşu listesi, saatler, ücretsiz koşular, açık koşu rozetleri, netleşen koşuların sadece track+race_no listesi (at bilgisi yok)
│       ├── free.json                # ücretsiz koşuların tam tahminleri
│       └── premium.enc              # diğer koşuların tam tahminleri (AES-256-GCM)
├── results/
│   └── 2026-12-05.json              # o günün TÜM tahminleri + sonuçlar (şifresiz, herkese açık)
└── track_record/
    ├── summary.json                 # genel ve son 30/90 gün isabet, piyasa favorisi kıyası
    └── 2026-12.json                 # aylık günlük döküm
```

### 9.1 Örnek `free.json` / çözülmüş `premium` koşu nesnesi

```json
{
  "race_id": "2026-12-05_ISTANBUL_3",
  "track": "İstanbul",
  "country": "TR",
  "race_no": 3,
  "post_time": "15:00",
  "breed": "İngiliz",
  "race_type": "Handikap 15",
  "distance_m": 1600,
  "surface": "Çim",
  "field_size": 11,
  "model": { "variant": "A", "version": "2026.12.01-a1" },
  "data_quality": "normal",
  "going": "Normal",
  "base_time_s": 96.8,
  "netlesen": false,
  "acik_kosu": false,
  "ai_summary": "Tempo ön grupta yoğunlaşabilir. Model ilk iki atı birbirine yakın görüyor, koşu orta varyanslı.",
  "runners": [
    {
      "horse_no": 4,
      "horse_name": "ÖRNEK AT",
      "jockey": "A.KURŞUN",
      "trainer": "B.ŞİMŞEK",
      "weight_kg": 57.0,
      "last6": "312141",
      "hp": 84,
      "p_win": 0.27,
      "p_top3": 0.61,
      "rank": 1,
      "expected_pos": 2.9,
      "pos_dist": [0.27, 0.19, 0.15, 0.11, 0.09, 0.07, 0.05, 0.03, 0.02, 0.01, 0.01],
      "time_s": { "p10": 96.4, "p50": 96.9, "p90": 97.6 },
      "scratched": false,
      "factors": [
        { "key": "speed_fig_best3", "label": "Son 3 koşudaki en iyi hız figürü alanın en iyisi", "impact": "+" },
        { "key": "distance_fit", "label": "1600m'de 5 koşuda 3 ilk üç", "impact": "+" },
        { "key": "weight_change", "label": "Önceki koşuya göre +2 kg", "impact": "-" }
      ],
      "ai_note": "Mesafe uyumu ve son hız figürleri öne çıkarıyor, kilo artışı küçük bir eksi."
    }
  ],
  "published_at": "2026-12-05T08:41:00+03:00",
  "revisions": [
    { "at": "2026-12-05T12:02:00+03:00", "note": "7 numara koşmaz, olasılıklar yeniden normalize edildi" }
  ]
}
```

### 9.2 `results/{tarih}.json`

Her koşu için: yayınlanan tahmin (ilk yayın hali + revizyonlar), sonuç sırası ve dereceler, kazananın modeldeki sırası, top1/top3 isabet, derece aralığı isabeti, netleşen mi. **Kapanış ganyanı ve piyasa favorisi Repo B'ye konmaz** (sadece Repo A iç raporları).

### 9.3 `track_record/summary.json`

```json
{
  "updated_at": "2026-12-06T01:45:00+03:00",
  "scopes": {
    "domestic": {
      "all_time": { "races": 1240, "top1_hit": 0.0, "top3_hit": 0.0, "time_in_range": 0.0, "netlesen": { "races": 0, "top1_hit": 0.0 } },
      "last_30d": { "...": "..." },
      "last_90d": { "...": "..." }
    },
    "foreign": { "...": "..." }
  },
  "first_published_date": "2026-xx-xx"
}
```

> Başarı geçmişi **uygulamanın yayın tarihinden itibaren** gerçek zamanlı tahminlerle tutulur. Backtest sonuçları başarı geçmişine **karıştırılmaz.** İstenirse ayrı ve açıkça "geçmiş veri testi" olarak etiketlenir.

### 9.4 Şifreleme

- Algoritma: AES-256-GCM. Dosya formatı: `{ "key_id": "...", "nonce": "base64", "ciphertext": "base64" }`.
- Anahtarlar: GitHub Secret `PREMIUM_KEYS` (key_id → anahtar). Uygulama derlenirken aktif ve bir sonraki anahtar `--dart-define` ile gömülür. Bu sayede döndürme sırasında uygulama güncellemesi zorunlu olmaz.
- Döndürme takvimi uygulama sürüm döngüsüyle uyumlu yürütülmeli. Bu bilinçli olarak basit tutulan, kesin olmayan bir korumadır (§3.2).

---

## 10. Flutter Uygulaması

### 10.1 Teknoloji

- Flutter (stable). İskelet, premium, kilit, l10n ve 18+ ekranı Maç Analiz / Pota'dan (`~/Desktop/mac_analiz_app`, `~/Desktop/Programlar/basket_analiz/app`) **okunarak kopyalanır, o projelere yazılmaz.** State yönetimi o projelerle aynı tutulur. HTTP: `dio`. Şifre çözme: `cryptography` paketi.
- RevenueCat: `purchases_flutter`. Entitlement adı: `premium`.
- Analitik/çökme raporu: Firebase Crashlytics (ücretsiz). Opsiyonel.
- Önbellek: son çekilen JSON'lar yerelde saklanır (çevrimdışı görüntüleme).

### 10.2 Ekranlar

1. **Açılış / 18+ onayı:** "18 yaşından büyüğüm" onayı ve bilgilendirme metni (bir kez).
2. **Bugün:** Tarih seçici (dün / bugün / yarın), **Günün Netleşen Koşuları** kartı (hipodrom + koşu no görünür, atlar ücretsiz kullanıcıya bulanık; altında "Dün netleşen N koşunun M'inde model favorisi kazandı"), hipodrom sekmeleri (yurt içi önce, yabancılar "Yabancı" grubunda). Koşu kartlarında saat, koşu tipi, mesafe/pist, ücretsiz/kilitli, "Açık koşu" rozeti.
3. **Koşu detayı:** pist taban süresi ve pist durumu, AI özeti. At tablosunda no, ad, jokey, kilo, son 6, HP, **kazanma olasılığı çubuğu**, ilk 3 olasılığı, **derece aralığı** (p10-p90) ve beklenen sıra. Ata dokununca sıra dağılımı grafiği, faktörler ve AI notu. Koşmaz atlar üstü çizili. Revizyon notu varsa gösterilir.
4. **At sayfası** (herkese açık): derece/figür grafiği, mesafe ve zemin uyumu, tutarlılık, dinlenme, jokey geçmişi, **jokey-at ikilisi** kartı.
5. **Jokey ve Hipodrom sayfaları** (herkese açık): jokey/antrenör 90/365 gün istatistikleri, hipodrom bazında başarı; pist taban süreleri, kulvar etkisi, pist durumuna göre yavaşlama.
6. **Başarı geçmişi:** Genel ve son 30/90 gün top-1 / top-3 isabet, derece aralığı isabeti, Netleşen Koşular isabeti, kalibrasyon grafiği; yurt içi ve yabancı ayrı. Takvim görünümü: her gün için koşu koşu tahmin ve sonuç.
7. **Paywall:** RevenueCat paywall. Faydalar: tüm koşular, faktör analizi, yabancı koşular. Kazanç vaadi **yok**.
8. **Ayarlar:** Tema, abonelik yönetimi, geri yükleme, gizlilik politikası, kullanım şartları, "Tahminler hakkında" (metodoloji ve sınırlar), veri kaynağı ibaresi.

### 10.3 Freemium mantığı

| | Ücretsiz | Premium |
|---|---|---|
| Program, atlar, jokey, kilo, son 6 | Tüm koşular | Tüm koşular |
| At / jokey / hipodrom profilleri (analiz katmanı) | Açık | Açık |
| Model tahmini: sıra, olasılık, derece aralığı, simülasyon | **Her hipodromun 1. koşusu** | Tüm koşular |
| Faktörler + yorum | Ücretsiz koşularda | Tüm koşular |
| Günün Netleşen Koşuları | Liste görünür, atlar bulanık | Açık |
| Açık koşu rozeti | Açık | Açık |
| Geçmiş tahminler + sonuçlar | Hepsi açık | Hepsi açık |

- Ücretsiz koşu seçimi pipeline'da, tahminden **önce**, deterministik yapılır (`index.json` → `free: true`): her hipodromun 1. koşusu. Seçim yanlılığı yok.
- Bulanık bloklarda gerçek at adı/numarası ekrana çizilmez (sahte yer tutucu, futboldaki `locked.dart` mantığı). Netleşen koşu ücretsiz koşuya denk gelirse orada açık görünür.
- Sonucu belli olmuş tüm koşular (geçmiş) herkese açık.

### 10.4 Metin kuralları (uygulama içi)

- Her koşu detayında sabit not: "Olasılıklar istatistiksel tahmindir, sonuç garantisi değildir."
- §1.1 madde 3'teki yasak kelimeler hiçbir metinde kullanılmaz.

---

## 11. Uyum ve Mağaza

- **App Store:** Gerçek para ile bahis sunmuyoruz, bahise yönlendirme yok. Yaş derecelendirmesi en üst seviye. Gambling/kumar ile ilgili soruların doğru cevaplanması gerekli. İnceleme notuna "analiz/istatistik uygulaması, bahis işlevi yok" açıklaması yazılır.
- **Google Play:** Kumar ile ilgili içerik politikaları kontrol edilir, mağaza metninde kazanç vaadi kullanılmaz.
- **KVKK:** Kullanıcıdan kişisel veri toplanmaz (hesap yok). RevenueCat anonim ID kullanılır. Gizlilik politikası bunu belirtir.
- **TJK:** Veri kaynağı ibaresi uygulamada ve mağazada. Ticari yayından önce TJK'ya yazılı izin başvurusu (Kaan).
- Not: Bu bölüm hukuki görüş değildir. Yayından önce mağaza yönergelerinin güncel halleri kontrol edilmeli.

---

## 12. Repo Yapısı

### Repo A — `at-analiz-veri` (özel; yerel klasör `pipeline/`)

```
pipeline/   (git: at-analiz-veri)
├── README.md
├── SPEC.md                      # bu dosya
├── pyproject.toml               # Python 3.12, pdfplumber, pandas, pyarrow, lightgbm, scikit-learn, httpx, pydantic, cryptography, pytest
├── src/horse/
│   ├── config.py                # hipodrom listesi, sabitler, env okuma
│   ├── fetch/
│   │   ├── tjk_cdn.py           # adres üretimi, indirme, rate limit, önbellek
│   │   └── discover.py          # bir gün için hangi hipodrom/raporların var olduğunu bulma
│   ├── parse/
│   │   ├── program.py
│   │   ├── results.py
│   │   ├── summary.py           # PDFOzetSonuc
│   │   ├── declarations.py
│   │   └── normalize.py
│   ├── dataset/
│   │   └── store.py             # parquet okuma/yazma, birleştirme, tekilleştirme
│   ├── features/
│   │   └── build.py
│   ├── model/
│   │   ├── train.py
│   │   ├── predict.py
│   │   ├── calibrate.py
│   │   └── explain.py
│   ├── evaluate/
│   │   ├── backtest.py
│   │   └── track_record.py
│   ├── daily.py                 # günlük komutlar: program / results / train (Actions bunları çağırır)
│   └── publish/
│       ├── commentary.py        # şablon cümleler (faktör → Türkçe), yasak kelime testi
│       ├── build_json.py
│       ├── encrypt.py
│       └── (push: scripts/commit_push.sh, workflow içinde)
├── scripts/
│   ├── backfill.py              # Mac'te bir kez: 2021→bugün indir + ayrıştır
│   └── discover_tracks.py       # hipodrom adlarını ve rapor kalıplarını keşfet
├── tests/
│   ├── fixtures/                # yıllara göre örnek PDF'ler + beklenen JSON'lar
│   └── test_*.py
├── data/                        # taban parquet (sabit) + days/{tarih}_*.parquet (günlük ekler) + predictions/ + results/ (git'te). Ham PDF'ler .gitignore'da
├── models/                      # model dosyaları + metadata
├── reports/                     # backtest raporları, run_log.jsonl
└── .github/workflows/           # §8.1'deki workflow'lar
```

### Repo B — `at-analiz-public` (açık, GitHub Pages)

Sadece §9'daki `v1/` klasörü. İnsan eliyle düzenlenmez.

### Repo C — Flutter uygulaması (özel)

Standart Flutter yapısı. `lib/data/` (API + şifre çözme), `lib/features/{today,race,track_record,paywall,settings}/`.

### Secrets / Variables

| Ad | Repo | Açıklama |
|---|---|---|
| `OPENROUTER_API_KEY` | yalnızca yerel `.env` | Faz 2 LLM kıyası (Actions'a konmaz) |
| `PREMIUM_KEYS` | A | key_id → base64 anahtar (JSON) |
| `DATA_REPO_DEPLOY_KEY` | A | Repo B'ye yazma yetkili deploy key |
| `TJK_USER_AGENT_CONTACT` | A (variable) | User-Agent'taki iletişim e-postası |

Hiçbir anahtar koda veya Repo B'ye yazılmaz.

---

## 13. Yol Haritası (Fazlar)

### Faz 0 — Keşif (1-3 gün)
- [x] `medya-cdn.tjk.org` klasör listeleme açık mı? (ör. `/raporftp/TJKPDF/2024/2024-07-18/`) Açıksa keşif çok kolaylaşır.
- [x] Değilse: yurt içi hipodrom listesi (İstanbul, Ankara, İzmir, Adana, Bursa, Kocaeli, Antalya, Elazığ, Diyarbakır, Şanlıurfa… tamamlanacak) + yabancı hipodrom adlarının keşif yöntemi. Örnek: rastgele 60 gün için aday adlarla HEAD isteği, ya da "Kosu" kalıbındaki koşu ID'lerinin ardışık olup olmadığının kontrolü.
- [x] Arşiv ne kadar geriye gidiyor? (2021 doğrulandı, daha eskisi test edilecek.)
- [x] TR ve EN PDF'lerin ayrıştırma kolaylığı karşılaştırması → dil kararı.
- [x] Yıllar arasında PDF düzeni değişikliklerinin listesi.
- [x] Koşu öncesi oran/AGF için **uygun** bir kaynak var mı? (robots/şartlar uygun olmalı) → Model B'nin kaderi.
- [x] Program PDF'i koşudan ne kadar önce yayınlanıyor? (Pipeline saatlerini belirler.)
- [x] Sonuç PDF'lerinde **pist durumu** (çim normal/yumuşak, kum ıslak vb.) ve tüm atların **derecesi** var mı? (Derece modeli için kritik; yalnız kazananın derecesi varsa diğerleri fark/boy'dan türetilir.)
- **Sonuç:** `pipeline/reports/faz0_kesif.md` (2026-12-05). Arşiv 2021-08-25'ten, derece yurt içinde var, pist durumu yok, AGF kaynağı yok → Model A.
- **Kabul:** `reports/faz0_kesif.md` — tüm maddelerin cevabı + örnek dosya adresleri. Kaan onayı.

### Faz 1 — Backfill + Ayrıştırıcı + Veri Seti (Mac'te) ✓ (yurt içi)
- [x] `tjk_cdn.py`, ayrıştırıcılar (`results.py`, `program.py`), `normalize.py`, `config.py` (285 yabancı aday ad), `dataset/store.py` (keşif `backfill.py` içinde)
- [x] Fixture testleri: 16 PDF (2021-2026, 5 yabancı), 37 test, `pytest -q tests`
- [x] `scripts/backfill.py` ile 2021 → bugün indirme. Yurt içi tamam (2021-08-25 → 2026-12-04, 2026-12-06). Yabancı geçiş (2024-12 →) arka planda sürüyor
- [x] Veri kalite raporu `reports/veri_kalitesi.md`: yurt içi 33.932 koşu, eksiksiz %99,91, ödeme satırı bağımsız kontrolü %99,87, ayrıştırılamayan dosya 0. Sayfa geçişinde karışan 139 yurt içi koşu (%0,4) `parse_ok=False` ile eğitim dışı
- **Kabul:** Ayrıştırma başarısı yurt içinde %98+ koşu. Rastgele 20 koşu Kaan tarafından PDF ile elle karşılaştırılıp doğru bulunur. **Ek (otomatik, tüm arşiv):** ayrıştırılan birinci = koşu altındaki `GANYAN(n)` ödeme satırı (ayrıştırıcıdan bağımsız kontrol). Örnek veride 345/345. 20 koşuluk elle kontrol listesi `reports/elle_kontrol_20.md`

### Faz 2 — Model + Backtest
- [x] Özellikler + sızıntı testi: `features/build.py`, `tests/test_model.py` (tam veriyle geçti)
- [x] Model A eğitimi, kalibrasyon, açıklamalar: `model/train.py` (μ+σ+k, sınıflandırıcı harmanı, derece aralığı ölçeği), `model/sim.py`, `model/explain.py`
- [x] Walk-forward backtest, kıyaslar, rapor (yurt içi): `reports/backtest_domestic.md`, karar raporu `reports/go_no_go_faz2.md`. Yabancı backtest indirme bitince
- [x] (Veri varsa) Model B ilk sürümü → uygulanamaz (oran kaynağı yok, Faz 0)
- [x] LLM tahmin karşılaştırması (§6.4 Kıyas 4 + 4b): `reports/backtest_llm.md`. 797 koşu: LLM top-1 %21,3 / log loss 2,116, model %31,5 / 1,884. Harman görülmemiş yarıda log loss'u kötüleştirdi (−0,008, %95 aralık tamamen 0'ın altında) → **AI günlük akışta kullanılmaz**
- **Kabul:** `reports/backtest_*.md` + §6.6'daki GO/NO-GO soruları cevaplanmış. LLM kıyası tabloda yer alıyor. LLM belirgin şekilde daha iyiyse tahmin motoru kararı yeniden açılır. **Kaan GO der.**

### Faz 3 — Günlük Pipeline + Yayın
- [x] Workflow'lar, Repo B, JSON sözleşmesi, şifreleme: `daily.py` (program/results/train), `.github/workflows/` (daily_program 08:30+12:00+16:00, daily_results 03:30, weekly_retrain Pzt 04:00, tests), Repo A `at-analiz-veri` (özel), Repo B `at-analiz-public` + Pages, AES-256-GCM (`publish/encrypt.py`), hata → "sistem-uyarisi" Issue
- [x] Şablon yorum katmanı (§7) + yasak kelime testi: `publish/commentary.py`, `tests/test_commentary.py`
- [x] Canlı = backtest eşitliği: programdan üretilen satırların özellikleri geçmişteki hâliyle birebir aynı (`tests/test_upcoming.py`). At kimliği program PDF'indeki baba/anneden (sonuç PDF'i uzun anne adlarını kesiyordu)
- [x] İlk 3 / sıra dağılımı harmanlanmış p_win'den Plackett-Luce ile (Brier 0,1720 < 0,1742; sıralamalar tutarlı)
- [x] Yabancı model + yayın (backtest 2026-12-06: top-1 %27,7, naif %23; model 2026.12.06-f1)
- [ ] cron-job.org tetikleyicileri
- [ ] 14 gün **sessiz çalışma**: Her gün tahmin yayınlanır, uygulama yokken başarı geçmişi birikmeye başlar.
- **Kabul:** 14 gün boyunca kesintisiz yayın, run_log'da kritik hata yok, dakika kullanımı bütçe içinde.

### Faz 4 — Flutter Uygulaması (tam sürüm, MVP değil)
- [ ] Ekranlar (§10.2), RevenueCat, şifre çözme, önbellek
- [ ] Yabancı koşular, başarı geçmişi takvimi, faktör açıklamaları, at/jokey/hipodrom profilleri, Netleşen Koşular ilk sürümde eksiksiz
- [ ] Koyu/açık tema, tablet düzeni, iOS + Android aynı anda
- [ ] Metin denetimi (yasak kelimeler)
- [ ] TestFlight / dahili test
- **Kabul:** Kaan cihazda test eder. Ücretsiz/premium akışı, geri yükleme ve çevrimdışı görüntüleme çalışır.

### Faz 5 — Yayın
- [ ] Mağaza metinleri (kazanç vaadi yok), ekran görüntüleri, gizlilik politikası
- [ ] App Store + Google Play gönderimi
- **Kabul:** Yayında.

### Faz 6 — Sonrası (kaynağa / karara bağlı eklemeler)
- [ ] Cloudflare Worker + RevenueCat doğrulaması ile gerçek premium koruması (ücretsiz katman). Not: "sadece GitHub" kararını değiştirir, Kaan onayı gerekir
- [ ] The Racing API ile yabancı veri zenginleştirme
- [ ] Galop/idman verisi (kaynak bulunursa)

---

## 14. Açık Sorular

| # | Soru | Kim / Ne zaman |
|---|---|---|
| 1 | Koşu öncesi oran/AGF için uygun kaynak var mı? | Faz 0 |
| 2 | Arşiv klasör listelemesi açık mı? Hipodrom keşfi nasıl yapılacak? | Faz 0 |
| 3 | PDF dili TR mi EN mi? | Faz 0 |
| 4 | Uygulama adı ve bundle id | Kaan, Faz 4 öncesi |
| 5 | Abonelik fiyatları (haftalık/aylık/yıllık) | Kaan, Faz 4 |
| 6 | TJK'ya veri izni başvurusu | Kaan, Faz 5 öncesi |
| 7 | ~~AI modeli~~ → AI yorum kaldırıldı, şablon metin (Kaan, 2026-12-06) | ✓ |
| 8 | Galop/idman verisi kaynağı | Faz 6 |

---

## 15. Ajan Çalışma Kuralları (Antigravity / Claude)

1. Her oturumun başında bu dosyayı ve `reports/` klasöründeki son raporu oku.
2. Tek seferde tek faz. Faz içindeki maddeleri işaretleyerek ilerle. Bu dosyadaki checkbox'ları güncelle.
3. `www.tjk.org`'a ve §4.5 dışındaki herhangi bir siteye istek atan kod yazmadan önce Kaan'a sor.
4. Ayrıştırıcıyı değiştirdiğinde tüm fixture testlerini çalıştır.
5. Modelde veya özelliklerde yapılan her değişiklikten sonra backtest raporunu yeniden üret, öncekiyle karşılaştır.
6. Backtest sonuçlarını iyi göstermek için test dönemini seçme, eşik oynama vb. yapma. Kötü sonuç da raporlanır.
7. Secret'ları asla koda, loga veya Repo B'ye yazma.
8. Kaan "vibe coder" tarzında çalışıyor. Her adımın sonunda **ne yaptığını, nasıl test edeceğini (komut) ve beklenen çıktıyı** kısa ve Türkçe yaz.
