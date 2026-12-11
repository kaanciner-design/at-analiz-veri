"""Şablon yorum katmanı (SPEC §7): modelin faktörlerini Türkçe cümleye döker. LLM yok, maliyet 0.

Girdi: koşu olasılıkları + her atın rakiplerine göre faktör katkıları (model/explain.py).
Cümle seçimi: faktör × yön × büyüklük kademesi; varyant, koşu/at kimliğinden türetilen sabit bir sayıyla seçilir
(aynı girdi → aynı metin; yeniden üretimde metin değişmez).
Yasak kelimeler (BANNED) hiçbir şablonda geçemez: tests/test_commentary.py tüm şablonları tarar.
"""
from __future__ import annotations

import hashlib

# Kumar/bahis çağrışımı yapan kelimeler (App Store 2.3.6): hiçbir şablonda geçemez.
BANNED = ["kesin", "banko", "garanti", "kazandırır", "kaçmaz", "yatırım", "para kazan", "kupon", "bahis", "iddaa",
          "ganyan", "favori", "sürpriz", "tahmin", "kazanma", "kazanan", "kazanç", "oran", "tüyo", "tuttu", "tutmadı",
          "netleşen", "şans"]

# Faktör grubu → kısa anahtar (JSON'daki "key")
KEYS = {
    "Geçmiş hız figürleri": "speed_figs",
    "Son yarışlardaki dereceleri": "recent_form",
    "Jokey": "jockey",
    "Jokey–at uyumu": "jockey_horse",
    "Antrenör": "trainer",
    "Taşıdığı kilo": "weight",
    "Handikap puanı / KGS / S20": "rating",
    "Start kutusu": "draw",
    "Zemin ve mesafe uyumu": "surface_distance",
    "Dinlenme süresi": "rest",
    "Sınıf değişimi": "class_change",
    "Pedigri (baba, zemin)": "pedigree",
    "Yaş / cinsiyet / takı": "age_sex_equipment",
    "Koşu koşulları": "race_conditions",
}

