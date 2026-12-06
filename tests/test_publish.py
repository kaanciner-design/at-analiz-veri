"""Şifreleme gidiş-dönüş, ücretsiz koşu seçimi, yayın birleştirme kuralları (SPEC §8.1 scratch_update, §9.4)."""
import json
from datetime import datetime

from horse.publish import build_json as B
from horse.publish.encrypt import decrypt_json, encrypt_json, new_key


def test_encrypt_roundtrip():
    keys = {"active": "k1", "keys": {"k1": new_key()}}
    obj = {"date": "2026-12-07", "races": [{"track": "İstanbul", "p": 0.27}]}
    doc = encrypt_json(obj, keys)
    assert set(doc) == {"key_id", "nonce", "ciphertext"}
    assert "İstanbul" not in json.dumps(doc)
    assert decrypt_json(doc, keys) == obj


def _race(track, no, rid=None, post="15:00", scr=()):
    return {"race_id": rid or f"2026-12-07_{track}_{no}", "date": "2026-12-07", "track": track, "track_key": track,
            "country": "TR", "race_no": no, "post_time": post,
            "runners": [{"horse_no": i, "horse_name": f"H{i}", "p_win": 0.25, "scratched": i in scr} for i in range(1, 5)]}


def test_free_is_first_race_per_track():
    rs = [_race("A", 2), _race("A", 1), _race("B", 3), _race("B", 4)]
    assert B.free_ids(rs) == {"2026-12-07_A_1", "2026-12-07_B_3"}


def test_merge_rules(tmp_path, monkeypatch):
    from horse import daily as D
    monkeypatch.setattr(D, "PRED", tmp_path)
    t1 = datetime.fromisoformat("2026-12-07T08:30:00").replace(tzinfo=D.TZI)
    races, st = D.merge_predictions("2026-12-07", [_race("A", 1, post="13:00"), _race("A", 2, post="17:00")], t1)
    assert st["new"] == 2 and all(r["published_at"].startswith("2026-12-07T08:30") for r in races)
    # 16:00: K1 başladı (dokunulmaz), K2'de 3 numara koşmaz → yeniden hesap + not; yeni gelen başlamış koşu eklenmez
    t2 = datetime.fromisoformat("2026-12-07T16:00:00").replace(tzinfo=D.TZI)
    new = [_race("A", 1, post="13:00", scr=(2,)), _race("A", 2, post="17:00", scr=(3,)), _race("A", 3, post="15:30")]
    races, st = D.merge_predictions("2026-12-07", new, t2)
    assert st == {"new": 0, "revised": 1, "locked": 1, "skipped_started": 1, "unchanged": 0}
    k1 = next(r for r in races if r["race_no"] == 1)
    k2 = next(r for r in races if r["race_no"] == 2)
    assert not any(x["scratched"] for x in k1["runners"])
    assert k2["published_at"].startswith("2026-12-07T08:30") and "3 numara koşmaz" in k2["revisions"][0]["note"]
    assert k2["initial_p"] == {"1": 0.25, "2": 0.25, "3": 0.25, "4": 0.25}


def test_program_json_has_no_predictions(tmp_path):
    rs = [_race("A", 1), _race("A", 2)]
    B.write_day(tmp_path, "2026-12-07", rs, None)
    prog = json.loads((tmp_path / "v1/days/2026-12-07/program.json").read_text())
    assert len(prog["races"]) == 2
    txt = json.dumps(prog)
    assert "p_win" not in txt and "factors" not in txt and "H1" in txt


def test_json_nan_null():
    import json
    from horse.publish.jsonsafe import dumps
    s = dumps({"a": float("nan"), "b": [1.0, float("inf")], "c": "x"})
    assert json.loads(s) == {"a": None, "b": [1.0, None], "c": "x"}
