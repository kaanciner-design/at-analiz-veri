"""SPEC §7: şablonlarda yasak kelime yok; yorum üretimi deterministik ve eksiksiz."""
from horse.model.explain import GROUPS
from horse.publish import commentary as K


def test_no_banned_words_in_templates():
    for t in K.all_templates():
        low = t.lower()
        for w in K.BANNED:
            assert w not in low, f"yasak kelime '{w}': {t}"


def test_every_factor_group_has_phrases():
    assert set(K.KEYS) == set(GROUPS)
    for key in K.KEYS.values():
        pos, neg = K.PHRASES[key]
        assert pos and neg


def test_factor_items_deterministic_and_ordered():
    rel = {g: 0.0 for g in GROUPS}
    rel["Geçmiş hız figürleri"] = 12.0
    rel["Jokey"] = 3.0
    rel["Taşıdığı kilo"] = -6.0
    a = K.factor_items(rel, "r|1", (2.0, 5.0, 10.0))
    b = K.factor_items(rel, "r|1", (2.0, 5.0, 10.0))
    assert a == b
    assert [x["impact"] for x in a] == ["+", "+", "-"]
    assert a[0]["key"] == "speed_figs" and a[0]["strength"] == 2
    assert "çok belirgin" in a[0]["label"] or "{g}" not in K.PHRASES["speed_figs"][0][0]


def test_summary_mentions_uncertainty():
    runners = [{"horse_no": 3, "horse_name": "A", "p_win": 0.18}, {"horse_no": 5, "horse_name": "B", "p_win": 0.17}]
    s = K.race_summary(runners, {"race_id": "x", "acik_kosu": True, "data_quality": "az_veri"})
    assert "Açık koşu" in s and ("belirsiz" in s)
    for w in K.BANNED:
        assert w not in s.lower()


def test_fmt_time():
    assert K.fmt_time(96.83) == "1.36.83"
    assert K.fmt_time(59.999) == "1.00.00"
    assert K.fmt_time(None) is None