# (olumlu, olumsuz) cümle kalıpları; {g} = büyüklük kelimesi ("belirgin şekilde", "biraz" …)
PHRASES = {
    "speed_figs": (["Son yarışlardaki hız puanları rakiplerinin {g} üzerinde.",
                    "Geçmiş derecelerinden hesaplanan hız puanı alanın {g} üstünde."],
                   ["Son yarışlardaki hız puanları rakiplerinin {g} gerisinde.",
                    "Geçmiş derecelerinden hesaplanan hız puanı alanın {g} altında."]),
    "recent_form": (["Son koşulardaki bitiriş sıraları {g} güçlü.",
                     "Son yarışlarında sık sık ön sıralarda bitirmiş."],
                    ["Son koşulardaki bitiriş sıraları {g} zayıf.",
                     "Son yarışlarında ön sıralara pek yaklaşamamış."]),
    "jockey": (["Jokeyinin son bir yıldaki birincilik yüzdesi {g} yüksek.",
                "Jokey tercihi atın lehine."],
               ["Jokeyinin son bir yıldaki birincilik yüzdesi rakiplere göre {g} düşük.",
                "Jokey istatistikleri rakiplerin gerisinde."]),
    "jockey_horse": (["Bu jokeyle daha önce iyi sonuçlar almış.",
                      "Jokey–at ikilisinin ortak geçmişi olumlu."],
                     ["Bu jokeyle önceki koşuları zayıf geçmiş.",
                      "Jokey–at ikilisinin ortak geçmişi olumsuz."]),
    "trainer": (["Antrenörünün son dönem başarısı {g} yüksek.",
                 "Antrenör istatistikleri atın lehine."],
                ["Antrenörünün son dönem başarısı rakiplere göre {g} düşük.",
                 "Antrenör istatistikleri rakiplerin gerisinde."]),
    "weight": (["Taşıdığı kilo rakiplerine göre avantajlı.",
                "Kilo durumu {g} lehine."],
               ["Taşıdığı kilo rakiplerine göre {g} dezavantajlı.",
                "Kilo durumu {g} aleyhine."]),
    "rating": (["Handikap puanı ve son puanları alanın {g} üzerinde.",
                "Resmî puanları rakiplerinden {g} iyi."],
               ["Handikap puanı ve son puanları alanın {g} altında.",
                "Resmî puanları rakiplerinin {g} gerisinde."]),
    "draw": (["Start kutusu bu mesafe için elverişli.", "Start pozisyonu küçük bir artı."],
             ["Start kutusu bu mesafe için elverişsiz.", "Start pozisyonu küçük bir eksi."]),
    "surface_distance": (["Bu zemin ve mesafede daha önce iyi dereceler yapmış.",
                          "Zemin ve mesafe uyumu {g} olumlu."],
                         ["Bu zemin ve mesafedeki önceki dereceleri zayıf.",
                          "Zemin ve mesafe uyumu {g} olumsuz."]),
    "rest": (["Dinlenme süresi uygun görünüyor.", "Son koşusundan bu yana geçen süre olumlu."],
             ["Uzun aradan dönüyor ya da çok sık koşuyor.", "Son koşusundan bu yana geçen süre olumsuz."]),
    "class_change": (["Daha zorlu koşulardan geliyor; sınıf düşüşü lehine.", "Sınıf değişimi atın lehine."],
                     ["Daha kolay koşulardan geliyor; sınıf yükseliyor.", "Sınıf değişimi atın aleyhine."]),
    "pedigree": (["Babasının yavruları bu zeminde başarılı.", "Pedigrisi bu zemine uygun."],
                 ["Babasının yavruları bu zeminde pek başarılı değil.", "Pedigrisi bu zemine pek uygun değil."]),
    "age_sex_equipment": (["Yaş, cinsiyet ve takı bilgileri küçük bir artı.", "Yaş ve takı durumu lehine."],
                          ["Yaş, cinsiyet ve takı bilgileri küçük bir eksi.", "Yaş ve takı durumu aleyhine."]),
    "race_conditions": (["Koşu koşulları atın profiline uyuyor.", "Koşu şartları lehine."],
                        ["Koşu koşulları atın profiline pek uymuyor.", "Koşu şartları aleyhine."]),
}

GRADE = ["biraz", "belirgin şekilde", "çok belirgin şekilde"]

SUMMARY_FAV = ["Model {no} numaralı {name} atını öne çıkarıyor (birincilik olasılığı %{p}).",
               "Modelde ilk sırada {no} numaralı {name} var (birincilik olasılığı %{p})."]
SUMMARY_GAP_CLOSE = ["İlk iki at birbirine yakın görülüyor ({no2} numaralı {name2}: %{p2}).",
                     "{no2} numaralı {name2} (%{p2}) ilk sıradaki ata yakın."]
SUMMARY_GAP_WIDE = ["Modelde ilk iki at arasında belirgin bir fark var.",
                    "Model ilk sıradaki atı rakiplerinden ayrışmış görüyor."]
SUMMARY_NET = ["Belirgin koşu: ilk sıradaki atın olasılığı eşiğin üzerinde. Yine de sonuç her zaman değişkendir."]
SUMMARY_OPEN = ["Açık koşu: olasılıklar birbirine çok yakın, sonuç çok değişken olabilir.",
                "Açık koşu: model belirgin bir at görmüyor, sonuç çok değişken olabilir."]
SUMMARY_LOWDATA = ["Bazı atların yeterli geçmişi yok; model belirsizliği normalden yüksek.",
                   "Alanda az koşmuş atlar var; değerler daha belirsiz."]
SUMMARY_TIME = ["Birincinin derecesi büyük olasılıkla {t10} ile {t90} arasında olacak.",
                "Model birincinin derecesini {t10} – {t90} aralığında bekliyor."]
NOTE_UNCERTAIN = ["Az geçmişi olduğu için bu atın değerleri belirsiz.",
                  "Yeterli yarış geçmişi yok; değerlendirme temkinli yapılmalı."]


def _pick(options: list[str], *seed) -> str:
    h = int(hashlib.md5("|".join(map(str, seed)).encode()).hexdigest(), 16)
    return options[h % len(options)]


