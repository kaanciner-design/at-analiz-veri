"""Faz 0 keşif: arşiv derinliği + yurt içi/yabancı hipodrom adları. Sonuç: reports/faz0_discovery.json"""
import json, sys
from datetime import date, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from horse.fetch import tjk_cdn as t

OUT = Path(__file__).resolve().parents[1] / "reports" / "faz0_discovery.json"
res = json.loads(OUT.read_text()) if OUT.exists() else {}

def save():
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))

def exists(d, tr, rep="GunlukYarisSonuclari"):
    return t.fetch(t.day_path(d, tr, rep, "TR"), head_only=True) is not None

# 1) Arşiv derinliği: her yıl haziranın ilk haftasında büyük hipodromlar
if "depth" not in res:
    res["depth"] = {}
    for y in range(2026, 2007, -1):
        found = None
        for i in range(7):
            d = date(y, 6, 1) + timedelta(i)
            for tr in ["İstanbul", "Ankara", "İzmir", "Adana"]:
                if exists(d, tr):
                    found = f"{d} {tr}"; break
            if found: break
        res["depth"][y] = found
        print("depth", y, found, flush=True); save()
        if not found and y < 2020:
            break

# 2) Yurt içi adları (bilinen + olası)
DOM = ["İstanbul","Ankara","İzmir","Adana","Bursa","Kocaeli","Antalya","Elazığ","Diyarbakır","Şanlıurfa"]
# 3) Yabancı aday adları: {Hipodrom}{Ülke}, boşluksuz
FOR = {
 "Fransa": ["Longchamp","Chantilly","Deauville","SaintCloud","Saint-Cloud","Compiegne","Compiègne","LyonParilly","MarseilleBorely","Toulouse","Pau","CagnesSurMer","Cagnes-Sur-Mer","Fontainebleau","Strasbourg","Vichy","Clairefontaine","LaTeste","MaisonsLaffitte","Angers","Nantes","Bordeaux","Dax","Craon","Vincennes","Lyon"],
 "İngiltere": ["Kempton","KemptonPark","Lingfield","LingfieldPark","Wolverhampton","Newcastle","Southwell","Chelmsford","ChelmsfordCity","Ascot","Newmarket","Doncaster","York","Epsom","Goodwood","Sandown"],
 "İrlanda": ["Dundalk","Leopardstown","Curragh","TheCurragh"],
 "ABD": ["GulfstreamPark","Gulfstream","SantaAnita","SantaAnitaPark","Aqueduct","Belmont","BelmontPark","Keeneland","ChurchillDowns","Saratoga","DelMar","TampaBayDowns","Laurel","LaurelPark"],
 "GüneyAfrika": ["Turffontein","Kenilworth","Greyville","Fairview","Scottsville","Vaal"],
 "BAE": ["Meydan","AbuDhabi","JebelAli"],
 "Avustralya": ["Flemington","Randwick","Caulfield","MooneeValley","Rosehill"],
 "Almanya": ["Köln","Koln","Hoppegarten","Baden-Baden","BadenBaden","Düsseldorf","Hamburg","München"],
 "İtalya": ["Capannelle","SanSiro"],
 "HongKong": ["ShaTin","HappyValley"],
 "Katar": ["AlRayyan","Doha"],
 "Suudi Arabistan": ["KingAbdulaziz","Riyad"],
}
CAND = [n + c.replace(" ", "") for c, ns in FOR.items() for n in ns]
DATES = [date(2025,10,5), date(2025,4,6), date(2025,1,26), date(2024,12,26), date(2024,7,14), date(2024,4,28), date(2023,10,1), date(2022,6,12), date(2021,10,3), date(2025,2,22)]
res.setdefault("tracks", {})
for d in DATES:
    k = str(d)
    if k in res["tracks"]:
        continue
    hits = [tr for tr in DOM + CAND if exists(d, tr)]
    # yabancıyı programda da dene (sonuç yoksa)
    res["tracks"][k] = hits
    print("tracks", k, hits, flush=True); save()
print("stats", t.stats)
res["stats"] = t.stats; save()
