"""Pure-stdlib authenticated symmetric encryption helper for Kaggle cloud config."""
import base64
import hashlib
import hmac
import os


def _derive_keys(passphrase, salt):
    derived = hashlib.pbkdf2_hmac("sha256", passphrase.encode("utf-8"), salt, 100_000, dklen=64)
    return derived[:32], derived[32:]


def _keystream(enc_key, nonce, n_bytes):
    blocks = []
    counter = 0
    while sum(len(b) for b in blocks) < n_bytes:
        blocks.append(hashlib.sha256(enc_key + nonce + counter.to_bytes(4, "big")).digest())
        counter += 1
    return b"".join(blocks)[:n_bytes]


def encrypt_text(plaintext, passphrase):
    """Encrypt UTF-8 text into a base64 authenticated blob using ``passphrase``."""
    data = plaintext.encode("utf-8")
    salt = os.urandom(16)
    nonce = os.urandom(16)
    enc_key, mac_key = _derive_keys(passphrase, salt)
    ks = _keystream(enc_key, nonce, len(data))
    ct = bytes(a ^ b for a, b in zip(data, ks))
    mac = hmac.new(mac_key, b"v1" + salt + nonce + ct, "sha256").digest()
    return base64.b64encode(b"v1" + salt + nonce + mac + ct).decode("ascii")


def decrypt_text(token_b64, passphrase):
    """Verify HMAC integrity and decrypt a base64 blob produced by ``encrypt_text``."""
    raw = base64.b64decode(token_b64.strip())
    if len(raw) < 66 or raw[:2] != b"v1":
        raise ValueError("Unsupported or corrupted secret payload header.")
    salt = raw[2:18]
    nonce = raw[18:34]
    mac = raw[34:66]
    ct = raw[66:]
    enc_key, mac_key = _derive_keys(passphrase, salt)
    expected_mac = hmac.new(mac_key, b"v1" + salt + nonce + ct, "sha256").digest()
    if not hmac.compare_digest(mac, expected_mac):
        raise ValueError("Secret decryption failed: invalid key or tampered payload.")
    ks = _keystream(enc_key, nonce, len(ct))
    return bytes(a ^ b for a, b in zip(ct, ks)).decode("utf-8")