def fmt_time(s: float | None) -> str | None:
    """96.83 → '1.36.83' (TJK derece biçimi: dakika.saniye.salise)."""
    if s is None or s != s:
        return None
    cs = int(round(float(s) * 100))
    m, cs = divmod(cs, 6000)
    sec, cs = divmod(cs, 100)
    return f"{m}.{sec:02d}.{cs:02d}"


def grade(v: float, cuts: tuple[float, float, float]) -> int | None:
    """Mutlak katkıyı kademeye çevirir: cuts = (gösterme eşiği, belirgin, çok belirgin)."""
    a = abs(v)
    if a < cuts[0]:
        return None
    return 0 if a < cuts[1] else (1 if a < cuts[2] else 2)


def factor_items(rel: dict[str, float], seed: str, cuts: tuple[float, float, float],
                 n_pos: int = 3, n_neg: int = 2) -> list[dict]:
    """rel: grup adı → rakiplere göre katkı. Çıktı: [{key, label, impact}] (önce olumlular)."""
    items = sorted(rel.items(), key=lambda kv: -kv[1])
    pos = [(k, v) for k, v in items if v > 0 and grade(v, cuts) is not None][:n_pos]
    neg = [(k, v) for k, v in reversed(items) if v < 0 and grade(v, cuts) is not None][:n_neg]
    out = []
    for k, v in pos + neg:
        key = KEYS[k]
        g = grade(v, cuts)
        text = _pick(PHRASES[key][0 if v > 0 else 1], seed, key).format(g=GRADE[g])
        out.append({"key": key, "label": text, "impact": "+" if v > 0 else "-", "strength": g})
    return out


def horse_note(factors: list[dict], low_data: bool, seed: str) -> str:
    parts = []
    if factors:
        parts.append(factors[0]["label"])
        minus = next((f for f in factors if f["impact"] == "-"), None)
        if minus is not None and minus is not factors[0]:
            parts.append(minus["label"])
    if low_data:
        parts.append(_pick(NOTE_UNCERTAIN, seed, "u"))
    return " ".join(parts[:2] if not low_data else parts[:1] + parts[-1:])


def race_summary(runners: list[dict], race: dict) -> str:
    """runners: p_win'e göre sıralı (en olası önce)."""
    rid = race["race_id"]
    a = runners[0]
    s = [_pick(SUMMARY_FAV, rid, "f").format(no=a["horse_no"], name=a["horse_name"], p=round(a["p_win"] * 100))]
    if race.get("acik_kosu"):
        s.append(_pick(SUMMARY_OPEN, rid, "o"))
    elif race.get("netlesen"):
        s.append(SUMMARY_NET[0])
    elif len(runners) > 1:
        b = runners[1]
        if a["p_win"] - b["p_win"] < 0.05:
            s.append(_pick(SUMMARY_GAP_CLOSE, rid, "g").format(no2=b["horse_no"], name2=b["horse_name"],
                                                               p2=round(b["p_win"] * 100)))
        elif a["p_win"] >= 2 * b["p_win"]:
            s.append(_pick(SUMMARY_GAP_WIDE, rid, "w"))
    if race.get("data_quality") == "az_veri":
        s.append(_pick(SUMMARY_LOWDATA, rid, "l"))
    elif race.get("winner_time"):
        t = race["winner_time"]
        if t.get("p10") and t.get("p90"):
            s.append(_pick(SUMMARY_TIME, rid, "t").format(t10=fmt_time(t["p10"]), t90=fmt_time(t["p90"])))
    return " ".join(s[:3])


def all_templates() -> list[str]:
    out = []
    for pos, neg in PHRASES.values():
        out += [x.format(g=g) for x in pos + neg for g in GRADE]
    for lst in (SUMMARY_FAV, SUMMARY_GAP_CLOSE, SUMMARY_GAP_WIDE, SUMMARY_NET, SUMMARY_OPEN, SUMMARY_LOWDATA,
                SUMMARY_TIME, NOTE_UNCERTAIN):
        out += lst
    return out
