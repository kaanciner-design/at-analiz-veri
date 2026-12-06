"""Sabitler: hipodrom adları (TJK CDN dosya adındaki biçimiyle), tarih sınırları."""
import re
from datetime import date

ARCHIVE_START = date(2021, 8, 25)      # Faz 0: ilk arşiv günü
FOREIGN_BACKFILL_START = date(2024, 12, 1)  # yabancı backfill penceresi (son ~2 yıl)

DOMESTIC = ["İstanbul", "Ankara", "İzmir", "Adana", "Bursa", "Kocaeli", "Antalya",
            "Elazığ", "Diyarbakır", "Şanlıurfa"]

# Yurt içi koşuların tekrarından oluşan derleme programı: atlanır.
SKIP = {"Karma"}

# Yabancı adaylar: {Hipodrom}{Ülke}, boşluksuz. Ülke adları TJK'nın yazdığı gibi
# (doğrulanan: ABD, Fransa, BirleşikKrallık, GuneyAfrika, Avustralya, HongKong, Almanya, SuudiArabistan).
_FOREIGN_RAW = {
    "ABD": ["Aqueduct", "Belmont Park", "Belmont At The Big A", "Saratoga", "Gulfstream Park",
            "Gulfstream Park West", "Tampa Bay Downs", "Santa Anita Park", "Del Mar", "Los Alamitos",
            "Golden Gate Fields", "Keeneland", "Churchill Downs", "Ellis Park", "Turfway Park",
            "Kentucky Downs", "Fair Grounds", "Delta Downs", "Evangeline Downs", "Louisiana Downs",
            "Oaklawn Park", "Remington Park", "Lone Star Park", "Sam Houston", "Laurel Park", "Pimlico",
            "Charles Town", "Mountaineer", "Parx Racing", "Penn National", "Presque Isle Downs",
            "Monmouth Park", "Colonial Downs", "Hawthorne", "Canterbury Park", "Prairie Meadows",
            "Indiana Grand", "Horseshoe Indianapolis", "Thistledown", "Mahoning Valley", "Finger Lakes",
            "Emerald Downs", "Turf Paradise", "Sunland Park", "Delaware Park", "Belterra Park",
            "Woodbine", "Arlington"],
    "Birleşik Krallık": ["Kempton", "Kempton Park", "Lingfield", "Lingfield Park", "Wolverhampton",
            "Southwell", "Chelmsford", "Chelmsford City", "Newcastle", "Ascot", "York", "Doncaster",
            "Goodwood", "Haydock", "Haydock Park", "Sandown", "Sandown Park", "Newmarket", "Epsom",
            "Cheltenham", "Musselburgh", "Ayr", "Hamilton", "Catterick", "Redcar", "Thirsk", "Ripon",
            "Beverley", "Pontefract", "Leicester", "Nottingham", "Windsor", "Bath", "Brighton",
            "Chepstow", "Ffos Las", "Salisbury", "Yarmouth", "Great Yarmouth", "Carlisle", "Chester",
            "Wetherby", "Aintree"],
    "İrlanda": ["Dundalk", "Leopardstown", "Curragh", "The Curragh", "Naas", "Navan", "Fairyhouse",
            "Galway", "Cork", "Limerick", "Tipperary", "Gowran Park", "Killarney", "Listowel",
            "Roscommon", "Sligo", "Down Royal", "Punchestown", "Wexford", "Ballinrobe", "Bellewstown"],
    "Fransa": ["Longchamp", "ParisLongchamp", "Chantilly", "Deauville", "Saint-Cloud", "Saint Cloud",
            "Compiegne", "Compiègne", "Maisons-Laffitte", "Fontainebleau", "Lyon Parilly", "Lyon-Parilly",
            "Marseille Borely", "Toulouse", "Pau", "Cagnes Sur Mer", "Cagnes-Sur-Mer", "Strasbourg",
            "Vichy", "Clairefontaine", "La Teste De Buch", "La Teste", "Dax", "Angers", "Nantes",
            "Bordeaux Le Bouscat", "Bordeaux", "Craon", "Le Lion D'Angers", "Mont-De-Marsan",
            "Chateaubriant", "Moulins", "Salon De Provence", "Vittel", "Dieppe", "Lyon La Soie",
            "Le Croise Laroche", "Senonnes", "Pornichet", "Vincennes"],
    "Avustralya": ["Flemington", "Randwick", "Royal Randwick", "Rosehill", "Rosehill Gardens", "Caulfield",
            "Moonee Valley", "Doomben", "Eagle Farm", "Gold Coast", "Sunshine Coast", "Toowoomba",
            "Ipswich", "Morphettville", "Ascot", "Belmont", "Pakenham", "Cranbourne", "Sandown",
            "Bendigo", "Ballarat", "Geelong", "Warwick Farm", "Canterbury", "Newcastle", "Kembla Grange",
            "Gosford", "Hawkesbury", "Wyong", "Mornington", "Sale", "Kilmore", "Seymour", "Mildura",
            "Echuca", "Swan Hill", "Wangaratta", "Werribee", "Bunbury", "Pinjarra", "Northam",
            "Launceston", "Hobart", "Murray Bridge", "Gawler", "Townsville", "Rockhampton", "Cairns",
            "Mackay", "Scone", "Muswellbrook", "Taree", "Port Macquarie", "Grafton", "Dubbo", "Bathurst",
            "Wagga", "Albury", "Goulburn", "Moe", "Hamilton", "Warrnambool", "Stawell", "Horsham",
            "Tamworth", "Beaumont", "Bowraville"],
    "Guney Afrika": ["Turffontein", "Kenilworth", "Greyville", "Hollywoodbets Greyville", "Fairview",
            "Scottsville", "Hollywoodbets Scottsville", "Vaal", "Durbanville", "Flamingo Park"],
    "Hong Kong": ["Sha Tin", "Happy Valley"],
    "BAE": ["Meydan", "Abu Dhabi", "Jebel Ali", "Al Ain", "Sharjah"],
    "Birleşik Arap Emirlikleri": ["Meydan", "Abu Dhabi", "Jebel Ali"],
    "Suudi Arabistan": ["Riyad", "King Abdulaziz"],
    "Katar": ["Al Rayyan"],
    "Bahreyn": ["Sakhir"],
    "Almanya": ["Düsseldorf", "Köln", "Hoppegarten", "Baden-Baden", "Baden Baden", "Hamburg", "München",
            "Mülheim", "Krefeld", "Hannover", "Dortmund", "Dresden", "Frankfurt", "Magdeburg"],
    "İtalya": ["Capannelle", "San Siro", "Roma", "Milano", "Napoli", "Pisa", "Merano"],
    "Japonya": ["Tokyo", "Nakayama", "Kyoto", "Hanshin"],
    "Singapur": ["Kranji"],
    "Kanada": ["Woodbine"],
    "Brezilya": ["Gavea", "Cidade Jardim"],
    "Arjantin": ["Palermo", "San Isidro"],
    "Şili": ["Club Hipico", "Hipodromo Chile"],
    "Uruguay": ["Maronas"],
    "İsveç": ["Bro Park", "Jagersro"],
    "Norveç": ["Ovrevoll"],
    "Yeni Zelanda": ["Ellerslie", "Trentham", "Riccarton"],
    "Fas": ["Casablanca"],
    "Mauritius": ["Champ De Mars"],
}


