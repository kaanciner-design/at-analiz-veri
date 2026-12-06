"""Premium şifreleme (SPEC §9.4): AES-256-GCM.

Dosya: {"key_id": "...", "nonce": base64(12 bayt), "ciphertext": base64(şifreli metin + 16 bayt etiket)}
Düz metin: UTF-8 JSON. AAD yok. Uygulama (Dart, package:cryptography AesGcm.with256bits) etiketi son 16 bayttan ayırır.
Anahtarlar: ortam değişkeni PREMIUM_KEYS = {"active": "k1", "keys": {"k1": base64(32 bayt), ...}}
ya da PREMIUM_KEYS_FILE (aynı JSON'un dosya yolu). Anahtarlar asla koda, loga veya Repo B'ye yazılmaz.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from .jsonsafe import dumps as jdumps


def load_keys() -> dict | None:
    raw = os.environ.get("PREMIUM_KEYS")
    if not raw and os.environ.get("PREMIUM_KEYS_FILE"):
        raw = Path(os.environ["PREMIUM_KEYS_FILE"]).read_text(encoding="utf-8")
    if not raw:
        return None
    k = json.loads(raw)
    assert k["active"] in k["keys"], "aktif anahtar listede yok"
    for v in k["keys"].values():
        assert len(base64.b64decode(v)) == 32, "anahtar 32 bayt olmalı"
    return k


def encrypt_json(obj, keys: dict) -> dict:
    kid = keys["active"]
    key = base64.b64decode(keys["keys"][kid])
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, jdumps(obj, separators=(",", ":")).encode(), None)
    return {"key_id": kid, "nonce": base64.b64encode(nonce).decode(), "ciphertext": base64.b64encode(ct).decode()}


def decrypt_json(doc: dict, keys: dict):
    key = base64.b64decode(keys["keys"][doc["key_id"]])
    pt = AESGCM(key).decrypt(base64.b64decode(doc["nonce"]), base64.b64decode(doc["ciphertext"]), None)
    return json.loads(pt)


def new_key() -> str:
    return base64.b64encode(os.urandom(32)).decode()