def _key(track: str, country: str) -> str:
    return track.replace(" ", "") + country.replace(" ", "")


FOREIGN_CANDIDATES: list[str] = list(dict.fromkeys(
    _key(t, c) for c, ts in _FOREIGN_RAW.items() for t in ts))

# Faz 0'da doğrulanmış olanlar (her zaman denenir)
FOREIGN_CONFIRMED = [
    "ShaTinHongKong", "LongchampFransa", "ChantillyFransa", "GulfstreamParkABD", "SantaAnitaParkABD",
    "KeenelandABD", "BelmontParkABD", "SaratogaABD", "DüsseldorfAlmanya", "RiyadSuudiArabistan",
    "ToowoombaAvustralya", "KenilworthGuneyAfrika", "NewcastleBirleşikKrallık", "FairGroundsABD",
    "OaklawnParkABD", "TurfwayParkABD", "CharlesTownABD",
]


def country_of(track_key: str) -> str:
    """Dosya adındaki hipodrom anahtarından ülke (yurt içi → TR)."""
    if track_key in DOMESTIC:
        return "TR"
    for c in sorted(_FOREIGN_RAW, key=len, reverse=True):
        if track_key.endswith(c.replace(" ", "")):
            return c
    return "?"


_DISPLAY = {_key(t, c): t for c, ts in _FOREIGN_RAW.items() for t in ts}


def display_track(track: str, country: str | None = None) -> str:
    """Yayın/uygulama için okunur hipodrom adı: "BelmontParkABD" → "Belmont Park (ABD)". Yurt içi aynen kalır.
    Yalnız Repo B'ye yazarken kullanılır; veri ve tahmin dosyalarındaki iç ad (CDN adı) değişmez."""
    c = country or country_of(track)
    if c in ("TR", "?") or not track:
        return track
    name = _DISPLAY.get(track)
    if name is None:
        base = track[: -len(c.replace(" ", ""))] if track.endswith(c.replace(" ", "")) else track
        name = re.sub(r"(?<=[a-zçğıöşü])(?=[A-ZÇĞİÖŞÜ])", " ", base).strip() or track
    c = {"Guney Afrika": "Güney Afrika", "GuneyAfrika": "Güney Afrika", "BirleşikKrallık": "Birleşik Krallık"}.get(c, c)
    return f"{name} ({c})"


# Faz 2 backtest'inde seçim penceresinde belirlenen eşikler (reports/go_no_go_faz2.md). Haftalık eğitimde DEĞİŞMEZ
# (SPEC §15.6: eşik oynanmaz); yalnızca yeni bir backtest raporuyla ve Kaan onayıyla güncellenir.
THRESHOLDS = {
    "domestic": {"T_net": 0.28, "T_acik": 0.226},
    "foreign": {"T_net": 0.31, "T_acik": 0.206},  # yabancı backtest 2026-12-06 (reports/backtest_foreign.md), seçim penceresi ≤2026-04-19
}
TZ = "Europe/Istanbul"
